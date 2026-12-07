"""One place every agent calls Claude through.

backend "subscription": runs Claude Code headless (`claude -p`) on this laptop, signed in
with your Claude plan, so usage counts against your plan's limits (shared with the app).
backend "api": uses ANTHROPIC_API_KEY and is billed per token.
If the subscription call fails (not signed in, limit hit) and an API key is set, it falls back.
"""
import json, os, shutil, subprocess, time
from pathlib import Path
from . import db

def ask(prompt, cfg, model_key="writer", system=None, timeout=None, con=None, item_id=None, web=False):
    """Every call is logged to llm_calls so the dashboard can show Claude usage.
    web=True lets Claude search and read the web (Claude Agent SDK only), e.g. to check facts about recent news.
    If that fails, the call is retried once without the web."""
    llm = cfg.get("llm", {})
    model = cfg["models"][model_key]
    timeout = timeout or llm.get("timeout_s", 240)
    con = con or db.connect()
    if llm.get("backend", "subscription") == "subscription":
        t = time.time()
        try:
            method = llm.get("method", "sdk")
            if web and method == "sdk":
                try:
                    text, u = _claude_sdk(prompt, model, system, max(timeout, 600), web=True)
                except Exception as e:
                    db.log_llm(con, item_id=item_id, agent=model_key, backend="subscription-sdk-web", model=model,
                               ok=0, error=str(e)[:500], duration_ms=int((time.time()-t)*1000))
                    t = time.time()
                    text, u = _plan_call(prompt, model, system, timeout, method)
            else:
                text, u = _plan_call(prompt, model, system, timeout, method)
            db.log_llm(con, item_id=item_id, agent=model_key, backend=f"subscription-{method}", model=model, ok=1, **u)
            return text
        except Exception as e:
            db.log_llm(con, item_id=item_id, agent=model_key, backend="subscription", model=model,
                       ok=0, error=str(e)[:500], duration_ms=int((time.time()-t)*1000))
            if not (llm.get("fallback_to_api") and os.getenv("ANTHROPIC_API_KEY")):
                raise
    t = time.time()
    text, u = _api(prompt, model, system)
    db.log_llm(con, item_id=item_id, agent=model_key, backend="api", model=model, ok=1,
               duration_ms=int((time.time()-t)*1000), **u)
    return text

def _kill_tree(proc):
    """On Windows `claude` is a .cmd shim, so killing the shim leaves node running; kill the whole tree."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        import signal
        os.killpg(proc.pid, signal.SIGKILL)

def _claude_cli(prompt, model, system, timeout):
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("Claude Code CLI not found; install it and run `claude` once to sign in")
    cmd = [exe, "-p", "--output-format", "json", "--model", model]
    if system:
        cmd += ["--append-system-prompt", system]
    # Force plan login and don't inherit settings from any Claude session that launched us.
    env = {k: v for k, v in os.environ.items()
           if k != "ANTHROPIC_API_KEY" and (k == "CLAUDE_CODE_OAUTH_TOKEN" or not k.startswith(("CLAUDECODE", "CLAUDE_CODE")))}
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", env=env, creationflags=flags,
                            start_new_session=(os.name != "nt"))
    try:
        out, err = proc.communicate(prompt, timeout=timeout)  # writes prompt, then closes stdin
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        proc.communicate()
        raise RuntimeError(f"CLAUDE_TIMEOUT: Claude Code gave no answer in {timeout}s. "
                           "Open PowerShell and run: claude -p \"Reply with OK\" to check it is signed in.")
    if proc.returncode != 0:
        raise RuntimeError(f"Claude Code exited {proc.returncode}: {(err or out).strip()[:400]}")
    data = json.loads(out)
    if data.get("is_error"):
        raise RuntimeError(data.get("result"))
    usage = data.get("usage", {})
    return data["result"], dict(
        input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"),
        cache_read_tokens=usage.get("cache_read_input_tokens"),
        cost_usd=data.get("total_cost_usd"), duration_ms=data.get("duration_ms"))

def _claude_sdk(prompt, model, system, timeout, web=False):
    """Same plan login, but via the Claude Agent SDK, which ships its own Claude Code binary and
    loads none of your personal Claude settings, tool connections or hooks (common causes of hangs)."""
    import anyio
    from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query
    env = {"ANTHROPIC_API_KEY": ""}  # never fall onto a paid key by accident
    web_tools = ["WebSearch", "WebFetch"] if web else []
    opts = ClaudeAgentOptions(model=model, system_prompt=system, max_turns=12 if web else 1, tools=web_tools, allowed_tools=web_tools,
                              setting_sources=[], strict_mcp_config=True, mcp_servers={}, env=env,
                              cwd=str(Path(__file__).resolve().parent.parent))
    async def go():
        result = None
        with anyio.fail_after(timeout):
            async for m in query(prompt=prompt, options=opts):  # drain fully so the SDK closes cleanly
                if isinstance(m, ResultMessage):
                    result = m
        return result
    try:
        m = anyio.run(go)
    except TimeoutError:
        raise RuntimeError(f"CLAUDE_TIMEOUT: Claude (SDK) gave no answer in {timeout}s")
    if m is None or m.is_error:
        raise RuntimeError(f"Claude SDK error: {getattr(m, 'result', None) or getattr(m, 'errors', None)}")
    u = m.usage or {}
    return m.result, dict(input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                          cache_read_tokens=u.get("cache_read_input_tokens"),
                          cost_usd=m.total_cost_usd, duration_ms=m.duration_ms)

def _plan_call(prompt, model, system, timeout, method):
    if method == "sdk":
        return _claude_sdk(prompt, model, system, timeout)
    return _claude_cli(prompt, model, system, timeout)

def health(cfg, timeout=60):
    """Quick check used before a tick does Claude work: returns None if fine, else an error string."""
    try:
        method = cfg.get("llm", {}).get("method", "sdk")
        text, _ = _plan_call("Reply with just OK", cfg["models"].get("scout", "claude-haiku-5-5"), None, timeout, method)
        return None if "OK" in text.upper() else f"unexpected reply: {text[:80]}"
    except Exception as e:
        return str(e)

def _api(prompt, model, system):
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(model=model, max_tokens=4000, system=system or "",
                                 messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in msg.content if b.type == "text")
    return text, dict(input_tokens=msg.usage.input_tokens, output_tokens=msg.usage.output_tokens,
                      cache_read_tokens=getattr(msg.usage, "cache_read_input_tokens", None))

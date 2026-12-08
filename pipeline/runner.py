"""One tick of the pipeline. Task Scheduler runs this every few minutes.
Each agent picks up items waiting in its stage and moves them forward.
Agents that aren't built yet are skipped, so the runner is safe to schedule now."""
import importlib, os, subprocess, time, traceback
from pathlib import Path
from . import db, config

if os.name == "nt":
    # The scheduled task runs under pythonw (no console), so every console child
    # (npx/node, ffmpeg, claude) would pop up its own window. Hide them all.
    _popen_init = subprocess.Popen.__init__
    def _hidden_popen_init(self, *args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        _popen_init(self, *args, **kwargs)
    subprocess.Popen.__init__ = _hidden_popen_init


LOCK = Path(__file__).resolve().parent.parent / "data" / "runner.lock"

# (module, stage it consumes)
AGENTS = [                    # quick jobs first so a long render never delays posting or stats
    ("publisher", "scheduled"),
    ("monitor", "live"),
    ("scout", None),          # creates new briefs
    ("writer", "brief"),
    ("writer", "rewrite"),
    ("producer", "script"),   # slow (10-30 min per video): capped per run
    ("reviewer", "review"),
    ("publisher", "scheduled"),  # again, so a video that just passed review posts in the same run if its slot is open
    ("researcher", None),     # every few days: study top explainers + our results, rewrite the learned playbook
    ("localizer", None),      # dubbed versions of published videos (cloud 'localize' runs)
]

STEP_TEXT = {"scout": "researching trending topics", "writer": "writing the script",
             "producer": "making the video", "reviewer": "reviewing the finished video",
             "publisher": "checking the upload schedule", "monitor": "checking views and stats",
             "researcher": "studying what top explainer videos are doing", "localizer": "making a dubbed version"}

CLAUDE_AGENTS = {"scout", "writer", "producer", "reviewer", "monitor", "researcher", "localizer"}

def _claude_ok(con, cfg):
    """Check Claude Code answers before agents spend a long timeout on it. Result cached 30 min."""
    if cfg.get("llm", {}).get("backend", "subscription") != "subscription":
        return True
    row = con.execute("SELECT at, level FROM events WHERE agent='claude-health' ORDER BY at DESC LIMIT 1").fetchone()
    if row and time.time() - row["at"] < 1800:
        return row["level"] == "info"
    from . import llm
    err = llm.health(cfg)
    db.log(con, None, "claude-health", "Claude Code OK" if not err else f"Claude Code not responding: {err}",
           level="info" if not err else "error")
    return err is None

def _agent_filter():
    """FILMS_AGENTS=publisher,monitor limits a run to those agents (the cloud's light runs use this)."""
    v = os.getenv("FILMS_AGENTS", "").strip()
    return {a.strip() for a in v.split(",") if a.strip()} or None

def tick():
    cfg = config.load()
    con = db.connect()
    claude_ok = None
    only = _agent_filter()
    max_produce = int(os.getenv("FILMS_MAX_PRODUCE", "0") or 0) or cfg.get("limits", {}).get("max_produce_per_run", 1)
    for name, stage in AGENTS:
        if only and name not in only:
            continue
        if name in CLAUDE_AGENTS:
            if stage is not None and not db.items_in(con, stage):
                continue  # nothing waiting, so no need to wake Claude
            if name == "scout":
                from .agents import scout
                if not scout._due(con, cfg):
                    continue
            if name == "researcher":
                from .agents import researcher
                if not researcher._due(con, cfg):
                    continue
            if name == "localizer" and not (cfg.get("localize") or {}).get("enabled"):
                continue
            if claude_ok is None:
                claude_ok = _claude_ok(con, cfg)
            if not claude_ok and name != "monitor":
                continue
        try:
            mod = importlib.import_module(f"pipeline.agents.{name}")
        except ModuleNotFoundError:
            continue
        if not getattr(mod, "READY", False):
            continue
        from . import sync
        sync.set_now(name, None, STEP_TEXT.get(name, name))
        try:
            if stage is None:
                mod.run(con, cfg)
            else:
                items = db.items_in(con, stage)
                if name == "producer" and max_produce:
                    items = items[:max_produce]  # cap renders per run to fit the cloud's free minutes
                for item in items:
                    sync.set_now(name, item["id"], STEP_TEXT.get(name, name))
                    mod.run_item(con, cfg, item)
        except Exception:
            db.log(con, None, name, traceback.format_exc(), level="error")

def main():
    """Skip this tick if the previous one is still running (renders can take a while)."""
    LOCK.parent.mkdir(exist_ok=True)
    import sys
    if sys.stdout is None or sys.stderr is None:  # pythonw (scheduled task) has no console:
        log = open(LOCK.parent / "runner.log", "a", encoding="utf-8", buffering=1)  # progress bars/warnings go here
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 3 * 3600:
        return
    LOCK.write_text(str(os.getpid()))
    try:
        from . import sync
        sync.set_now("runner", None, "run started", run={"started": time.time(), "mode": os.getenv("MODE", "local"),
                                                         "url": os.getenv("RUN_URL")})
        tick()
        try:
            sync.set_now()
            sync.push()
        except Exception:
            db.log(db.connect(), None, "sync", traceback.format_exc()[-800:], level="error")
    finally:
        LOCK.unlink(missing_ok=True)

if __name__ == "__main__":
    main()

"""The channel's learned playbook: what the researcher found works, re-written every few days.

data/learned.json  {"version": n, "updated_at": t, "sections": {"scout": md, "hooks": md, "writer": md, "director": md, "covers": md},
                    "hook_styles": {style: x vs our average stayed-to-watch}, (computed from our numbers, not by Claude)
                    "experiments": [...], "next_queries": [...], "history": [{"version", "at", "changelog"}]}
Every brief and script records the version it was made with, so the next research round can compare
how videos made under each version performed (that is what makes the loop iterative).
The base style guide (pipeline/prompts/style_guide.md) stays the foundation; this adds to it.
"""
import json, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "data" / "learned.json"
MIRROR = ROOT / "pipeline" / "prompts" / "learned.md"   # readable copy committed to the repo by the cloud run

def load():
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"version": 0, "sections": {}, "experiments": [], "next_queries": [], "history": []}

def version():
    return load().get("version", 0)

def block(*names):
    """Prompt text for the given sections, or '' before the first research round."""
    g = load()
    parts = [g["sections"][n].strip() for n in names if (g.get("sections") or {}).get(n)]
    if g.get("experiments") and "writer" in names:
        parts.append("Experiments running this round (apply them):\n" + "\n".join(f"- {e}" for e in g["experiments"]))
    if not parts:
        return ""
    return (f"\n\n# Learned playbook v{g['version']} (from studying top explainers and our own results; "
            "follow it unless it conflicts with accuracy or the hard rules above)\n" + "\n\n".join(parts))

def save(g):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    g["updated_at"] = time.time()
    PATH.write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding="utf-8")
    (PATH.parent / "learned.md").write_text(markdown(g), encoding="utf-8")

def markdown(g):
    when = time.strftime("%Y-%m-%d", time.gmtime(g.get("updated_at", time.time())))
    out = [f"# Curious Minute: learned playbook v{g['version']} ({when})", "",
           "Written automatically by the research agent from public metadata of well-performing explainer",
           "videos and from our own videos' results. No other channel's footage is used or stored.", ""]
    titles = {"scout": "Topics and angles", "hooks": "The first two seconds", "writer": "Hooks, scripts and pacing",
              "director": "Visual direction", "covers": "Covers"}
    for k, t in titles.items():
        if (g.get("sections") or {}).get(k):
            out += [f"## {t}", "", g["sections"][k].strip(), ""]
    if g.get("hook_styles"):
        out += ["## Hook styles on our channel (x = stayed-to-watch vs our average)", ""] + [
            f"- {k}: {v:.2f}x" for k, v in sorted(g["hook_styles"].items(), key=lambda kv: -kv[1])] + [""]
    if g.get("experiments"):
        out += ["## Experiments this round", ""] + [f"- {e}" for e in g["experiments"]] + [""]
    if g.get("history"):
        out += ["## Changelog", ""] + [f"- v{h['version']} ({time.strftime('%Y-%m-%d', time.gmtime(h['at']))}): {h['changelog']}"
                                       for h in reversed(g["history"][-10:])] + [""]
    return "\n".join(out)

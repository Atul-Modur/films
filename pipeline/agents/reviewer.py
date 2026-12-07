"""Reviewer: automatic checks + a Claude review of script and storyboard.
Pass -> scheduled. Fail -> back to the writer with notes. Too many fails -> parked for a human."""
import json
from pathlib import Path
from .. import db, llm
from ..jsonout import parse

READY = True
SYSTEM = """You are the strict final reviewer for an original animated explainer Shorts channel.
You protect the channel: factual accuracy, YouTube policy (no misleading claims, no copyrighted
material, no unsafe instructions, no medical/financial advice), and quality (a hook that lands in
2 seconds, one clear idea, payoff that matches the hook, no filler). You also block videos that are
too similar to recent ones, because YouTube demonetizes repetitive mass-produced content."""

def _auto_checks(item, script, props):
    issues = []
    secs = props["totalFrames"] / props["fps"]
    if not 40 <= secs <= 120:
        issues.append(f"duration {secs:.0f}s is outside 40-120s")
    if not Path(item["video_path"] or "").exists():
        issues.append("video file missing")
    if props.get("video"):  # 3D pipeline: the independent visual QA must have passed every scene
        qa = Path(item["video_path"]).parent / "visual_check.json"
        rep = json.loads(qa.read_text(encoding="utf-8")) if qa.exists() else {}
        bad = [s for s in rep.get("scenes", []) if not s.get("pass")]
        if not rep or bad:
            issues.append("visual QA missing or failed: " + "; ".join(str(s.get("problem")) for s in bad))
        return issues
    for s in props["scenes"]:
        els = [e for e in s["elements"] if "x" in e and "y" in e]
        for i, a in enumerate(els):
            for b in els[i + 1:]:
                if abs(a["x"] - b["x"]) < 90 and abs(a["y"] - b["y"]) < 90:
                    issues.append(f"scene {s['index']}: elements overlap")
        if not s["elements"]:
            issues.append(f"scene {s['index']}: no visuals")
    return issues

def run_item(con, cfg, item):
    script = json.loads(item["script"])
    props = json.loads((Path(item["video_path"]).parent / "props.json").read_text(encoding="utf-8"))
    auto = _auto_checks(item, script, props)
    recent = [r[0] for r in con.execute(
        "SELECT title FROM items WHERE id != ? AND stage IN ('scheduled','live') ORDER BY id DESC LIMIT 30", (item["id"],))]
    prompt = f"""Script:\n{json.dumps(script, indent=1)}\n
On-screen headline per scene: {[s["onScreen"] for s in props["scenes"]]}
Automatic check issues: {auto or "none"}
Recent published titles: {recent}

Score 1-10 for: accuracy, hook, clarity, visuals_match, originality. Pass only if every score >= 7
and there are no blocking issues. Reply JSON only:
{{"scores": {{"accuracy": 0, "hook": 0, "clarity": 0, "visuals_match": 0, "originality": 0}},
  "blocking_issues": ["..."], "fix_notes": "specific instructions for the writer", "pass": true}}"""
    timely = bool(json.loads(item["brief"] or "{}").get("timely"))
    if timely:  # recent news can be newer than the model's knowledge: check it on the web instead of guessing
        prompt = "This video is about recent news: verify its key facts on the web before scoring accuracy.\n\n" + prompt
    r = parse(llm.ask(prompt, cfg, model_key="reviewer", system=SYSTEM, con=con, item_id=item["id"], web=timely))
    ok = r.get("pass") and not r.get("blocking_issues") and min(r["scores"].values()) >= 7
    attempts = item["review_attempts"] + 1
    summary = f"scores {r['scores']}; issues: {r.get('blocking_issues') or 'none'}"
    if ok:
        db.update_item(con, item["id"], stage="scheduled", review_attempts=attempts, review_notes=summary)
        db.log(con, item["id"], "reviewer", "passed: " + summary)
    elif attempts >= cfg["limits"]["max_review_attempts"]:
        db.update_item(con, item["id"], stage="parked", review_attempts=attempts, review_notes=r.get("fix_notes"))
        db.log(con, item["id"], "reviewer", f"parked after {attempts} failed reviews: " + summary, level="warn")
    else:
        db.update_item(con, item["id"], stage="brief", review_attempts=attempts, review_notes=r.get("fix_notes"))
        db.log(con, item["id"], "reviewer", "sent back to writer: " + summary)

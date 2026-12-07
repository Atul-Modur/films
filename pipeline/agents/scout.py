"""Trend scout: finds what short 'how things work'-style videos are taking off right now,
and turns the patterns into briefs for the writer. Also proposes new topic lanes when it
sees a trend outside our lanes (explore share), which is how the channel adapts."""
import json, random, time
from .. import db, learnings, llm, strategy, youtube
from ..jsonout import parse

READY = True
SYSTEM = """You are the trend analyst for a faceless YouTube Shorts channel that makes original, animated 3D
explainer videos about curious science and tech. You never copy other videos; you learn what hooks, topics and
framings are working and propose fresh, original angles.

What travels (from outlier Shorts that beat their channel size 20-100x):
- A SPECIFIC, slightly weird question about one concrete thing, that a viewer has wondered about or will
  instantly want answered. Good: "Why can't you name a folder CON on Windows?", "What happens if you zip a zip?",
  "Why does Britain's power grid fear half-time?", "What stops the Moon hitting the Earth?".
  Bad (too generic, already covered a thousand times): "How toilets work", "How QR codes work".
- A news peg when there is one: something in science/tech news this month, explained in one mechanism.
- Scale or versus with one big number: "90 nm vs 22 nm", "a trillion times brighter", "x100?".
- It must still be explainable with ONE clear physical or technical mechanism we can show in a 3D scene."""

def _due(con, cfg):
    sc = cfg["scout"]
    waiting = len(db.items_in(con, "brief"))
    last = con.execute("SELECT MAX(at) FROM events WHERE agent='scout' AND message LIKE 'scouted%'").fetchone()[0]
    return waiting < sc["min_brief_backlog"] and (not last or time.time() - last > sc["run_every_hours"] * 3600)

def run(con, cfg):
    if not _due(con, cfg):
        return
    sc, strat = cfg["scout"], strategy.load(cfg)
    yt = youtube.client()
    lane = strategy.pick_lane(strat)
    explore = random.random() < cfg["channel"].get("explore_share", 0.2)
    queries = ["explained shorts", "did you know shorts"] if explore else lane["queries"][:2]
    trends = []
    days = sc.get("timely_lookback_days", 7) if lane.get("timely") and not explore else sc["lookback_days"]
    for q in queries:  # 100 quota units each
        trends += youtube.top_recent(yt, q, cfg["channel"]["region"], days, sc["max_duration_s"])
    now = time.time()
    for t in trends:
        con.execute("INSERT OR REPLACE INTO trends VALUES (?,?,?,?,?,?,?,?)",
                    (t["video_id"], t["title"], t["channel"], t["published_at"], t["duration_s"],
                     t["views"], t["views_per_hour"], now))
    con.commit()
    top = sorted(trends, key=lambda x: -x["views_per_hour"])[:20]
    recent_titles = [r[0] for r in con.execute("SELECT title FROM items ORDER BY id DESC LIMIT 60")]
    winners = [r[0] for r in con.execute(
        "SELECT i.title FROM items i JOIN metrics m ON m.item_id=i.id GROUP BY i.id ORDER BY MAX(m.views) DESC LIMIT 5")]

    prompt = f"""Lane: {"EXPLORE (look for a trending theme outside our usual lanes)" if explore else lane["name"]}
Our existing lanes: {[l["name"] for l in strat["lanes"]]}

Top trending short videos right now (title | views/hour | seconds):
{chr(10).join(f'- {t["title"]} | {t["views_per_hour"]:.0f} | {t["duration_s"]}' for t in top)}

Our best performers so far: {winners or "none yet"}
Titles we've already made (do not repeat): {recent_titles}

1. In 3-5 bullets, what patterns make these work (hook type, topic, framing, length)?
2. Propose {sc["briefs_per_run"]} ORIGINAL video briefs for our channel that apply those patterns.
3. If explore mode and you see a strong theme that isn't one of our lanes, propose it as new_lane.

Reply with JSON only:
{{"patterns": ["..."],
  "briefs": [{{"topic": "...", "angle": "the specific question the video answers (this becomes the title)",
              "timely": true if it depends on recent news (the writer will check facts on the web),
              "hook": "first line, under 12 words", "why_it_could_work": "...",
              "lane": "lane name", "inspired_by": ["trend titles"]}}],
  "new_lane": null or {{"name": "...", "queries": ["...", "..."], "reason": "..."}}}}"""
    out = parse(llm.ask(prompt, cfg, model_key="scout", system=SYSTEM + learnings.block("scout"), con=con))
    for b in out.get("briefs", []):
        b["patterns"] = out.get("patterns", [])
        b["explore"] = explore
        b["playbook_version"] = learnings.version()
        b["timely"] = bool(b.get("timely")) or bool(lane.get("timely") and not explore)
        iid = db.create_item(con, stage="brief", title=b["topic"], brief=b)
        db.log(con, iid, "scout", f"brief created in lane '{b.get('lane')}'")
    if explore and out.get("new_lane"):
        nl = out["new_lane"]
        strategy.add_lane(strat, nl["name"], nl.get("queries", [])[:3], nl.get("reason", ""), weight=0.05)
        db.log(con, None, "scout", f"new lane proposed: {nl['name']}")
    db.log(con, None, "scout", f"scouted {len(trends)} trends via {queries}")

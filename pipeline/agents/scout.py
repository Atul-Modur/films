"""Trend scout: finds what short 'how things work'-style videos are taking off right now,
and turns the patterns into briefs for the writer. Also proposes new topic lanes when it
sees a trend outside our lanes (explore share), which is how the channel adapts."""
import json, random, time
from datetime import date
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
- It must still be explainable with ONE clear physical or technical mechanism we can show in a 3D scene.

What wins on story-driven Shorts (study of ~800 Shorts across 17 channels):
- The viewer has SEEN, USED or LIVED it: the hidden reason behind an everyday thing (why the gas pump clicks
  off), a trick or loophole someone found, the secret behind a game or device everyone has used, what normal
  life was like in the past, something ordinary that caused something huge, someone laughed at who was right.
- It opens a curiosity gap: "Did you know that...?" should get "Wait, what? How?", not "Oh, okay".
- It has a story inside: someone, a stake, a problem or doubt, a twist. Pure "how X works" is weaker.
- Famous stories everyone already knows flop: if it's been told everywhere, skip it.
- Timing multiplies a good topic: a holiday, a big launch, the season, this week's news. A topic posted a few
  days BEFORE its moment can do far better than the same topic later.
- Recipes that keep working (use the recipe, never someone else's exact idea): "Why ...?", "The <thing> that
  <did something>", "What if ...?", "In this world, one rule: ...", then vs now vs the future."""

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

    n_cand = sc["briefs_per_run"] + 2  # a couple spare: ideas that have already been done get dropped below
    prompt = f"""Today is {date.today():%A %d %B %Y}. Think about holidays, launches and seasonal moments in the next 3-14 days.
Lane: {"EXPLORE (look for a trending theme outside our usual lanes)" if explore else lane["name"]}
Our existing lanes: {[l["name"] for l in strat["lanes"]]}

Top trending short videos right now (title | views/hour | seconds):
{chr(10).join(f'- {t["title"]} | {t["views_per_hour"]:.0f} | {t["duration_s"]}' for t in top)}

Our best performers so far: {winners or "none yet"}
Titles we've already made (do not repeat): {recent_titles}

1. In 3-5 bullets, what patterns make these work (hook type, topic, framing, length)?
2. Propose {n_cand} ORIGINAL video briefs for our channel that apply those patterns. Each must pass the friends
   test ("Did you know that...?" -> "Wait, what? How?") and have a story inside (stake, problem, twist).
3. If explore mode and you see a strong theme that isn't one of our lanes, propose it as new_lane.

Reply with JSON only:
{{"patterns": ["..."],
  "briefs": [{{"topic": "...", "angle": "the specific question the video answers (this becomes the title)",
              "timely": true if it depends on recent news (the writer will check facts on the web),
              "hook": "first line, under 12 words", "why_it_could_work": "...",
              "story": "one line: who/what, the problem or doubt, the twist", "peg": "the date or event it rides, or null",
              "lane": "lane name", "inspired_by": ["trend titles"]}}],
  "new_lane": null or {{"name": "...", "queries": ["...", "..."], "reason": "..."}}}}"""
    out = parse(llm.ask(prompt, cfg, model_key="scout", system=SYSTEM + learnings.block("scout"), con=con))
    briefs = _drop_already_told(con, cfg, yt, out.get("briefs", []))[: sc["briefs_per_run"]]
    for b in briefs:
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


def _drop_already_told(con, cfg, yt, briefs):
    """Search YouTube for each idea. If it has already been told well (or told everywhere), drop or reframe it:
    'if people have heard it before, they swipe away'. Costs 100 quota units per idea."""
    found = {}
    for i, b in enumerate(briefs):
        try:
            found[i] = [f"{v['title']} | {v['views']:,} views | {v['channel']}"
                        for v in youtube.search_videos(yt, b.get("angle") or b.get("topic", ""), 3650, n=8)]
        except Exception:
            found[i] = []
    if not any(found.values()):
        return briefs
    prompt = "For each idea, here are the most-viewed existing Shorts on it.\n\n" + "\n\n".join(
        f"Idea {i}: {b.get('angle') or b.get('topic')}\nExisting: " + ("; ".join(found[i]) or "none found")
        for i, b in enumerate(briefs)) + """

For each idea decide: "keep" (fresh, or ours has a clearly different angle), "reframe" (the topic is fine but the
angle is taken: give a fresh angle that is NOT one of the existing titles), or "drop" (already told everywhere, or
the existing versions flopped). JSON only: {"ideas": [{"i": 0, "verdict": "keep", "new_angle": null, "why": "..."}]}"""
    try:
        r = parse(llm.ask(prompt, cfg, model_key="scout", con=con))
    except Exception:
        return briefs
    keep = []
    for d in r.get("ideas", []):
        i = d.get("i")
        if not isinstance(i, int) or i >= len(briefs) or d.get("verdict") == "drop":
            if isinstance(i, int) and i < len(briefs):
                db.log(con, None, "scout", f"dropped an already-told idea: {briefs[i].get('angle', '')[:80]}")
            continue
        b = briefs[i]
        if d.get("verdict") == "reframe" and d.get("new_angle"):
            b["angle"] = d["new_angle"]
        b["already_made"] = found[i][:4]
        keep.append(b)
    return keep

"""Builds the dashboard snapshot. Used by the local dashboard and by the Vercel sync."""
import base64, json, time
from pathlib import Path
from . import db, config, strategy, learnings

ROOT = Path(__file__).resolve().parent.parent

def _now():
    import json
    p = ROOT / "data" / "now.json"
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except Exception:
        return None

def build(with_thumbs=False):
    cfg, con = config.load(), db.connect()
    rows = lambda q, *a: [dict(r) for r in con.execute(q, a)]
    items = rows("SELECT id,parent_id,lang,stage,title,youtube_id,privacy,review_attempts,review_notes,"
                 "created_at,updated_at,published_at FROM items ORDER BY updated_at DESC LIMIT 300")
    latest = {r["item_id"]: r for r in rows(
        "SELECT m.* FROM metrics m JOIN (SELECT item_id, MAX(checked_at) c FROM metrics GROUP BY item_id) x "
        "ON m.item_id=x.item_id AND m.checked_at=x.c")}
    for it in items:
        it["metrics"] = latest.get(it["id"])
        it["has_thumb"] = (ROOT / "output" / str(it["id"]) / "thumb.png").exists()
        it["has_preview"] = (ROOT / "output" / str(it["id"]) / "preview_sent").exists()
        try:  # the hook printed on the video's cover
            it["cover_hook"] = (json.loads((ROOT / "output" / str(it["id"]) / "props.json").read_text(encoding="utf-8"))
                                .get("cover") or {}).get("hook")
        except Exception:
            it["cover_hook"] = None
    day = time.time() - 86400
    needs = []
    for it in items:
        if it["stage"] == "live" and it["privacy"] and it["privacy"] != "public":
            needs.append({"id": it["id"], "text": f"Make “{it['title']}” public in YouTube Studio",
                          "link": f"https://studio.youtube.com/video/{it['youtube_id']}/edit"})
        if it["stage"] == "parked":
            needs.append({"id": it["id"], "text": f"“{it['title']}” failed review {it['review_attempts']} times. Check the notes."})
    h = con.execute("SELECT at, level, message FROM events WHERE agent='claude-health' ORDER BY at DESC LIMIT 1").fetchone()
    if h and h["level"] == "error":
        needs.append({"text": "Claude Code isn't answering, so no new videos are being made. "
                              "In PowerShell run: claude -p \"Reply with OK\"  (sign in again if it asks). "
                              "Detail: " + h["message"][:200]})
    if not (ROOT / "token.json").exists():
        needs.append({"text": "YouTube isn't signed in yet. Run: python -m pipeline.auth"})
    usage = {
        "today": rows("SELECT COUNT(*) calls, SUM(input_tokens) input, SUM(output_tokens) output, "
                      "SUM(cost_usd) cost, SUM(1-ok) errors FROM llm_calls WHERE at>=?", day)[0],
        "total": rows("SELECT COUNT(*) calls, SUM(input_tokens) input, SUM(output_tokens) output, SUM(cost_usd) cost FROM llm_calls")[0],
        "by_day": rows("SELECT date(at,'unixepoch','localtime') d, COUNT(*) calls, SUM(cost_usd) cost, "
                       "SUM(COALESCE(input_tokens,0)+COALESCE(output_tokens,0)) tokens FROM llm_calls "
                       "GROUP BY d ORDER BY d DESC LIMIT 30"),
        "by_agent": rows("SELECT agent, COUNT(*) calls, SUM(cost_usd) cost, "
                         "SUM(COALESCE(input_tokens,0)+COALESCE(output_tokens,0)) tokens FROM llm_calls GROUP BY agent ORDER BY tokens DESC"),
        "per_video": rows("SELECT AVG(c) avg_cost, AVG(t) avg_tokens FROM (SELECT item_id, SUM(cost_usd) c, "
                          "SUM(COALESCE(input_tokens,0)+COALESCE(output_tokens,0)) t FROM llm_calls WHERE item_id IS NOT NULL GROUP BY item_id)")[0],
        "last_error": rows("SELECT at, agent, error FROM llm_calls WHERE ok=0 ORDER BY at DESC LIMIT 1"),
        "backend": cfg.get("llm", {}).get("backend", "subscription"),
    }
    last_tick = rows("SELECT MAX(at) t FROM events")[0]["t"]
    g = learnings.load()
    playbook = {"version": g.get("version", 0), "updated_at": g.get("updated_at"), "sections": g.get("sections", {}),
                "experiments": g.get("experiments", []), "history": (g.get("history") or [])[-6:],
                "refs_studied": g.get("refs_studied"),
                "every_days": (cfg.get("research") or {}).get("every_days", 3.5)}
    lc = cfg.get("localize") or {}
    languages = rows("SELECT i.lang, COUNT(*) videos, SUM(CASE WHEN i.youtube_id IS NOT NULL THEN 1 ELSE 0 END) posted, "
                     "SUM(COALESCE((SELECT MAX(views) FROM metrics m WHERE m.item_id=i.id),0)) views "
                     "FROM items i WHERE i.lang IS NOT NULL GROUP BY i.lang")
    snap = {
        "now": time.time(), "last_activity": last_tick, "needs": needs, "items": items,
        "stages": db.STAGES, "usage": usage,
        "strategy": strategy.load(cfg),
        "playbook": playbook,
        "languages": {"enabled": lc.get("languages", []) if lc.get("enabled") else [], "stats": languages,
                      "uploads_per_day": lc.get("uploads_per_day", 0)},
        "trends": rows("SELECT title, channel, views, duration_s FROM trends ORDER BY views_per_hour DESC LIMIT 12"),
        "events": rows("SELECT e.at, e.agent, e.level, e.message, e.item_id, i.title FROM events e "
                       "LEFT JOIN items i ON i.id=e.item_id ORDER BY e.at DESC LIMIT 200"),
        "now": _now(),
        "config": {"privacy": cfg["publish"]["privacy"], "uploads_per_day": cfg["limits"]["uploads_per_day"],
                   "niche": cfg["channel"]["niche"]},
    }
    snap["channels"] = _channels(snap, cfg, with_thumbs)
    if with_thumbs:
        for it in items[:40]:
            p = ROOT / "output" / str(it["id"]) / "thumb_small.jpg"
            if p.exists():
                it["thumb_b64"] = base64.b64encode(p.read_bytes()).decode()
    return snap

def _channels(snap, cfg, with_thumbs):
    """One summary per channel for the dashboard's Channels tab. Curious Minute's full data stays at the top level."""
    items = snap["items"]
    day = time.time() - 86400
    cm = {"id": "curious", "name": (cfg.get("channel") or {}).get("name", "Curious Minute"), "handle": "@curious60sec",
          "counts": {s: sum(1 for i in items if i["stage"] == s) for s in db.STAGES},
          "posted_24h": sum(1 for i in items if (i.get("published_at") or 0) >= day),
          "views_total": sum(((i.get("metrics") or {}).get("views") or 0) for i in items),
          "needs": snap["needs"], "now": snap.get("now"),
          "config": {"privacy": cfg["publish"]["privacy"], "uploads_per_day": cfg["limits"]["uploads_per_day"],
                     "hours": cfg["publish"].get("hours"), "paused": cfg["publish"].get("paused")}}
    out = [cm]
    try:
        from .clips import state as clips_state
        out.append(clips_state.summary(with_thumbs))
    except Exception as e:  # the second channel must never break Curious Minute's dashboard
        out.append({"id": "clips", "name": "Clips", "error": f"{type(e).__name__}: {str(e)[:200]}"})
    return out

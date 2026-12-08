"""Dashboard data for the clips channel (added to the shared snapshot as channels[...])."""
import base64, json, time
from pathlib import Path
from . import config as cconfig, db as cdb, sources

ROOT = Path(__file__).resolve().parent.parent.parent

def summary(with_thumbs=False):
    cfg = cconfig.load()
    con = cdb.connect()
    rows = lambda q, *a: [dict(r) for r in con.execute(q, a)]
    items = rows("SELECT id, kind, stage, title, youtube_id, privacy, notes, created_at, updated_at, published_at, "
                 "source FROM items ORDER BY id DESC LIMIT 120")
    latest = {r["item_id"]: r for r in rows(
        "SELECT m.* FROM metrics m JOIN (SELECT item_id, MAX(checked_at) c FROM metrics GROUP BY item_id) x "
        "ON m.item_id=x.item_id AND m.checked_at=x.c")}
    for it in items:
        src = json.loads(it.pop("source") or "null") or {}
        it["creator"] = src.get("creator")
        it["metrics"] = latest.get(it["id"])
        d = cdb.OUT / str(it["id"])
        it["has_preview"] = (d / "preview_sent").exists()
        if with_thumbs and (d / "thumb.jpg").exists() and len([x for x in items if x.get("thumb_b64")]) < 30:
            it["thumb_b64"] = base64.b64encode((d / "thumb.jpg").read_bytes()).decode()
    ok, bad = sources.allowed(cfg)
    needs = []
    if not (ROOT / "token_clips.json").exists():
        needs.append({"text": "The clips channel isn't signed in to YouTube yet, so finished videos wait. "
                              "See SETUP-CLIPS-CHANNEL.md (sign in, then add the YOUTUBE_TOKEN_CLIPS_JSON secret)."})
    wrong = con.execute("SELECT message FROM events WHERE agent='publisher' AND message LIKE 'NOT uploading%' "
                        "AND at > COALESCE((SELECT MAX(published_at) FROM items), 0) ORDER BY at DESC LIMIT 1").fetchone()
    if wrong:
        needs.append({"text": wrong["message"]})
    for sid, pr in bad.items():
        needs.append({"text": f"Clip source '{sid}' isn't used: {'; '.join(pr)}"})
    from . import stock
    if not ok and not stock.available(cfg) and not sources.for_story(cfg):
        needs.append({"text": "No background footage, so no stories are made. Add a free Pexels API key as the "
                              "PEXELS_API_KEY secret (see SETUP-CLIPS-CHANNEL.md), or share your own gameplay."})
    if (cfg.get("publish") or {}).get("paused"):
        needs.append({"text": "Uploads for this channel are paused (clips.yaml publish.paused)."})
    if not ok:
        needs.append({"text": "No clip sources yet, so the channel makes story videos only. Add allowed footage "
                              "(your own gameplay or a creator's clipping program) to clips.yaml."})
    try:
        now = json.loads((ROOT / "data" / "clips_now.json").read_text())
    except Exception:
        now = None
    day = time.time() - 86400
    pub = cfg.get("publish") or {}
    return {
        "id": "clips", "name": (cfg.get("channel") or {}).get("name", "Clips"),
        "handle": (cfg.get("channel") or {}).get("handle", ""),
        "stages": cdb.STAGES, "items": items, "needs": needs, "now": now,
        "counts": {r["stage"]: r["n"] for r in rows("SELECT stage, COUNT(*) n FROM items GROUP BY stage")},
        "posted_24h": rows("SELECT COUNT(*) n FROM items WHERE published_at>=?", day)[0]["n"],
        "views_total": sum((it["metrics"] or {}).get("views") or 0 for it in items),
        "sources": [{"id": s["id"], "creator": s.get("creator"), "permission": (s.get("permission") or {}).get("type"),
                     "proof": (s.get("permission") or {}).get("proof")} for s in ok],
        "sources_rejected": bad,
        "config": {"privacy": pub.get("privacy"), "uploads_per_day": pub.get("uploads_per_day"),
                   "hours": pub.get("hours"), "paused": pub.get("paused"), "mix": cfg.get("mix")},
        "events": rows("SELECT e.at, e.agent, e.level, e.message, e.item_id, i.title FROM events e "
                       "LEFT JOIN items i ON i.id=e.item_id ORDER BY e.at DESC LIMIT 120"),
    }

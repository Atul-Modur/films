"""Performance monitor: tracks each live video, scores it against the channel, re-weights the
topic strategy, and queues a rewrite for underperformers."""
import json, statistics, time
from datetime import datetime, timezone
from googleapiclient.discovery import build
from .. import auth, db, llm, strategy
from ..jsonout import parse

READY = True
SYSTEM = "You diagnose why a YouTube Short underperformed and write a precise rewrite plan."

def _fetch(yt, yta, vid, since):
    v = yt.videos().list(id=vid, part="statistics,status").execute()["items"]
    if not v:
        return None
    v = v[0]
    m = {"views": int(v["statistics"].get("viewCount", 0)), "likes": int(v["statistics"].get("likeCount", 0)),
         "privacy": v["status"]["privacyStatus"], "avg_view_pct": None, "avg_view_seconds": None, "subs_gained": None}
    try:  # Analytics lags 1-2 days; fine to be empty early on
        r = yta.reports().query(ids="channel==MINE", startDate=since, endDate=datetime.now().strftime("%Y-%m-%d"),
                                metrics="averageViewPercentage,averageViewDuration,subscribersGained",
                                filters=f"video=={vid}").execute()
        if r.get("rows"):
            m["avg_view_pct"], m["avg_view_seconds"], m["subs_gained"] = r["rows"][0]
    except Exception as e:  # surfaced in the log: a silent failure here left the learning loop blind
        m["analytics_error"] = f"{type(e).__name__}: {str(e)[:160]}"
    return m

def _retention(yta, vid, since, item):
    """Retention curve + engaged views ('stayed to watch'). The steepest drop shows the boring moment."""
    end = datetime.now().strftime("%Y-%m-%d")
    out = {"engaged_views": None, "curve": [], "drop_at": None, "drop_scene": None}
    try:
        r = yta.reports().query(ids="channel==MINE", startDate=since, endDate=end, metrics="engagedViews",
                                filters=f"video=={vid}").execute()
        if r.get("rows"):
            out["engaged_views"] = int(r["rows"][0][0])
    except Exception:
        pass
    try:
        r = yta.reports().query(ids="channel==MINE", startDate=since, endDate=end, dimensions="elapsedVideoTimeRatio",
                                metrics="audienceWatchRatio", filters=f"video=={vid}").execute()
        out["curve"] = [[round(a, 3), round(b, 3)] for a, b in (r.get("rows") or [])]
    except Exception:
        pass
    c = out["curve"]
    if len(c) > 5:
        drops = [(c[i][1] - c[i + 1][1], c[i + 1][0]) for i in range(2, len(c) - 1)]  # skip the swipe in second one
        _, at = max(drops)
        out["drop_at"] = at
        try:
            from pathlib import Path
            props = json.loads((Path(item["video_path"] or "").parent / "props.json").read_text(encoding="utf-8"))
            frame, n = at * props["totalFrames"], 0
            for i, s in enumerate(props["scenes"]):
                if s.get("start", 0) <= frame:
                    n = i
            out["drop_scene"] = n
        except Exception:
            pass
    return out

def _check_privacy(con, item):
    """Hourly while not public, so the dashboard can flag videos waiting on a manual 'make public'."""
    if item["privacy"] == "public" or time.time() - (item["privacy_checked_at"] or 0) < 3600:
        return
    yt = build("youtube", "v3", credentials=auth.credentials(), cache_discovery=False)
    v = yt.videos().list(id=item["youtube_id"], part="status").execute()["items"]
    p = v[0]["status"]["privacyStatus"] if v else "deleted"
    upd = {"privacy": p, "privacy_checked_at": time.time()}
    if p == "public":
        upd["published_at"] = time.time()  # performance clock starts when it actually goes public
        db.log(con, item["id"], "monitor", "now public, tracking performance")
    db.update_item(con, item["id"], **upd)

def run_item(con, cfg, item):
    _check_privacy(con, item)
    item = con.execute("SELECT * FROM items WHERE id=?", (item["id"],)).fetchone()
    if item["privacy"] != "public":
        return
    hours = (time.time() - item["published_at"]) / 3600
    checkpoints = cfg["schedule"]["monitor_checkpoints_hours"]
    done = {round(r[0]) for r in con.execute("SELECT hours_since_publish FROM metrics WHERE item_id=?", (item["id"],))}
    due = [c for c in checkpoints if hours >= c and c not in done]
    if not due:
        return
    creds = auth.credentials()
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    yta = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
    since = datetime.fromtimestamp(item["published_at"], timezone.utc).strftime("%Y-%m-%d")
    m = _fetch(yt, yta, item["youtube_id"], since)
    if m is None:
        db.update_item(con, item["id"], stage="failed")
        db.log(con, item["id"], "monitor", "video no longer exists on YouTube", level="error")
        return
    c = due[0]
    con.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?,?,?)", (item["id"], time.time(), c, m["views"],
                m["avg_view_pct"], m["avg_view_seconds"], m["likes"], m["subs_gained"]))
    ret = _retention(yta, item["youtube_id"], since, item)
    con.execute("INSERT INTO retention VALUES (?,?,?,?,?,?,?)", (item["id"], time.time(), m["views"],
                ret["engaged_views"], json.dumps(ret["curve"]), ret["drop_at"], ret["drop_scene"]))
    con.commit()
    stayed = f", {100 * ret['engaged_views'] / m['views']:.0f}% stayed" if ret["engaged_views"] and m["views"] else ""
    drop = f", biggest drop in scene {ret['drop_scene'] + 1}" if ret["drop_scene"] is not None else ""
    db.log(con, item["id"], "monitor", f"{c}h: {m['views']} views, {m['avg_view_pct'] or '?'}% avg viewed{stayed}{drop}")
    if m.get("analytics_error"):
        db.log(con, item["id"], "monitor", "YouTube Analytics failed: " + m["analytics_error"], level="warn")

    if c == max(checkpoints):
        db.update_item(con, item["id"], stage="done")
    if item["lang"]:  # dubbed version: its numbers feed the localizer's language weights and research, nothing else
        return
    if c != cfg["monitor"]["judge_at_hours"]:
        return
    peers = [r[0] for r in con.execute("SELECT m.views FROM metrics m JOIN items i ON i.id=m.item_id "
                                       "WHERE m.hours_since_publish=? AND m.item_id != ? AND i.lang IS NULL", (c, item["id"]))]
    median = statistics.median(peers) if len(peers) >= 3 else cfg["monitor"]["baseline_views"]
    score = (m["views"] + 1) / (median + 1)
    brief = json.loads(item["brief"])
    strategy.reweight(strategy.load(cfg), {brief.get("lane", ""): score},
                      f"'{item['title']}' scored {score:.2f}x median at {c}h")
    db.log(con, item["id"], "monitor", f"score {score:.2f}x channel median ({median:.0f} views)")

    is_rewrite = item["parent_id"] is not None
    if score < cfg["monitor"]["rewrite_below"] and not is_rewrite:
        script = json.loads(item["script"])
        prompt = f"""Our Short underperformed: {m['views']} views at {c}h vs channel median {median:.0f};
average viewed {m['avg_view_pct']}%; engaged (stayed to watch) {ret['engaged_views']} of {m['views']} views;
steepest retention drop at {ret['drop_at']} of the video (scene index {ret['drop_scene']}): that sentence was boring, fix or cut it.
Script: {json.dumps(script)}
Top trending titles right now: {[r[0] for r in con.execute("SELECT title FROM trends ORDER BY views_per_hour DESC LIMIT 10")]}
Diagnose the likely cause (hook, topic, title, pacing, payoff) and say whether a rewrite is worth it.
JSON only: {{"diagnosis": "...", "rewrite": true, "plan": "concrete changes for the writer"}}"""
        d = parse(llm.ask(prompt, cfg, model_key="reviewer", system=SYSTEM, con=con, item_id=item["id"]))
        db.log(con, item["id"], "monitor", "diagnosis: " + d["diagnosis"])
        if d.get("rewrite"):
            nid = db.create_item(con, stage="rewrite", parent_id=item["id"], title=item["title"] + " (v2)",
                                 brief=brief, review_notes=d["diagnosis"] + " PLAN: " + d["plan"])
            db.log(con, nid, "monitor", f"rewrite queued for #{item['id']}")

"""Publisher: uploads reviewed videos on a schedule with AI disclosure set."""
import json, os, time
from datetime import datetime
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from pathlib import Path
from .. import auth, db

ROOT = Path(__file__).resolve().parent.parent.parent

READY = True

def _slot_open(con, cfg):
    """publish.hours are slot START times (local). Once a slot's time has passed, one upload is allowed
    for it, even if the run that notices is hours late, so a slow or skipped GitHub schedule still posts
    that day. Uploads already done today use up the earliest slots, so nothing is posted twice."""
    p = cfg["publish"]
    if p.get("paused"):
        return False
    now = datetime.now()
    slots = sorted(p["hours"])[:cfg["limits"]["uploads_per_day"]]
    due = sum(1 for h in slots if now.hour >= h)
    post_now = os.getenv("FILMS_POST_NOW") == "1"  # Atul asked to post right away: skip the slot times, keep the daily cap
    if post_now:
        due = len(slots)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    q = "FROM events WHERE agent='publisher' AND message LIKE 'uploaded as%'"   # English originals only
    done = con.execute(f"SELECT COUNT(*) {q} AND at >= ?", (day_start,)).fetchone()[0]
    last = con.execute(f"SELECT MAX(at) {q}").fetchone()[0] or 0
    return done < due and time.time() - last > (600 if post_now else 3600)  # post_now still posts one at a time

def _dub_slot_open(con, cfg):
    """Dubbed versions post as soon as they're ready, at most localize.uploads_per_day a day (own budget,
    separate from the English slots), and not within 2 hours of each other."""
    if cfg["publish"].get("paused"):
        return False
    lc = cfg.get("localize") or {}
    day_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    q = "FROM events WHERE agent='publisher' AND message LIKE 'uploaded dub%'"
    done = con.execute(f"SELECT COUNT(*) {q} AND at >= ?", (day_start,)).fetchone()[0]
    last = con.execute(f"SELECT MAX(at) {q}").fetchone()[0] or 0
    return done < int(lc.get("uploads_per_day", 2)) and time.time() - last > 2 * 3600

def _description(script):
    """Writer's 2-3 sentences + hashtags, always with #shorts so YouTube files it as a Short."""
    d = (script.get("description") or "").strip()
    if "#shorts" not in d.lower():
        d += ("\n\n" if d else "") + "#shorts"
    return d[:4900]

def run_item(con, cfg, item):
    lang = item["lang"] if "lang" in item.keys() else None
    if not (_dub_slot_open(con, cfg) if lang else _slot_open(con, cfg)):
        return
    script = json.loads(item["script"])
    video = Path(item["video_path"] or "")
    if not video.exists():  # path saved on another machine (laptop <-> cloud): use this machine's output folder
        video = ROOT / "output" / str(item["id"]) / "video.mp4"
    from .. import sync
    sync.set_now("publisher", item["id"], "uploading to YouTube", step="upload")
    yt = build("youtube", "v3", credentials=auth.credentials(), cache_discovery=False)
    desc = _description(script)
    if lang and script.get("original_youtube_id"):
        desc += f"\n\nEnglish: https://youtube.com/shorts/{script['original_youtube_id']}"
    body = {
        "snippet": {"title": script["title"][:100], "description": desc[:4900],
                    "tags": script.get("tags", [])[:15], "categoryId": "27",  # Education
                    # tells YouTube which audience this is for (dubbed versions go to that language's viewers)
                    "defaultLanguage": lang or "en", "defaultAudioLanguage": lang or "en"},
        "status": {"privacyStatus": cfg["publish"]["privacy"], "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    locs = {k: {"title": v["title"][:100], "description": _description(v)}
            for k, v in (script.get("localizations") or {}).items() if v.get("title")}
    if locs:  # translated title + description, shown to viewers whose YouTube is set to that language
        body["localizations"] = locs
    req = yt.videos().insert(part="snippet,status" + (",localizations" if locs else ""), body=body,
                             media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    wanted = cfg["publish"]["privacy"]
    actual = (resp.get("status") or {}).get("privacyStatus") or wanted
    try:  # ask YouTube what it really set (unaudited API projects may be forced to private)
        v = yt.videos().list(id=resp["id"], part="status").execute().get("items", [])
        if v:
            actual = v[0]["status"]["privacyStatus"]
    except Exception:
        pass
    db.update_item(con, item["id"], stage="live", youtube_id=resp["id"], published_at=time.time(),
                   privacy=actual, privacy_checked_at=time.time())
    what = f"uploaded dub ({lang})" if lang else "uploaded"
    db.log(con, item["id"], "publisher", f"{what} as {actual}: https://youtube.com/shorts/{resp['id']}",
           level="info" if actual == wanted else "warn")
    _set_thumbnail(yt, con, item, resp["id"], video.parent / "cover.jpg")
    if actual != wanted:
        db.log(con, item["id"], "publisher", f"asked YouTube for {wanted} but it is {actual}; make it public in YouTube Studio",
               level="warn")

def _set_thumbnail(yt, con, item, video_id, cover):
    """Best effort. As of late 2026 YouTube accepts thumbnails.set for Shorts but may not show it (Shorts take
    their cover from the video, which is why the cover is also the Short's opening frames). Needs a
    phone-verified channel; 50 quota units. Never fails the upload."""
    if not cover.exists():
        return
    try:
        yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(cover), mimetype="image/jpeg")).execute()
        db.log(con, item["id"], "publisher", "cover sent to YouTube as the thumbnail")
    except Exception as e:
        db.log(con, item["id"], "publisher", f"thumbnail not set (the cover is still the video's opening frame): {str(e)[:160]}",
               level="warn")

"""Twitch clip scouting for ALLOWLISTED streamers only (Atul, 2026-12-09: follow the clipping-page guide's data step;
he has the streamers' permission, recorded per source in clips.yaml).

Helix API (official, free): app access token from TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET, then the streamer's
most-viewed clips from the last N hours. The clip file is fetched with yt-dlp, only for a source whose
permission record (written / clipping_program + proof) passed sources.problems()."""
import json, os, subprocess, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

_token = {"v": None, "exp": 0}

def configured():
    return bool(os.getenv("TWITCH_CLIENT_ID") and os.getenv("TWITCH_CLIENT_SECRET"))

def _auth():
    if _token["v"] and time.time() < _token["exp"] - 60:
        return _token["v"]
    data = urllib.parse.urlencode({"client_id": os.environ["TWITCH_CLIENT_ID"],
                                   "client_secret": os.environ["TWITCH_CLIENT_SECRET"],
                                   "grant_type": "client_credentials"}).encode()
    with urllib.request.urlopen("https://id.twitch.tv/oauth2/token", data=data, timeout=30) as r:
        j = json.loads(r.read())
    _token.update(v=j["access_token"], exp=time.time() + int(j.get("expires_in", 3600)))
    return _token["v"]

def _get(path, **q):
    url = f"https://api.twitch.tv/helix/{path}?{urllib.parse.urlencode(q, doseq=True)}"
    req = urllib.request.Request(url, headers={"Client-Id": os.environ["TWITCH_CLIENT_ID"],
                                               "Authorization": f"Bearer {_auth()}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def clips(login, hours=48, n=20, language="en"):
    """Most-viewed clips of one broadcaster in the last `hours`: [{name, url, ref, duration, views, created, title}]."""
    users = _get("users", login=login).get("data") or []
    if not users:
        return []
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = _get("clips", broadcaster_id=users[0]["id"], started_at=since, first=min(100, n * 3)).get("data") or []
    out = []
    for c in sorted(data, key=lambda c: -int(c.get("view_count") or 0)):
        if language and c.get("language") and not c["language"].startswith(language):
            continue
        out.append({"name": c.get("title") or c["id"], "url": c["url"], "ref": f"twitch:{c['id']}",
                    "duration": float(c.get("duration") or 0), "views": int(c.get("view_count") or 0),
                    "created": c.get("created_at"), "title": c.get("title"), "game_id": c.get("game_id"),
                    "clipper": c.get("creator_name"), "size": 0})
        if len(out) >= n:
            break
    return out

def download(url, dest):
    """Fetch one clip file (allowlisted sources only; the caller checks the permission record)."""
    subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", "best[ext=mp4]/best", "-o", str(dest), url],
                   check=True, timeout=600)
    return dest

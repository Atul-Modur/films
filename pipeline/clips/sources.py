"""The allowlist: where footage may come from, and fetching it.

Only creators listed in clips.yaml with a permission record are used. Footage is fetched ONLY from files
put up for clippers (a public Google Drive folder or direct file links), never ripped from YouTube or Twitch,
whose terms forbid downloading. Downloads are cached in media/clips/ for the length of a run."""
import json, os, random, re, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CACHE = ROOT / "media" / "clips"
PERMISSION_TYPES = {"own", "clipping_program", "written", "free_license"}
# free_license: public-domain / CC0 / CC BY video found through Wikimedia Commons' official API (commons_search).
# The license is checked file by file (stock.OK_LICENSES); author + license go in the description.
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
BLOCKED_HOSTS = ("youtube.com", "youtu.be", "twitch.tv", "tiktok.com", "instagram.com", "kick.com")

def problems(src):
    """Why a source can't be used (empty list = OK)."""
    out = []
    p = src.get("permission") or {}
    if p.get("type") not in PERMISSION_TYPES:
        out.append(f"permission.type must be one of {sorted(PERMISSION_TYPES)}")
    if not str(p.get("proof") or "").strip():
        out.append("permission.proof is empty (link to the clipping program, rules or message)")
    if not (src.get("drive_folder") or src.get("files") or src.get("commons_search") or src.get("twitch")):
        out.append("no footage: add drive_folder, files, commons_search or twitch")
    if src.get("twitch") and p.get("type") not in ("written", "clipping_program"):
        out.append("twitch sources need permission.type written or clipping_program (+ proof)")
    if src.get("commons_search") and p.get("type") != "free_license":
        out.append("commons_search needs permission.type free_license")
    for u in [src.get("drive_folder") or "", *(src.get("files") or [])]:
        if any(h in u for h in BLOCKED_HOSTS):
            out.append(f"{u[:60]}: platform pages can't be downloaded (their terms forbid it); "
                       "use the raw files the creator shares for clippers")
    if p.get("type") not in ("own", "free_license") and not src.get("credit"):
        out.append("credit is empty (how to credit the creator, e.g. @name)")
    return out

def allowed(cfg):
    """(usable sources, {source id: problems})."""
    ok, bad = [], {}
    for s in cfg.get("sources") or []:
        sid = str(s.get("id") or "").strip()
        if not re.fullmatch(r"[a-z0-9_-]{1,40}", sid):
            bad[sid or "?"] = ["id must be lowercase letters, digits, - or _"]
            continue
        pr = problems(s)
        if pr:
            bad[sid] = pr
        else:
            ok.append(s)
    return ok, bad

def for_story(cfg):
    ok, _ = allowed(cfg)
    return [s for s in ok if s.get("use_for_story", (s.get("permission") or {}).get("type") == "own")]

# ---- listing and fetching files ----

def _drive_id(url):
    m = re.search(r"/folders/([A-Za-z0-9_-]+)", url) or re.search(r"/d/([A-Za-z0-9_-]+)", url) \
        or re.search(r"[?&]id=([A-Za-z0-9_-]+)", url)
    return m.group(1) if m else None

def _get_json(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read().decode())

def list_files(src):
    """[{name, url, size}] for a source. Drive folders are listed with the Drive API (public folders, API key)."""
    out = []
    key = os.getenv("YOUTUBE_API_KEY", "")
    folder = _drive_id(src.get("drive_folder") or "")
    if folder and key:
        q = urllib.parse.quote(f"'{folder}' in parents and trashed=false and mimeType contains 'video/'")
        token = ""
        for _ in range(10):
            j = _get_json(f"https://www.googleapis.com/drive/v3/files?q={q}&key={key}&pageSize=200"
                          f"&fields=nextPageToken,files(id,name,size,videoMediaMetadata(durationMillis))"
                          + (f"&pageToken={token}" if token else ""))
            for f in j.get("files", []):
                dur = int((f.get("videoMediaMetadata") or {}).get("durationMillis") or 0) / 1000 or None
                out.append({"name": f["name"], "size": int(f.get("size") or 0), "duration": dur,
                            "url": f"https://www.googleapis.com/drive/v3/files/{f['id']}?alt=media&key={key}",
                            "ref": f"drive:{f['id']}"})
            token = j.get("nextPageToken")
            if not token:
                break
    for u in src.get("files") or []:
        fid = _drive_id(u) if "drive.google.com" in u else None
        if fid and key:
            out.append({"name": fid, "url": f"https://www.googleapis.com/drive/v3/files/{fid}?alt=media&key={key}",
                        "ref": f"drive:{fid}", "size": 0, "duration": None})
        else:
            name = Path(urllib.parse.urlparse(u).path).name or "video.mp4"
            out.append({"name": name, "url": u, "ref": u, "size": 0, "duration": None})
    tw = src.get("twitch")
    if tw:  # the streamer's top clips from the last hours (Helix API); permission checked in problems()
        from . import twitch
        if twitch.configured():
            login = tw if isinstance(tw, str) else tw.get("login")
            hours = float((tw if isinstance(tw, dict) else {}).get("hours", src.get("hours", 48)))
            try:
                out += twitch.clips(login, hours=hours, n=int(src.get("max_clips", 20)))
            except Exception:
                pass
    min_s = float(src.get("min_seconds", 120))
    for q in src.get("commons_search") or []:  # long free-licensed videos (licence checked per file in stock.search)
        from . import stock
        try:
            hits = stock.search("commons", q, n=20)
        except Exception:
            continue
        for h in hits:
            if min_s <= h.get("duration", 0) <= float(src.get("max_seconds", 3600)) and h["url"]:
                out.append({"name": h["desc"][:80], "url": h["url"], "ref": h["id"], "size": 0, "duration": h["duration"],
                            "credit": f"{h['author']} ({h['provider']})", "page": h.get("page"), "commons": True})
    return [f for f in out if f["ref"].startswith(("drive:", "commons-", "twitch:")) or f["name"].lower().endswith(VIDEO_EXT)]

def fetch(src, f, max_bytes=4_000_000_000):
    """Download one file into the cache (once). Returns its local path."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", f["ref"])[-80:]
    dest = CACHE / src["id"] / (safe if safe.lower().endswith(VIDEO_EXT) else safe + ".mp4")
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    if f["ref"].startswith("twitch:"):
        from . import twitch
        return twitch.download(f["url"], dest)
    tmp = dest.with_suffix(".part")
    from .stock import UA  # Wikimedia asks for a descriptive User-Agent
    req = urllib.request.Request(f["url"], headers={"User-Agent": UA})
    n = 0
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as w:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            n += len(b)
            if n > max_bytes:
                raise RuntimeError("file too large")
            w.write(b)
    tmp.rename(dest)
    return dest

def pick_file(src, used_refs, rng=random):
    """A random file from this source, preferring ones we haven't used yet."""
    files = list_files(src)
    if not files:
        return None
    fresh = [f for f in files if f["ref"] not in used_refs]
    if any(f.get("views") for f in fresh):  # Twitch: most-viewed fresh clip first (the guide's "scout wide")
        return max(fresh, key=lambda f: f.get("views") or 0)
    return rng.choice(fresh or files)

"""Free stock footage for story backgrounds (until our own gameplay exists).

Only providers whose license allows free use and editing in videos, fetched through their official APIs:
- Pexels License (https://www.pexels.com/license/): free to use and modify, no attribution required;
  don't sell unaltered copies or imply endorsement by people shown.  Needs PEXELS_API_KEY.
- Pixabay Content License (https://pixabay.com/service/license-summary/): same idea.  Needs PIXABAY_API_KEY.
We still credit the creators in the description. Each Short is a montage of several clips, cut fast."""
import json, os, random, re, subprocess, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CACHE = ROOT / "media" / "stock"
UA = "films-clips/1.0 (https://github.com/Atul-Modur/films)"   # Wikimedia asks API clients to identify themselves
OK_LICENSES = re.compile(r"^(cc0|public domain|pd|cc by \d|cc-by-\d|cc by$|cc-by$)", re.I)   # no share-alike, no NC/ND
LICENSES = {"commons": "https://commons.wikimedia.org/wiki/Commons:Licensing","pexels": "https://www.pexels.com/license/", "pixabay": "https://pixabay.com/service/license-summary/"}

def available(cfg):
    want = ((cfg.get("backgrounds") or {}).get("providers")) or ["commons", "pixabay", "pexels"]
    return [p for p in want if p == "commons" or os.getenv(f"{p.upper()}_API_KEY")]   # Commons needs no key

def _get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())

def search(provider, query, n=15):
    """[{id, url, duration, author, page, provider, license}] (portrait preferred)."""
    q = urllib.parse.quote(query)
    out = []
    if provider == "pexels":
        j = _get(f"https://api.pexels.com/videos/search?query={q}&orientation=portrait&size=medium&per_page={n}",
                 {"Authorization": os.environ["PEXELS_API_KEY"]})
        for v in j.get("videos", []):
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("width") or 0) <= 1440
                     and (f.get("height") or 0) >= 960]
            if not files:
                continue
            f = max(files, key=lambda f: f.get("height") or 0)
            slug = re.sub(r"-\d+/?$", "", (v.get("url") or "").rstrip("/").rsplit("/", 1)[-1]).replace("-", " ")
            out.append({"id": f"pexels-{v['id']}", "url": f["link"], "duration": v.get("duration") or 0, "desc": slug,
                        "author": (v.get("user") or {}).get("name"), "page": v.get("url"), "provider": "Pexels",
                        "license": LICENSES["pexels"]})
    elif provider == "commons":
        # Wikimedia Commons: free-licensed and public-domain video. Only CC0 / public domain / CC BY are used
        # (share-alike or non-commercial licenses are skipped); author + license go in the description.
        j = _get("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6"
                 f"&gsrlimit={min(50, n * 3)}&gsrsearch={urllib.parse.quote('filetype:video ' + query)}"
                 "&prop=videoinfo&viprop=url|size|derivatives|extmetadata")
        for pg in (j.get("query") or {}).get("pages", {}).values():
            vi = (pg.get("videoinfo") or [{}])[0]
            meta = vi.get("extmetadata") or {}
            lic = re.sub(r"<[^>]+>", "", (meta.get("LicenseShortName") or {}).get("value", "")).strip()
            if not OK_LICENSES.match(lic):
                continue
            ders = [d for d in vi.get("derivatives") or [] if "mp4" in (d.get("type") or "") or "webm" in (d.get("type") or "")]
            ders = [d for d in ders if 480 <= (d.get("height") or 0) <= 1080] or ders
            url = max(ders, key=lambda d: d.get("height") or 0)["src"] if ders else vi.get("url")
            dur = float(vi.get("duration") or 0)
            artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()[:80]
            title = re.sub(r"^File:|\.[a-z0-9]+$", "", pg.get("title", ""), flags=re.I)
            desc = re.sub(r"<[^>]+>", "", (meta.get("ImageDescription") or {}).get("value", "")).strip()[:160]
            out.append({"id": f"commons-{pg.get('pageid')}", "url": url, "duration": dur or 20, "desc": f"{title}. {desc}".strip(),
                        "author": artist or "Wikimedia Commons contributor", "page": vi.get("descriptionurl"),
                        "provider": f"Wikimedia Commons, {lic}", "license": lic})
            if len(out) >= n:
                break
    elif provider == "pixabay":
        j = _get(f"https://pixabay.com/api/videos/?key={os.environ['PIXABAY_API_KEY']}&q={q}&per_page={max(3, n)}&safesearch=true")
        for v in j.get("hits", []):
            vids = v.get("videos") or {}
            f = vids.get("large") if (vids.get("large") or {}).get("url") else vids.get("medium")
            if not (f and f.get("url")):
                continue
            out.append({"id": f"pixabay-{v['id']}", "url": f["url"], "duration": v.get("duration") or 0,
                        "desc": v.get("tags") or "",
                        "author": v.get("user"), "page": v.get("pageURL"), "provider": "Pixabay",
                        "license": LICENSES["pixabay"]})
    return [c for c in out if c["duration"] >= 5]

def _fetch(clip):
    p = CACHE / (re.sub(r"[^A-Za-z0-9_-]", "_", clip["id"]) + ".mp4")
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(clip["url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=180) as r, open(p.with_suffix(".part"), "wb") as w:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                w.write(b)
        p.with_suffix(".part").rename(p)
    return p

def find(cfg, query, n=15):
    """All providers' results for one query (errors skipped)."""
    out = []
    for p in available(cfg):
        try:
            out += search(p, query, n)
        except Exception:
            continue
    return out

def cut(src_clip, seconds, out, rng=random, start=None, size=(1080, 1210)):
    """One clip trimmed to `seconds`, normalised to `size` (default the meme window), 30 fps, silent."""
    src = _fetch(src_clip)
    d = min(seconds, max(1.5, src_clip["duration"] - 0.3))
    ss = start if start is not None else rng.uniform(0, max(0.0, src_clip["duration"] - d - 0.2))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ss:.2f}", "-t", f"{d:.2f}", "-i", str(src), "-an",
                    "-vf", f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,crop={size[0]}:{size[1]},fps=30,setsar=1,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)], check=True)
    return d

def _credit(c):
    return {k: c.get(k) for k in ("id", "author", "page", "provider", "license")}

def montage(cfg, seconds, out, rng=random, inserts=()):
    """A silent 1080x1920 background: fast cuts of ONE theme, with optional funny inserts
    [{t, dur, query}] dropped in at those times. Returns (path, credits)."""
    bc = cfg.get("backgrounds") or {}
    if not available(cfg):
        return None, []
    clips = find(cfg, rng.choice(bc.get("queries") or ["parkour"]))
    if not clips:
        return None, []
    rng.shuffle(clips)
    lo, hi = bc.get("cut_seconds", [4, 8])
    ins = sorted([dict(x) for x in inserts if x.get("query")], key=lambda x: x["t"])
    work = Path(out).parent
    parts, credits, t, i = [], [], 0.0, 0
    while t < seconds + 0.3 and i < 60:
        i += 1
        nxt = ins[0] if ins else None
        if nxt and nxt["t"] <= t + 0.3:  # time for a funny insert
            ins.pop(0)
            cand = find(cfg, nxt["query"], 8)
            if cand:
                c = rng.choice(cand)
                seg = work / f"bg{len(parts):02d}.mp4"
                try:
                    d = cut(c, min(float(nxt.get("dur", 2.5)), seconds + 0.3 - t), seg, rng)
                    parts.append(seg); t += d; credits.append(_credit(c))
                    continue
                except Exception:
                    pass
        c = clips[len(parts) % len(clips)]
        want = rng.uniform(lo, hi)
        if nxt:
            want = min(want, max(0.8, nxt["t"] - t))
        want = min(want, seconds + 0.3 - t + 0.05)
        seg = work / f"bg{len(parts):02d}.mp4"
        try:
            d = cut(c, want, seg, rng)
        except Exception:
            continue
        parts.append(seg); t += d
        if c["id"] not in {x["id"] for x in credits}:
            credits.append(_credit(c))
    if not parts:
        return None, []
    lst = work / "bg.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
                   check=True, cwd=str(work))
    for p in parts:
        p.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)
    return Path(out), credits


def picture(query, workdir, rng=random):
    """A silly picture for a pop-up sticker: a free-licensed image from Wikimedia Commons (CC0 / PD / CC BY).
    Returns (path, credit) or (None, None)."""
    try:
        j = _get("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6"
                 f"&gsrlimit=20&gsrsearch={urllib.parse.quote('filetype:bitmap ' + query)}"
                 "&prop=imageinfo&iiprop=url|extmetadata&iiurlwidth=600")
    except Exception:
        return None, None
    pages = list((j.get("query") or {}).get("pages", {}).values())
    rng.shuffle(pages)
    for pg in pages:
        ii = (pg.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = re.sub(r"<[^>]+>", "", (meta.get("LicenseShortName") or {}).get("value", "")).strip()
        if not OK_LICENSES.match(lic) or not ii.get("thumburl"):
            continue
        # Commons search is loose: the file's own title/description must name what we asked for
        about = (pg.get("title", "") + " " + re.sub(r"<[^>]+>", "", (meta.get("ImageDescription") or {}).get("value", ""))).lower()
        words = [w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2]
        nouns = words[-1:] or words
        # a named person ("Napoleon portrait") must be in it too, or we'd show a random stranger
        nouns += [w.lower() for w in re.findall(r"\b[A-Z][a-z]{2,}", query) if w.lower() not in nouns]
        if not all(w in about for w in nouns):
            continue
        p = Path(workdir) / f"pic_{pg.get('pageid')}.jpg"
        try:
            req = urllib.request.Request(ii["thumburl"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                p.write_bytes(r.read())
        except Exception:
            continue
        artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()[:80]
        return p, {"id": f"commons-{pg.get('pageid')}", "author": artist or "Wikimedia Commons contributor",
                   "page": ii.get("descriptionurl"), "provider": f"Wikimedia Commons, {lic}", "license": lic}
    return None, None

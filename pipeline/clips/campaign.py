"""Clipping-program campaigns (Atul, 2026-12-09): clips cut from a raw file the campaign gave us.

A campaign lives under `campaigns:` in clips.yaml (NOT in `sources`, so the normal clip runs never touch it).
Each one names the raw file (a Drive link Atul shares; the campaign sent it), the allowed part (start_s..end),
words every clip must carry (e.g. "Expedia"), hashtags, and switches for our extras. Reach bans AI-generated
content, so campaigns default to: no Spike, no AI voice, no generated visuals. Only the creator's own footage,
real captions from what's said, a hook, the payoff-first cut.

Run: clips mode with clips_kind campaign:<id> (optionally campaign:<id>:<n> for n clips). Nothing posts:
the clips land as 'ready' for Atul's review like every other video while publish is paused."""
import json, os, re, shutil, subprocess, time
from pathlib import Path
import numpy as np
from .. import llm
from ..jsonout import parse
from . import db as cdb, moments, sources

ROOT = Path(__file__).resolve().parent.parent.parent
SWEARS = re.compile(r"\b(f+u+c+k\w*|sh+i+t\w*|bitch\w*|ass(hole)?|damn|n+i+g+\w*|dick\w*|pussy|bastard)\b", re.I)

def _big_dir():
    """Somewhere with room for a multi-GB stream file (GitHub runners have ~70 GB free on /mnt)."""
    for d in [os.getenv("FILMS_BIG_DIR"), "/mnt/films", str(sources.CACHE)]:
        if not d:
            continue
        try:
            Path(d).mkdir(parents=True, exist_ok=True)
            if os.access(d, os.W_OK):
                return Path(d)
        except OSError:
            continue
    return sources.CACHE

def download(c):
    """The campaign's raw file, downloaded once per run (resumable). Platform pages are refused."""
    url = c["file"]
    if any(h in url for h in sources.BLOCKED_HOSTS):
        raise RuntimeError("campaign file must be the raw file the campaign shared, not a platform page")
    fid = sources._drive_id(url) if "drive.google.com" in url else None
    dest = _big_dir() / f"campaign_{c['id']}.mp4"
    if dest.exists() and dest.stat().st_size > 1_000_000:
        return dest
    urls = []
    if fid:
        urls.append(f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t")
        if os.getenv("YOUTUBE_API_KEY"):
            urls.append(f"https://www.googleapis.com/drive/v3/files/{fid}?alt=media&key={os.environ['YOUTUBE_API_KEY']}")
    else:
        urls.append(url)
    free = shutil.disk_usage(dest.parent).free
    for u in urls:
        tmp = dest.with_suffix(".part")
        r = subprocess.run(["curl", "-sSL", "--fail", "--retry", "5", "--retry-delay", "5", "-C", "-",
                            "-o", str(tmp), u], capture_output=True, text=True)
        if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 1_000_000:
            with open(tmp, "rb") as fh:
                head = fh.read(64)
            if b"<html" not in head.lower() and b"<!doctype" not in head.lower():
                tmp.rename(dest)
                return dest
        tmp.unlink(missing_ok=True)
        print(f"campaign download via {u.split('?')[0]} failed: {(r.stderr or '')[-200:]} (free disk {free // 2**30} GB)")
    raise RuntimeError("couldn't download the campaign file (is the Drive link set to 'anyone with the link'?)")

def transcript(c, path, start, end):
    """Word timestamps (absolute seconds) for the allowed part, cached in data/ so later runs skip whisper."""
    cache = ROOT / "data" / f"campaign_{c['id']}_words.json"
    if cache.exists():
        j = json.loads(cache.read_text())
        if j.get("start") == start and j.get("end") == round(end, 1):
            return j["words"]
    words = []
    step = 1800.0  # half-hour pieces keep memory small; a word on a seam may be lost, that's fine
    t = start
    while t < end:
        part = moments.transcribe(path, t, min(end, t + step))
        words += [{**w, "t": round(w["t"] + t, 2), "end": round(w["end"] + t, 2)} for w in part]
        t += step
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"start": start, "end": round(end, 1), "words": words}))
    return words

def _clean(w):
    return SWEARS.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), w)

def _hype(path, start, end):
    """Loudness (dB) per moments.HOP seconds of the allowed part, from a small mono copy of its audio."""
    wav = _big_dir() / "campaign_audio.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(end - start), "-i", str(path),
                    "-vn", "-ac", "1", "-ar", str(moments.SR), str(wav)], check=True)
    try:
        rms = moments.loudness(wav)
    finally:
        wav.unlink(missing_ok=True)
    return 20 * np.log10(rms + 1) if len(rms) else np.zeros(1)

SYSTEM = """You cut sponsored clips for a clipping campaign. The brand deal is the whole point: every clip must be
ABOUT the sponsor moment (the brand is named or clearly what's happening), and must never make the creator or the
brand look bad. You only pick real moments from the transcript; never invent what was said or where they're going.
Captions follow the transcript. Destinations must be exactly what the transcript says; if it's unclear where they're
going in a moment, don't name a place for it (pick another moment). Fine for teens."""

def plan(con, cfg, c, words, hype, n, redo=False):
    sents = moments.sentences(words)
    used = [] if redo else con.execute("SELECT start, end FROM used WHERE source_id=?", (f"campaign:{c['id']}",)).fetchall()
    used = [(r["start"], r["end"]) for r in used]
    must = [m.lower() for m in c.get("must_mention") or []]
    keys = [k.lower() for k in (c.get("keywords") or [])] + must
    med = float(np.median(hype))
    lines = []
    for s in sents:
        if any(not (s["end"] <= a or s["start"] >= b) for a, b in used):
            continue
        i0 = int((s["start"] - c["start_s"]) / moments.HOP)
        seg = hype[max(0, i0): i0 + int((s["end"] - s["start"]) / moments.HOP) + 2]
        loud = float(np.max(seg) - med) if len(seg) else 0.0
        hit = any(k in s["text"].lower() for k in keys)
        lines.append((s, loud, hit))
    text = lambda L: "\n".join(f"[{s['start']:.1f}-{s['end']:.1f}]{' LOUD' if loud > 8 else ''} {s['text']}" for s, loud, _ in L)
    shown = text(lines)
    if len(shown) > 110_000:  # very long: keep what's near a sponsor/keyword mention
        hits = [s["start"] for s, _, h in lines if h]
        lines = [x for x in lines if any(abs(x[0]["start"] - t) < 150 for t in hits)] or lines[:2500]
        shown = text(lines)[:110_000]
    lo, hi = c.get("length_s", [15, 45])
    prompt = f"""Campaign: {c.get('name')}  Creator: {c.get('creator')}
Campaign rules (follow ALL): {c.get('rules')}
Every clip must mention: {', '.join(c.get('must_mention') or [])}. Required hashtags: {' '.join(c.get('hashtags') or [])}.
Channel style for titles: {c.get('title_style') or 'casual, hooky, honest'}
Atul's taste, from the reference videos he sent (copy their pacing, hook style and humour; the campaign rules above
win wherever they clash, e.g. no AI voice, no other logos):
{(cfg.get('style_notes') or '-')[:6000]}

Transcript of the allowed footage (absolute seconds; LOUD = big reaction):
{shown}

Pick the {n} FUNNIEST DIFFERENT moments for {lo}-{hi} s Shorts. The audience is 13-15 year olds on Shorts and
TikTok in late 2026 who love brainrot humour: they want chaotic, loud, unhinged-but-wholesome Speed energy (brainrot moments: screaming, barking, running,
backflips, random noises, out-of-nowhere chaos, overreacting, roasting chat playfully, absurd misunderstandings, a fan's insane reaction), not ad talk.
The best clip is a hilarious Speed moment that happens BECAUSE of the sponsor (the trip, the destination, the
surprise). A dry explanation of the deal is NOT funny: skip it. Score each 1-10 for "would a 13-15 year old send this to
the group chat" (hook in the first 2 s, laugh or shock, makes sense with no context, sponsor clearly in it).
Skip anything under 7. Hooks and punchlines in current slang kids actually use (not cringe adult-trying-to-be-young;
no outdated memes); keep them positive. Each clip starts on a
sentence start and ends on a sentence end, with a payoff (the reaction) at ~70-85% of the cut.

Reply with JSON only:
{{"clips": [{{"start": 0.0, "end": 30.0, "score": 8, "why": "one line",
  "destination": "exact place from the transcript, or empty if none is said",
  "brand_in_clip": "quote where the sponsor is mentioned or shown, from the transcript",
  "title": "under 70 chars, casual, names the brand, true to the clip",
  "hook": "3-7 words ALL CAPS shown on top; must contain {(c.get('must_mention') or ['the brand'])[0].upper()} and the destination if there is one",
  "payoff_t": 12.0, "punchline": "1-3 WORDS shown on the reaction, positive",
  "zooms": [{{"t": 3.0, "dur": 0.6, "scale": 1.3}}],
  "sounds": [{{"t": 5.0, "name": "vine_boom|bruh|airhorn|boing|wow|record_stop|whoosh|ding|riser|drum_hit"}}],
  "emphasis": ["words to colour"],
  "description": "1-2 sentences naming the brand and destination accurately, then the required hashtags",
  "tags": ["..."]}}]}}
payoff_t, zooms and sounds are seconds from the clip's start. 1-2 zoom punches on the biggest reactions (Speed's
face or the fan's), 1-3 meme sounds on beats, never over the key words. Hook ideas that fit this audience: mock-epic
"THE EXPEDIA HONG KONG INCIDENT", "POV: SPEED CALLS YOU WITH $10,000", or the fan's name + destination. No emoji
in hook/punchline (the font can't draw them)."""
    p = parse(llm.ask(prompt, cfg, model_key="clips_editor", system=SYSTEM, timeout=600))
    out = []
    for x in sorted(p.get("clips") or [], key=lambda x: -float(x.get("score", 0))):
        if float(x.get("score", 0)) < float(c.get("min_score", 7)) or len(out) >= n:
            continue
        a, b = float(x["start"]), float(x["end"])
        if b - a < 6 or a < c["start_s"] - 1:
            continue
        a, b = moments.snap(a, min(b, a + hi), sents, c["start_s"], b + 4)
        if any(not (b <= s or a >= e) for s, e in [(o["abs_start"], o["abs_end"]) for o in out]):
            continue
        x["abs_start"], x["abs_end"] = a, b
        out.append(x)
    return out

def _fix_text(c, x):
    """Enforce the campaign's must-mention words and hashtags whatever the model wrote."""
    brand = (c.get("must_mention") or [""])[0]
    hook = (x.get("hook") or "").upper().strip()
    if brand and brand.upper() not in hook:
        hook = f"{brand.upper()} " + hook
    x["hook"] = hook[:60]
    d = (x.get("description") or "").strip()
    for m in c.get("must_mention") or []:
        if m.lower() not in d.lower():
            d = f"{m}: " + d
    for h in c.get("hashtags") or []:
        if h.lower() not in d.lower():
            d += f" {h}"
    x["description"] = d
    t = (x.get("title") or "").strip()
    if brand and brand.lower() not in t.lower():
        t = f"{t} ({brand})"
    for h in c.get("title_hashtags") or []:
        if h.lower() not in t.lower() and len(t) + len(h) < 99:
            t += f" {h}"
    x["title"] = t[:100]
    return x

def run(con, cfg, cid, n=None, set_now=lambda *a: None, redo=False):
    """redo: recut from the whole allowed part (earlier unposted cuts of this campaign are replaced)."""
    from .editor import make
    from .runner import _finish
    c = next((x for x in cfg.get("campaigns") or [] if x.get("id") == cid), None)
    if not c:
        print(f"no campaign '{cid}' in clips.yaml")
        return []
    if not str((c.get("permission") or {}).get("proof") or "").strip():
        print(f"campaign {cid}: permission.proof is empty, not clipping")
        return []
    n = int(n or c.get("clips_per_run", 3))
    set_now(f"downloading the {c.get('name')} file")
    t0 = time.time()
    path = download(c)
    dur, w, h, has_a = moments.duration(path)
    print(f"campaign {cid}: file {path.stat().st_size / 2**30:.1f} GB, {dur / 3600:.2f} h, {w}x{h}, "
          f"downloaded in {time.time() - t0:.0f}s")
    start, end = float(c.get("start_s", 0)), min(dur, float(c.get("end_s") or dur))
    if dur < start + 60 and c.get("file_may_be_trimmed", True):  # shorter than the start time: the file IS the segment
        print(f"campaign {cid}: file ({dur:.0f}s) is shorter than start_s; treating the whole file as the allowed part")
        start, c = 0.0, {**c, "start_s": 0.0}
    if end - start < 30:
        print(f"campaign {cid}: allowed part is only {end - start:.0f}s of a {dur:.0f}s file; check start_s")
        return []
    set_now("transcribing the allowed part")
    words = transcript(c, path, start, end)
    hits = sum(1 for x in words if any(m.lower() in x["word"].lower() for m in c.get("must_mention") or []))
    print(f"campaign {cid}: {len(words)} words in {end - start:.0f}s; '{'/'.join(c.get('must_mention') or [])}' said {hits}x")
    if hits == 0 and c.get("must_mention"):
        print(f"campaign {cid}: the sponsor is never mentioned in the allowed part: wrong file or wrong start_s? Not clipping.")
        return []
    hype = _hype(path, start, end)
    set_now("picking the sponsor moments")
    picks = plan(con, cfg, c, words, hype, n, redo=redo)
    if redo and picks:  # the old unposted cuts are replaced by these
        con.execute("UPDATE items SET stage='skipped', notes='replaced by a recut' WHERE stage='ready' AND source LIKE ?",
                    (f'%"campaign": "{cid}"%',))
        con.commit()
    print(f"campaign {cid}: {len(picks)} clips picked")
    made = []
    for x in picks:
        x = _fix_text(c, x)
        a, b = x["abs_start"], x["abs_end"]
        pay = x.get("payoff_t")
        L = b - a
        ok_t = lambda xs, k: [z for z in (xs or []) if 0 <= float(z.get("t", -1)) < L][:k]
        p = {**x, "spike": [], "popups": [], "sounds": [{"vol": 0.5, **z} for z in ok_t(x.get("sounds"), 3)],
             "zooms": ok_t(x.get("zooms"), 2), "framing": c.get("framing", "fill"),
             "no_music": not c.get("music", False), "music_vol": c.get("music_volume"),
             "trim_bottom": c.get("trim_bottom", 0),
             "payoff_t": pay if pay is not None and 2 <= float(pay) <= b - a - 0.5 else None,
             "payoff_sound": "whoosh",
             "words": [{**wd, "word": _clean(wd["word"]), "t": round(wd["t"] - a, 2), "end": round(wd["end"] - a, 2)}
                       for wd in words if a <= wd["t"] < b]}
        info = {"source_id": f"campaign:{cid}", "creator": c.get("creator"), "credit": c.get("credit"),
                "file": f"campaign:{cid}", "start": a, "end": b, "permission": c.get("permission"),
                "role": "clip", "campaign": cid, "destination": x.get("destination")}
        item_id = cdb.create(con, "clip", stage="rendering")
        cdb.update(con, item_id, title=x["title"], plan=p, source=info)
        cdb.log(con, item_id, "campaign", f"{c.get('name')}: {x.get('why', '')[:160]} ({a:.0f}-{b:.0f}s)")
        set_now(f"cutting campaign clip {len(made) + 1}/{len(picks)}", item_id)
        try:
            item = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
            out = make(con, cfg, item, path)
            from .lore import _loudnorm  # stream audio is hot (-7 LUFS): -14 like every Short
            _loudnorm(out)
            con.execute("INSERT INTO used VALUES (?,?,?,?,?,?)", (f"campaign:{cid}", info["file"], a, b, item_id, time.time()))
            con.commit()
            _finish(con, item_id, out)
            made.append(item_id)
        except Exception as e:
            cdb.update(con, item_id, stage="failed")
            cdb.log(con, item_id, "campaign", f"render failed: {str(e)[:300]}", "error")
    if c.get("delete_after", True):  # nothing of the raw stream is kept after the run
        path.unlink(missing_ok=True)
    return made

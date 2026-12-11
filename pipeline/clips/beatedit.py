"""Phonk edits (Atul's reference eRlAVNZnOQ0, 2026-12-09): a 12-16 s montage cut hard ON THE BEAT of a real
phonk track, punch-in zooms on the drops, one short line of text. Ours: free-licensed stock clips of one
absurd theme ("cats with villain aura", "Apollo astronauts but it's a drift edit"), never game characters
or other people's footage, and only tracks we're licensed to use (music.tracks)."""
import json, random, subprocess, wave
from pathlib import Path
import numpy as np
from .. import llm
from ..jsonout import parse
from . import db as cdb, music, render, stock

SYSTEM = """You plan beat-synced "phonk edit" Shorts for a teen gaming/meme channel: hard cuts on every beat,
punch-in zooms on the drop, one short line of text. The joke is treating something harmless with way too much
aura: animals, toddlers' toys, office chairs, astronauts, pigeons, Roombas, grandma's driving...
Pick ONE theme that works with free stock video and give 4-6 simple stock search words for it.
Text: one line, lowercase or Title, max 7 words ("he's not a cat, he's a menace", "aura +1000",
"the pigeon remembers"). No real tragedies, weapons, accidents with victims, real identifiable kids, or
copyrighted characters. Fine for 13+."""

def _beats(wav_path, start_hint=0.0):
    """Beat times (s) of a mono WAV: onset envelope -> tempo by autocorrelation -> phase-aligned grid."""
    with wave.open(str(wav_path)) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    hop = 512
    n = len(a) // hop
    if n < 20:
        return [], 0
    frames = a[: n * hop].reshape(n, hop)
    spec = np.abs(np.fft.rfft(frames * np.hanning(hop), axis=1))
    flux = np.maximum(0, np.diff(np.log1p(spec), axis=0)).sum(axis=1)
    flux = np.concatenate([[0], flux])
    flux = (flux - flux.mean()) / (flux.std() + 1e-9)
    fps = sr / hop
    lags = np.arange(int(fps * 60 / 180), int(fps * 60 / 70) + 1)
    ac = np.array([np.dot(flux[:-l], flux[l:]) for l in lags])
    bpms = 60 * fps / lags
    ac = ac * np.exp(-0.5 * (np.log2(bpms / 125) / 0.6) ** 2)  # prefer musically sensible tempos (~90-160)
    period = lags[int(np.argmax(ac))] / fps
    # phase: the offset whose grid collects the most onset energy
    offs = np.arange(0, period, 1 / fps)
    score = [flux[np.clip((np.arange(o, n / fps, period) * fps).astype(int), 0, n - 1)].sum() for o in offs]
    o = offs[int(np.argmax(score))]
    return [round(float(t), 3) for t in np.arange(o, n / fps, period)], round(60 / period)

def plan(con, cfg, item_id):
    told = [r["title"] for r in con.execute("SELECT title FROM items WHERE kind='edit' AND title IS NOT NULL ORDER BY id DESC LIMIT 40")]
    prompt = f"""Channel style: {cfg.get("style_notes") or "-"}
Edits already posted (new theme please): {json.dumps(told) if told else "none"}
Reply with JSON only:
{{"theme": "short", "queries": ["4-6 stock video search words"], "text": "one line, max 7 words",
  "title": "channel-style title (casual, one emoji pair, #phonk #edit + one topic tag)",
  "description": "one short line + 3 hashtags", "tags": ["..."],
  "send_to": {{"who": "who a viewer sends this to", "they_type": "what they'd type"}}}}"""
    p = parse(llm.ask(prompt, cfg, model_key="clips_writer", system=SYSTEM, timeout=300))
    if not p.get("queries"):
        return None
    return p

def make(con, cfg, item, rng=random):
    p = json.loads(item["plan"])
    work = cdb.OUT / str(item["id"])
    work.mkdir(parents=True, exist_ok=True)
    secs = float((cfg.get("edits") or {}).get("seconds", 14))
    # the music decides the cuts: take the loudest stretch of a real track
    mus, mcred = music.get(cfg, "edit", work / "music_full.wav", 60.0, seed=item["id"] * 13, mood="phonk")
    with wave.open(str(mus)) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    win = int(sr * secs)
    rms = np.sqrt(np.convolve(a * a, np.ones(sr) / sr, mode="valid"))[::sr // 4]
    best = int(np.argmax([rms[i: i + int(secs * 4)].mean() for i in range(max(1, len(rms) - int(secs * 4)))])) / 4
    seg = work / "music.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{best:.2f}", "-t", f"{secs:.2f}", "-i", str(mus),
                    "-af", f"afade=t=out:st={secs - 0.6:.2f}:d=0.6", str(seg)], check=True)
    Path(mus).unlink(missing_ok=True)
    beats, bpm = _beats(seg)
    beats = [b for b in beats if 0.2 < b < secs - 0.2]
    # cut points: every beat (fast) at high tempo every 2 beats; zoom punches every 4th cut
    step = 2 if bpm > 110 else 1
    cuts = [0.0] + beats[step - 1::step] + [secs]
    cuts = [c for i, c in enumerate(cuts) if i == 0 or c - cuts[i - 1] > 0.25]
    if cuts[-1] < secs:
        cuts.append(secs)
    pool = []
    import re
    for q in p["queries"][:6]:
        noun = (re.findall(r"[a-z]+", q.lower()) or [""])[-1]  # stock search is loose: keep clips that name it
        pool += [c for c in stock.find(cfg, q, 8) if c.get("duration", 0) >= 3
                 and noun in (c.get("desc") or "").lower()]
    if len(pool) < 3:
        return None, None
    rng.shuffle(pool)
    parts, credits, used = [], [], {}
    for i in range(len(cuts) - 1):
        d = cuts[i + 1] - cuts[i]
        c = pool[i % len(pool)]
        k = used.get(c["id"], 0)
        used[c["id"]] = k + 1
        out = work / f"part{i:03d}.mp4"
        try:
            stock.cut(c, d, out, rng=rng, size=(1080, 1920))
        except Exception:
            continue
        parts.append(out)
        if k == 0:
            credits.append({x: c.get(x) for x in ("id", "author", "page", "provider", "license")})
    if not parts:
        return None, None
    lst = work / "parts.txt"
    lst.write_text("".join(f"file '{x.name}'\n" for x in parts))
    mont = work / "montage.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-r", "30", str(mont)], check=True)
    for x in parts:
        x.unlink(missing_ok=True)
    zooms = [{"t": cuts[i], "dur": min(0.35, cuts[i + 1] - cuts[i]), "scale": 1.18}
             for i in range(3, len(cuts) - 1, 4)]
    out = work / "video.mp4"
    render.render(out, work, video=mont, start=0, length=secs, framing="fill", keep_source_audio=False,
                  zooms=zooms, layout="full", top_text=p.get("text"), top_style="Mid", music=seg, music_vol=1.0)
    mont.unlink(missing_ok=True); seg.unlink(missing_ok=True)
    src = {"source_id": "stock", "role": "edit", "stock": credits,
           "permission": {"type": "stock_license", "proof": ", ".join(sorted({c.get("license") or "" for c in credits}))}}
    if mcred:
        src["music"] = mcred
    p["edit"] = {"bpm": bpm, "cuts": len(cuts) - 1}
    cdb.update(con, item["id"], plan=p)
    return out, src

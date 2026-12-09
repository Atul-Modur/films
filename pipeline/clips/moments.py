"""Finds the moments worth clipping in a long gameplay video.

Hype moments are loud compared with the stretch around them (screams, laughs, explosions, chat going
off on stream). We score every half second by loudness against a rolling baseline, take the strongest
peaks, then (optionally) transcribe just those windows so Claude can judge which one is actually funny."""
import json, subprocess
from pathlib import Path
import numpy as np

SR = 4000          # plenty for loudness
HOP = 0.5          # seconds per loudness step

def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_type",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    has_audio = any(s.get("codec_type") == "audio" for s in j.get("streams", []))
    return float(j["format"]["duration"]), int(v.get("width") or 0), int(v.get("height") or 0), has_audio

def loudness(path):
    """RMS per HOP seconds (streamed, so a 4-hour VOD needs little memory)."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], stdout=subprocess.PIPE)
    step = int(SR * HOP) * 2
    out, buf = [], b""
    while True:
        b = p.stdout.read(1 << 20)
        if not b:
            break
        buf += b
        n = len(buf) // step * step
        if n:
            a = np.frombuffer(buf[:n], dtype=np.int16).astype(np.float32).reshape(-1, step // 2)
            out.extend(np.sqrt(np.mean(a * a, axis=1)).tolist())
            buf = buf[n:]
    p.wait()
    return np.array(out, dtype=np.float32)

def candidates(path, n=6, length=(18, 45), avoid=()):
    """Up to n windows [{start, end, peak, score}] around the strongest hype moments.
    `avoid` = [(start, end)] already used from this file."""
    dur, *_ = duration(path)
    lo, hi = length
    if dur <= hi + 5:  # already a short clip (creators often share pre-cut clips): the whole thing
        return [{"start": 0.0, "end": round(dur, 2), "peak": dur / 2, "score": 1.0}]
    rms = loudness(path)
    if len(rms) < 10:
        return []
    db = 20 * np.log10(rms + 1)
    k = max(1, int(3 / HOP))
    smooth = np.convolve(db, np.ones(k) / k, mode="same")
    w = int(120 / HOP)  # baseline = median of the surrounding 2 minutes
    base = np.array([np.median(smooth[max(0, i - w // 2): i + w // 2 + 1]) for i in range(0, len(smooth), 4)])
    base = np.repeat(base, 4)[: len(smooth)]
    score = smooth - base
    order = np.argsort(-score)
    picks = []
    for i in order:
        t = i * HOP
        if score[i] <= 1.5 or len(picks) >= n:
            break
        if any(abs(t - p["peak"]) < 60 for p in picks):
            continue
        start = max(0.0, t - hi * 0.6)  # the setup matters: most of the window is before the peak
        end = min(dur, start + hi)
        if any(not (end <= a or start >= b) for a, b in avoid):
            continue
        picks.append({"start": round(start, 2), "end": round(end, 2), "peak": round(t, 2), "score": round(float(score[i]), 1)})
    return picks

_whisper = None

def transcribe(path, start, end):
    """[{t, end, word}] relative to `start`, or [] if faster-whisper isn't installed."""
    global _whisper
    try:
        from faster_whisper import WhisperModel
        if _whisper is None:
            _whisper = WhisperModel("base.en", device="cpu", compute_type="int8")
    except Exception:  # not installed, or the model couldn't download: clip without captions
        return []
    if not duration(path)[3]:  # silent footage: nothing to transcribe
        return []
    wav = Path(str(path) + f".{int(start)}.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(end - start), "-i", str(path),
                    "-vn", "-ac", "1", "-ar", "16000", str(wav)], check=True)
    try:
        import wave as _wave  # hand whisper raw samples: its own decoder (PyAV) breaks across av versions
        with _wave.open(str(wav)) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        segs, _ = _whisper.transcribe(audio, word_timestamps=True, vad_filter=True)
        return [{"t": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip()}
                for s in segs for w in (s.words or []) if w.word.strip()]
    finally:
        wav.unlink(missing_ok=True)

# ---------------- transcript-first candidates (Atul, 2026-12-09: "Auto Clipper" style) ----------------
# Whole-file transcript -> sentences -> sliding windows of whole sentences -> top windows by talk + hype
# -> Claude scores each for virality (editor.py) -> the cut is snapped to sentence boundaries.

def transcribe_full(path):
    """Word timestamps for the whole file: [{t, end, word}], or [] if faster-whisper isn't available."""
    dur = duration(path)[0]
    return transcribe(path, 0.0, dur)

def sentences(words, gap=1.2):
    """Group words into sentences: break on . ! ? or a pause longer than `gap` seconds."""
    out, buf = [], []
    for i, w in enumerate(words):
        if buf and w["t"] - buf[-1]["end"] > gap:
            out.append(buf); buf = []
        buf.append(w)
        if w["word"].rstrip('"\'').endswith((".", "!", "?")):
            out.append(buf); buf = []
    if buf:
        out.append(buf)
    return [{"start": s[0]["t"], "end": s[-1]["end"], "text": " ".join(x["word"] for x in s), "words": s} for s in out]

def windows(sents, length=(18, 45), stride=10.0):
    """Sliding windows made of whole sentences, lo..hi seconds long (so clips never start or end mid-sentence)."""
    lo, hi = length
    out, t = [], 0.0
    end_all = sents[-1]["end"] if sents else 0
    while t < end_all:
        first = next((i for i, s in enumerate(sents) if s["start"] >= t), None)
        if first is None:
            break
        j = first
        while j + 1 < len(sents) and sents[j + 1]["end"] - sents[first]["start"] <= hi:
            j += 1
        a, b = sents[first]["start"], sents[j]["end"]
        if b - a >= lo:
            out.append({"start": round(max(0.0, a - 0.3), 2), "end": round(b + 0.4, 2),
                        "text": " ".join(s["text"] for s in sents[first:j + 1])})
        t = sents[first]["start"] + stride
    return out

def transcript_candidates(path, words, n=8, length=(18, 45), avoid=()):
    """Top n non-overlapping sentence windows, ranked by loudness spike (hype) plus how much is said."""
    sents = sentences(words)
    wins = [w for w in windows(sents, length) if not any(not (w["end"] <= a or w["start"] >= b) for a, b in avoid)]
    if not wins:
        return [], sents
    rms = loudness(path)
    db = 20 * np.log10(rms + 1) if len(rms) else np.zeros(1)
    med = float(np.median(db))
    for w in wins:
        seg = db[int(w["start"] / HOP): int(w["end"] / HOP) + 1]
        spike = float(np.max(seg) - med) if len(seg) else 0.0
        talk = len(w["text"].split()) / max(1.0, w["end"] - w["start"])  # words per second
        w["score"] = round(spike + 2.0 * min(talk, 3.5), 1)
    picks = []
    for w in sorted(wins, key=lambda w: -w["score"]):
        if len(picks) >= n:
            break
        if any(not (w["end"] <= p["start"] or w["start"] >= p["end"]) for p in picks):
            continue
        picks.append({**w, "peak": (w["start"] + w["end"]) / 2})
    return sorted(picks, key=lambda p: p["start"]), sents

def snap(a, b, sents, lo_bound, hi_bound):
    """Move a cut [a, b] (absolute seconds) out to the nearest sentence start/end inside [lo_bound, hi_bound]."""
    starts = [s["start"] for s in sents if lo_bound <= s["start"] <= a + 0.5]
    ends = [s["end"] for s in sents if b - 0.5 <= s["end"] <= hi_bound]
    a2 = max(starts) - 0.25 if starts else a
    b2 = min(ends) + 0.35 if ends else b
    return round(max(lo_bound, a2), 2), round(min(hi_bound, b2), 2)

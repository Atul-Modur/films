"""Silly background music, generated from scratch (numpy), so nobody else owns it.
A bouncy bass + plucky square-wave lead on a major pentatonic, random tune per video."""
import random, wave
from pathlib import Path
import numpy as np

SR = 44100
PENTA = [0, 2, 4, 7, 9]

def _tone(freq, dur, kind="square", decay=6.0):
    n = int(SR * dur)
    t = np.arange(n) / SR
    if kind == "square":
        w = np.sign(np.sin(2 * np.pi * freq * t)) * 0.5 + 0.5 * np.sin(2 * np.pi * freq * t)
    elif kind == "tri":
        w = 2 * np.abs(2 * ((freq * t) % 1) - 1) - 1
    else:
        w = np.sin(2 * np.pi * freq * t)
    env = np.minimum(1, t / 0.005) * np.exp(-decay * t)
    return w * env

def make(path, seconds, seed=0, bpm=None, mood="silly"):
    if mood == "nostalgic":
        return _nostalgic(path, seconds, seed)
    if mood == "phonk":
        return _phonk(path, seconds, seed)
    if mood == "aesthetic":  # slowed phonk: same kit, half the energy
        return _phonk(path, seconds, seed, bpm=random.Random(seed).choice([96, 100, 104]), clap=False)
    rng = random.Random(seed)
    bpm = bpm or rng.choice([118, 124, 130, 138])
    beat = 60 / bpm
    root = rng.choice([196.0, 220.0, 246.9, 261.6])  # G3..C4
    n = int(SR * (seconds + 1))
    mix = np.zeros(n)
    hz = lambda semis: root * 2 ** (semis / 12)
    # 2-bar riff, repeated with small variations
    riff = [rng.choice(PENTA) + 12 * rng.choice([0, 0, 1]) for _ in range(8)]
    rests = {rng.randrange(8) for _ in range(2)}
    bass = [0, 0, 7, 5] if rng.random() < 0.5 else [0, 4, 7, 4]
    t, k = 0.0, 0
    while t < seconds:
        i = int(t * SR)
        # bass on every beat (oom-pah: low on 1/3, chord-ish on 2/4)
        b = _tone(hz(bass[k % 4] - 12), beat * 0.9, "tri", decay=4)
        mix[i:i + len(b)] += 0.5 * b[: max(0, n - i)]
        # lead on eighths
        for h in range(2):
            j = (2 * k + h) % 8
            if j in rests:
                continue
            note = riff[j] + (12 if (k // 8) % 2 and j == 7 else 0)
            s = _tone(hz(note), beat / 2 * 0.8, "square", decay=9)
            a = i + int(h * beat / 2 * SR)
            mix[a:a + len(s)] += 0.22 * s[: max(0, n - a)]
        # light tick
        click = np.random.default_rng(k).standard_normal(int(SR * 0.02)) * np.exp(-np.arange(int(SR * 0.02)) / 200)
        mix[i:i + len(click)] += 0.05 * click[: max(0, n - i)]
        t += beat
        k += 1
    mix = mix[: int(SR * seconds)]
    fade = int(SR * 0.4)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.7
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return Path(path)


def _nostalgic(path, seconds, seed=0):
    """Slow, soft, bittersweet: sine 'music box' arpeggios over a warm pad (vi-IV-I-V), ~80 bpm."""
    rng = random.Random(seed)
    beat = 60 / rng.choice([74, 78, 82])
    root = rng.choice([220.0, 233.1, 261.6])
    hz = lambda semis: root * 2 ** (semis / 12)
    chords = [[9, 12, 16], [5, 9, 12], [0, 4, 7], [7, 11, 14]]  # vi IV I V
    n = int(SR * (seconds + 2))
    mix = np.zeros(n)
    t, k = 0.0, 0
    while t < seconds + 1:
        ch = chords[(k // 4) % 4]
        i = int(t * SR)
        if k % 4 == 0:  # pad: whole bar, slow attack
            d = beat * 4
            m = int(SR * d)
            tt = np.arange(m) / SR
            env = np.minimum(1, tt / 0.6) * np.minimum(1, (d - tt) / 0.6)
            pad = sum(np.sin(2 * np.pi * hz(x - 12) * tt) for x in ch) / 3 * env
            mix[i:i + m] += 0.35 * pad[: max(0, n - i)]
        for h in range(2):  # music-box arpeggio on eighths
            note = ch[(k * 2 + h) % 3] + 12 * (1 if (k + h) % 3 == 0 else 0)
            s_ = _tone(hz(note), beat * 0.9, "sine", decay=3.5)
            s_ = s_ + 0.3 * _tone(hz(note + 12), beat * 0.9, "sine", decay=5)
            a = i + int(h * beat / 2 * SR)
            mix[a:a + len(s_)] += 0.3 * s_[: max(0, n - a)]
        t += beat
        k += 1
    mix = mix[: int(SR * seconds)]
    fade = int(SR * 0.8)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix[:int(SR * 0.3)] *= np.linspace(0, 1, int(SR * 0.3))
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.6
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return Path(path)


def _cowbell(freq, dur, decay=10.0):
    """808-style cowbell: two detuned squares, bright, quick decay; pitched for the melody."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    w = np.sign(np.sin(2 * np.pi * freq * t)) + np.sign(np.sin(2 * np.pi * freq * 1.48 * t))
    # soften the square edges (one-pole low-pass ~3 kHz) so it rings like a bell instead of buzzing
    k = 1 - np.exp(-2 * np.pi * 3000 / SR)
    y, acc = np.empty_like(w), 0.0
    for i in range(len(w)):
        acc += k * (w[i] - acc); y[i] = acc
    w = y - np.mean(y)
    return w * np.minimum(1, t / 0.002) * np.exp(-decay * t)

def _808(freq, dur):
    """808 bass: sine with a fast pitch drop, long tail, saturated."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = freq * (1 + 2.5 * np.exp(-t * 40))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.tanh(2.2 * np.sin(ph) * np.exp(-t * 1.6)) * np.minimum(1, (dur - t) / 0.02)

def _phonk(path, seconds, seed=0, bpm=None, clap=True):
    """Drift-phonk-style loop made from scratch: cowbell riff in a minor/phrygian key, 808 slides,
    claps on the half-time backbeat, rolling hats. ~140 bpm (felt as 70)."""
    rng = random.Random(seed)
    bpm = bpm or rng.choice([132, 138, 144])
    s16 = 60 / bpm / 4                    # one sixteenth
    root = rng.choice([277.2, 293.7, 311.1, 329.6])   # C#4..E4 cowbell register
    scale = [0, 1, 3, 5, 7, 8, 10]         # phrygian: the dark phonk sound
    hz = lambda semis: root * 2 ** (semis / 12)
    # one-bar cowbell riff on 16ths (16 steps), with rests; repeats with a variation every 4th bar
    steps = [i for i in range(16) if rng.random() < 0.55] or [0, 3, 6, 10]
    riff = {i: rng.choice(scale) + (12 if rng.random() < 0.2 else 0) for i in steps}
    bass = [0, 0, rng.choice([8, 10, 5]), rng.choice([7, 3])]   # 808 root per beat-pair
    n = int(SR * (seconds + 2))
    mix = np.zeros(n)
    rngn = np.random.default_rng(seed)
    noise = lambda d: rngn.standard_normal(int(SR * d))
    bar, t = 0, 0.0
    while t < seconds + 1:
        for i in range(16):
            a = int((t + i * s16) * SR)
            if a >= n:
                break
            def add(x, g):
                mix[a:a + len(x)] += g * x[: max(0, n - a)]
            if i in riff:  # cowbell melody
                note = riff[i] + (2 if bar % 4 == 3 and i > 8 else 0)
                add(_cowbell(hz(note), s16 * 2.5), 0.22)
            if i in (0, 10) or (i == 7 and bar % 2):  # 808 hits (half-time groove)
                add(_808(hz(bass[(bar + i // 8) % 4]) / 8, s16 * 6), 0.55)
            if i == 8 and clap:  # clap on the half-time backbeat
                c = noise(0.18) * np.exp(-np.arange(int(SR * 0.18)) / (SR * 0.035))
                add(c, 0.32)
            if i % 2 == 0 or (bar % 2 and i >= 12):  # hats, with a roll at the end of every other bar
                h = noise(0.03)
                h = np.diff(np.concatenate([[0], h])) * np.exp(-np.arange(len(h)) / (SR * 0.006))
                add(h, 0.05 if i % 4 else 0.08)
        t += 16 * s16
        bar += 1
    mix = mix[: int(SR * seconds)]
    fade = int(SR * 0.5)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix = np.tanh(mix * 1.15)
    mix = np.convolve(mix, np.ones(4) / 4, mode="same")  # take the fizz off the top end
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.75
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return Path(path)


def pick(cfg, kind, rng=random):
    """Which generated track a video gets (clips.yaml music: {meme: {phonk: 0.7, silly: 0.3}, story: phonk})."""
    m = (cfg.get("music") or {}).get(kind, "phonk")
    if isinstance(m, dict):
        return rng.choices(list(m), weights=list(m.values()))[0]
    return m or "phonk"


# ---- real tracks (Atul, 2026-12-09: "I want real phonk") ----
# Licensed tracks live in assets/clips/music/ (decrypted in CI from assets/clips/music.tar.enc, because the
# repo is public and the licences don't allow redistributing the files). tracks.json lists each one:
#   [{"file": "drift-phonk.mp3", "title": "Drift Phonk", "artist": "Sub_Clair", "source": "Pixabay",
#     "page": "https://pixabay.com/music/...", "license": "Pixabay Content License", "moods": ["phonk"]}]
TRACKS = Path(__file__).resolve().parent.parent.parent / "assets" / "clips" / "music"

def fetch_tracks(cfg):
    """Download the tracks listed in clips.yaml music.tracks into TRACKS (once; CI caches the folder)
    and write tracks.json. Failures just mean that track is skipped."""
    import json, re, urllib.request
    from .stock import UA
    TRACKS.mkdir(parents=True, exist_ok=True)
    meta = []
    for t in (cfg.get("music") or {}).get("tracks") or []:
        name = re.sub(r"[^a-z0-9]+", "-", f"{t.get('artist', '')}-{t.get('title', '')}".lower()).strip("-")[:60] + ".mp3"
        dest = TRACKS / name
        if not dest.exists() or dest.stat().st_size < 50_000:
            try:
                req = urllib.request.Request(t["url"], headers={"User-Agent": UA, "Referer": t.get("page") or ""})
                with urllib.request.urlopen(req, timeout=60) as r:
                    dest.write_bytes(r.read())
            except Exception:
                dest.unlink(missing_ok=True)
                continue
        meta.append({"file": name, "title": t.get("title"), "artist": t.get("artist"), "source": "Pixabay",
                     "page": t.get("page"), "license": t.get("license", "Pixabay Content License"),
                     "moods": t.get("moods") or ["phonk"]})
    if meta:
        (TRACKS / "tracks.json").write_text(json.dumps(meta, indent=1))
    return meta

def tracks(mood="phonk"):
    import json
    f = TRACKS / "tracks.json"
    if not f.exists():
        return []
    return [t for t in json.loads(f.read_text()) if mood in (t.get("moods") or ["phonk"]) and (TRACKS / t["file"]).exists()]

def real(path, seconds, seed=0, mood="phonk"):
    """Cut `seconds` of a real licensed track (skipping the intro, fading out). Returns (path, credit) or (None, None)."""
    import subprocess
    from .moments import duration
    pool = tracks(mood)
    if not pool:
        return None, None
    rng = random.Random(seed)
    t = rng.choice(pool)
    src = TRACKS / t["file"]
    d = duration(src)[0]
    start = rng.uniform(min(20.0, d * 0.15), max(min(20.0, d * 0.15), d - seconds - 2)) if d > seconds + 25 else 0.0
    fade = max(0.0, seconds - 0.8)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-stream_loop", "-1", "-i", str(src),
                    "-t", f"{seconds:.2f}", "-af", f"afade=t=in:d=0.3,afade=t=out:st={fade:.2f}:d=0.8",
                    "-ac", "1", "-ar", str(SR), str(path)], check=True)
    credit = {"title": t.get("title"), "artist": t.get("artist"), "source": t.get("source"),
              "page": t.get("page"), "license": t.get("license")}
    return Path(path), credit

def get(cfg, kind, path, seconds, seed=0, rng=random, mood=None):
    """The music for a video: a real licensed track when the pool has one for this mood (music.real_tracks on),
    else our generated one. Returns (path or None, credit or None)."""
    mood = mood or pick(cfg, kind, rng)
    if mood == "none":
        return None, None
    if (cfg.get("music") or {}).get("real_tracks", True):
        if not (TRACKS / "tracks.json").exists():
            fetch_tracks(cfg)
        p, c = real(path, seconds, seed, "phonk" if mood == "aesthetic" else mood)
        if p:
            return p, c
    return make(path, seconds, seed, mood=mood), None

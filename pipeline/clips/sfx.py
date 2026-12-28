"""Sound effects made from scratch (numpy), so there's nothing anyone else owns in the mix.
Licensed effects can be added as WAV/MP3 files in assets/clips/sfx/<name>.<ext> (they override these)."""
import wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
CUSTOM = ROOT / "assets" / "clips" / "sfx"
SR = 44100
NAMES = ["boom", "whoosh", "ding", "pop", "riser", "record_stop", "drum_hit"]

def _env(n, attack=0.005, decay=6.0):
    t = np.arange(n) / SR
    a = np.minimum(1, t / max(attack, 1e-4))
    return a * np.exp(-decay * t)

def _make(name):
    rng = np.random.default_rng(7)
    if name == "boom":      # deep cinematic thud
        n = int(SR * 1.2); t = np.arange(n) / SR
        f = 40 + 90 * np.exp(-t * 9)
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 3.2)
        s += 0.3 * rng.standard_normal(n) * _env(n, 0.001, 40)
        return np.tanh(1.8 * s)
    if name == "whoosh":    # noise swept through a moving low-pass
        n = int(SR * 0.55); t = np.arange(n) / SR
        x = rng.standard_normal(n); y = np.zeros(n); acc = 0.0
        cut = 0.02 + 0.25 * np.sin(np.pi * t / t[-1])
        for i in range(n):
            acc += cut[i] * (x[i] - acc); y[i] = acc
        return 1.6 * y * np.sin(np.pi * t / t[-1]) ** 2
    if name == "ding":
        n = int(SR * 1.0); t = np.arange(n) / SR
        return (0.6 * np.sin(2 * np.pi * 1318 * t) + 0.3 * np.sin(2 * np.pi * 2637 * t)) * _env(n, 0.002, 4.5)
    if name == "pop":
        n = int(SR * 0.12); t = np.arange(n) / SR
        f = 900 * np.exp(-t * 30) + 180
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.001, 30)
    if name == "riser":     # tension build
        n = int(SR * 1.5); t = np.arange(n) / SR
        f = 200 + 900 * (t / t[-1]) ** 2
        s = 0.4 * np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) + 0.3 * rng.standard_normal(n) * (t / t[-1])
        return s * (t / t[-1]) ** 1.5 * 0.7
    if name == "record_stop":  # pitch dives to nothing
        n = int(SR * 0.7); t = np.arange(n) / SR
        f = 420 * (1 - t / t[-1]) ** 2 + 20
        return 0.7 * np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * (1 - t / t[-1]) * 0.6
    if name == "drum_hit":
        n = int(SR * 0.4); t = np.arange(n) / SR
        f = 60 + 120 * np.exp(-t * 25)
        return np.tanh(2 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.001, 9)
                       + 0.4 * rng.standard_normal(n) * _env(n, 0.001, 60))
    raise KeyError(name)

# Meme sounds from Pixabay (Pixabay Content License, free for monetized videos), fetched once into CUSTOM.
# Atul (2026-12-09): "trending audios or ones that are funny".
MEME = {
    "vine_boom": "https://cdn.pixabay.com/download/audio/2025/08/29/audio_437b300d21.mp3",
    "bruh": "https://cdn.pixabay.com/download/audio/2022/03/10/audio_b36f2b4f3d.mp3",
    "sad_trombone": "https://cdn.pixabay.com/download/audio/2021/08/04/audio_c003cb2711.mp3",
    "airhorn": "https://cdn.pixabay.com/download/audio/2022/03/10/audio_5cb595572d.mp3",
    "boing": "https://cdn.pixabay.com/download/audio/2023/02/23/audio_be301496db.mp3",
    "laugh_track": "https://cdn.pixabay.com/download/audio/2025/06/04/audio_ca6c7dfd22.mp3",
    "crickets": "https://cdn.pixabay.com/download/audio/2025/08/26/audio_b91b1cb269.mp3",
    "dun_dun": "https://cdn.pixabay.com/download/audio/2025/09/12/audio_d054dac5dd.mp3",
    "wow": "https://cdn.pixabay.com/download/audio/2025/10/21/audio_dfe3997459.mp3",
    "sigma": "https://cdn.pixabay.com/download/audio/2024/01/08/audio_7406705e09.mp3",
    "fart": "https://cdn.pixabay.com/download/audio/2022/03/15/audio_7aaa62b0a4.mp3",
    "damage": "https://cdn.pixabay.com/download/audio/2025/10/24/audio_b864cc9e3b.mp3",
}
ALL = NAMES + list(MEME)

def _fetch_meme(name):
    import urllib.request
    from .stock import UA
    CUSTOM.mkdir(parents=True, exist_ok=True)
    dest = CUSTOM / f"{name}.mp3"
    try:
        req = urllib.request.Request(MEME[name], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            dest.write_bytes(r.read())
        return dest if dest.stat().st_size > 1000 else None
    except Exception:
        dest.unlink(missing_ok=True)
        return None

def path(name, workdir):
    """A WAV/MP3 for this effect: the custom one if present, a Pixabay meme sound, else a generated one."""
    for ext in (".wav", ".mp3"):
        p = CUSTOM / f"{name}{ext}"
        if p.exists():
            return p
    if name in MEME:
        p = _fetch_meme(name)
        if p:
            return p
        name = {"vine_boom": "boom", "airhorn": "riser", "boing": "pop", "wow": "ding", "damage": "boom",
                "sad_trombone": "record_stop", "dun_dun": "drum_hit"}.get(name, "pop")
    p = Path(workdir) / f"sfx_{name}.wav"
    if not p.exists():
        s = _make(name)
        s = s / (np.max(np.abs(s)) + 1e-9) * 0.8
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((s * 32767).astype(np.int16).tobytes())
    return p

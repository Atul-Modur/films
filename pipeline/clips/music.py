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

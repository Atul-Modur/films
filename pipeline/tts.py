"""Free, local voiceover. Kokoro (open-source, runs on CPU) is the default; Windows'
built-in voice via pyttsx3 is the fallback. Model files download once into models/."""
import urllib.request, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = ["kokoro-v1.0.int8.onnx", "voices-v1.0.bin"]
_kokoro = None

def _ensure_models():
    MODELS.mkdir(exist_ok=True)
    for f in FILES:
        p = MODELS / f
        if not p.exists():
            urllib.request.urlretrieve(BASE + f, p)
    return [str(MODELS / f) for f in FILES]

def _write_wav(path, samples, sr):
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())

# How each tone tag from the writer drives Chatterbox: (exaggeration, cfg_weight, kokoro speed factor).
# Higher exaggeration = more emotional; lower cfg_weight = slower, more deliberate delivery.
TONES = {
    "curious":   (0.55, 0.5, 1.0),
    "excited":   (0.85, 0.35, 1.08),
    "dramatic":  (0.9, 0.3, 0.95),
    "calm":      (0.35, 0.55, 0.95),
    "playful":   (0.7, 0.4, 1.05),
    "matter-of-fact": (0.45, 0.5, 1.0),
}
_cb = None

def _chatterbox(text, path, v, tone):
    global _cb
    import torch, torchaudio as ta
    from chatterbox.tts import ChatterboxTTS
    if _cb is None:
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _cb = ChatterboxTTS.from_pretrained(device=dev)
    ex, cw, _ = TONES.get(tone or "", TONES["curious"])
    ex = ex * v.get("emotion", 1.0)
    kw = {"exaggeration": min(1.5, ex), "cfg_weight": cw}
    if v.get("reference_wav"):  # optional: a voice sample YOU own the rights to
        kw["audio_prompt_path"] = str(ROOT / v["reference_wav"])
    wav = _cb.generate(text, **kw)
    ta.save(str(path), wav, _cb.sr, encoding="PCM_S", bits_per_sample=16)  # 16-bit: concat() uses the wave module
    return wav.shape[-1] / _cb.sr

def for_item(cfg, item_id):
    """voice.rotate: videos take turns through the listed voices (one voice per whole video)."""
    rot = (cfg.get("voice") or {}).get("rotate")
    if not rot:
        return cfg
    v = {**cfg["voice"], **rot[int(item_id) % len(rot)]}
    return {**cfg, "voice": v}

def synth(text, path, cfg, tone=None):
    """Writes a WAV to path, returns duration in seconds. `tone` is the writer's tag for this line."""
    v = cfg.get("voice", {})
    if v.get("engine") == "chatterbox":
        try:
            return _chatterbox(text, path, v, tone)
        except Exception:
            if not v.get("fallback_kokoro", True):
                raise
    if v.get("engine", "kokoro") in ("kokoro", "chatterbox"):
        try:
            global _kokoro
            if _kokoro is None:
                from kokoro_onnx import Kokoro
                _kokoro = Kokoro(*_ensure_models())
            speed = v.get("speed", 1.1) * TONES.get(tone or "", (0, 0, 1.0))[2]
            s, sr = _kokoro.create(text, voice=v.get("voice", "am_michael"), speed=speed)
            _write_wav(path, s, sr)
            return len(s) / sr
        except Exception:
            if not v.get("fallback_windows_voice", True):
                raise
    import pyttsx3
    eng = pyttsx3.init()
    eng.setProperty("rate", 185)
    eng.save_to_file(text, str(path)); eng.runAndWait()
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()

def concat(wavs, out_path, gap_s=0.15):
    """Join scene WAVs with a short gap. Returns list of (start_s, dur_s) per scene."""
    chunks, spans, t, sr = [], [], 0.0, None
    for p in wavs:
        with wave.open(str(p)) as w:
            sr = sr or w.getframerate()
            a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            if w.getframerate() != sr:  # different engines: crude resample
                a = np.interp(np.linspace(0, len(a), int(len(a) * sr / w.getframerate())), np.arange(len(a)), a).astype(np.int16)
        d = len(a) / sr
        spans.append((t, d + gap_s))
        chunks += [a, np.zeros(int(gap_s * sr), dtype=np.int16)]
        t += d + gap_s
    with wave.open(str(out_path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(np.concatenate(chunks).tobytes())
    return spans

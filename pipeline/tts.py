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
_cb_mtl = None

# Languages the localizer can dub into. Both engines were checked (2026-12-07): Chatterbox Multilingual
# 0.1.7 supports all of these with voice cloning; Kokoro v1.0 (fallback) speaks them via espeak.
# lang -> (Kokoro lang code, Kokoro male voice, Kokoro female voice)
KOKORO_LANG = {
    "en": ("en-us", "am_michael", "af_heart"),
    "es": ("es", "em_alex", "ef_dora"),
    "pt": ("pt-br", "pm_alex", "pf_dora"),
    "hi": ("hi", "hm_omega", "hf_alpha"),
    "fr": ("fr-fr", "ff_siwis", "ff_siwis"),   # Kokoro has only a female French voice
    "it": ("it", "im_nicola", "if_sara"),
}
CHATTERBOX_LANG = {"pt": "pt", "es": "es", "hi": "hi", "fr": "fr", "it": "it", "de": "de", "ja": "ja"}

def _chatterbox(text, path, v, tone, lang=None):
    global _cb, _cb_mtl
    import torch, torchaudio as ta
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ex, cw, _ = TONES.get(tone or "", TONES["curious"])
    ex = ex * v.get("emotion", 1.0)
    kw = {"exaggeration": min(1.5, ex), "cfg_weight": cw}
    if v.get("reference_wav"):  # optional: a voice sample YOU own the rights to
        kw["audio_prompt_path"] = str(ROOT / v["reference_wav"])
    if lang and lang != "en":
        # Chatterbox Multilingual (23 languages) keeps the same cloned narrator in another language.
        # The narrator clips are English, so cfg_weight 0 stops the English accent carrying over.
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        if _cb_mtl is None:
            _cb_mtl = ChatterboxMultilingualTTS.from_pretrained(device=dev)
        model = _cb_mtl
        kw["cfg_weight"] = 0.0
        wav = model.generate(text, language_id=CHATTERBOX_LANG.get(lang, lang), **kw)
    else:
        from chatterbox.tts import ChatterboxTTS
        if _cb is None:
            _cb = ChatterboxTTS.from_pretrained(device=dev)
        model = _cb
        wav = model.generate(text, **kw)
    ta.save(str(path), wav, model.sr, encoding="PCM_S", bits_per_sample=16)  # 16-bit: concat() uses the wave module
    return wav.shape[-1] / model.sr

def for_item(cfg, item_id):
    """voice.rotate: videos take turns through the listed voices (one voice per whole video)."""
    rot = (cfg.get("voice") or {}).get("rotate")
    if not rot:
        return cfg
    v = {**cfg["voice"], **rot[int(item_id) % len(rot)]}
    return {**cfg, "voice": v}

def synth(text, path, cfg, tone=None, lang=None):
    """Writes a WAV to path, returns duration in seconds. `tone` is the writer's tag for this line.
    `lang` (e.g. "es") dubs in another language: same cloned narrator via Chatterbox Multilingual,
    else the Kokoro voice of the same gender for that language."""
    v = cfg.get("voice", {})
    lang = None if lang in (None, "", "en") else lang
    if v.get("engine") == "chatterbox":
        try:
            return _chatterbox(text, path, v, tone, lang)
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
            voice, kl = v.get("voice", "am_michael"), "en-us"
            if lang:
                kl, male, female = KOKORO_LANG[lang]
                voice = female if voice[1:2] == "f" else male
                speed = min(speed, 1.05)  # espeak-based languages sound rushed at English speed
            s, sr = _kokoro.create(text, voice=voice, speed=speed, lang=kl)
            _write_wav(path, s, sr)
            return len(s) / sr
        except Exception:
            if lang or not v.get("fallback_windows_voice", True):
                raise
    import pyttsx3
    eng = pyttsx3.init()
    eng.setProperty("rate", 185)
    eng.save_to_file(text, str(path)); eng.runAndWait()
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()

def synth_checked(text, path, cfg, tone=None, lang=None, tries=3):
    """synth() plus a listen-free sanity check, because Claude can't hear the voice: the cloned voice sometimes
    cuts a line short or runs on and repeats. A line must land between 80 and 340 words a minute and must not
    clip; otherwise it is generated again (the voice model is random, so a retake usually fixes it).
    Returns (seconds, words per minute, retakes)."""
    words = max(1, len(text.split()))
    best = None
    for k in range(tries):
        d = synth(text, path, cfg, tone=tone, lang=lang)
        wpm = words / max(d, 0.01) * 60
        clip = _clipped(path)
        ok = 80 <= wpm <= 340 and clip < 0.002
        if ok:
            return d, wpm, k
        best = (d, wpm, k)
    return best

def _clipped(path):
    with wave.open(str(path)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return float(np.mean(np.abs(a.astype(np.int32)) >= 32700)) if len(a) else 1.0

def _safe_level(a):
    """Level the voice track WITHOUT distortion: only scale (never stretch time or pitch), peak at most -1 dBFS,
    and boost a quiet track by at most 2x."""
    peak = float(np.max(np.abs(a.astype(np.int32)))) if len(a) else 0
    if peak <= 0:
        return a
    target = 0.89 * 32767
    gain = min(target / peak, 2.0)
    if 0.97 < gain < 1.03:
        return a
    return np.clip(np.round(a.astype(np.float64) * gain), -32767, 32767).astype(np.int16)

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
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(_safe_level(np.concatenate(chunks)).tobytes())
    return spans

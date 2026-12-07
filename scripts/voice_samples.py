"""Makes short voice samples to compare. Run from the Films folder:
    .venv\\Scripts\\python scripts\\voice_samples.py
Chatterbox needs:  .venv\\Scripts\\pip install chatterbox-tts   (first run downloads ~3 GB)
For an NVIDIA GPU, install CUDA torch first:  .venv\\Scripts\\pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124
Samples are written to samples/voices/."""
import sys, copy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import config, tts

LINES = [
    ("Your toilet knows exactly when to stop filling. And it has no electronics at all.", "curious"),
    ("Press the handle, and a chain lifts a rubber door called the flapper.", "calm"),
    ("And that's the trick: a float, rising just high enough to shut its own water off!", "excited"),
]
# Reference clips are Atul's own narrator voices (he confirmed rights to use them).
STYLES = {
    "D_will_clone": {"engine": "chatterbox", "emotion": 1.0, "reference_wav": "samples/voice_refs/will_ref.mp3"},
    "E_jessa_clone": {"engine": "chatterbox", "emotion": 1.0, "reference_wav": "samples/voice_refs/jessa_ref.mp3"},
    "A_chatterbox_default": {"engine": "chatterbox", "emotion": 1.0},
}
if len(sys.argv) > 1:  # e.g. voice_samples.py D_will_clone
    STYLES = {k: v for k, v in STYLES.items() if k in sys.argv[1:]}
out = Path(__file__).resolve().parent.parent / "samples" / "voices"
out.mkdir(parents=True, exist_ok=True)
cfg = config.load()
for name, v in STYLES.items():
    c = copy.deepcopy(cfg); c["voice"] = {**cfg.get("voice", {}), **v, "fallback_kokoro": False}
    parts = []
    for i, (text, tone) in enumerate(LINES):
        p = out / f"{name}_{i}.wav"
        tts.synth(text, p, c, tone=tone)
        parts.append(p)
    tts.concat(parts, out / f"{name}.wav", gap_s=0.35)
    for p in parts:
        p.unlink()
    print("wrote", out / f"{name}.wav")

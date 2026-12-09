"""Payoff-first edit (from the clipping guide Atul shared, 2026-12-09):

    [TEASER 2-3 s of the payoff] -> [WHITE FLASH + WHOOSH] -> [SETUP ... PAYOFF] -> [FREEZE on the payoff]
    -> [REACTION + PUNCHLINE] -> hard cut (loops back into the teaser)

`payoff_first` cuts that from one source file in a single ffmpeg pass and returns the new file plus a
function mapping "seconds from the cut start" to "seconds in the edited video", so zooms, pop-ups,
sounds and caption words planned on the plain cut still land on the right frames."""
import subprocess
from pathlib import Path
from .moments import duration

FPS = 30
FLASH = 0.12

def payoff_first(src, out, start, end, payoff, teaser=2.4, freeze=0.6):
    """start/end/payoff are absolute seconds in `src`. Returns (path, total_seconds, remap, info)."""
    _, vw, vh, has_a = duration(src)
    vw, vh = vw or 1080, vh or 1920
    payoff = min(max(payoff, start + 1.5), end - 0.4)
    t0 = max(start, payoff - teaser * 0.6)         # teaser: a little before the payoff, through it
    t1 = min(end, t0 + teaser)
    teaser = t1 - t0
    # seek the input first: trim filters decode from 0, which on a 3-hour stream takes an hour per clip
    base = max(0.0, min(start, t0) - 1.0)
    span = max(end, t1) - base + 0.5
    start, end, payoff, t0, t1 = (x - base for x in (start, end, payoff, t0, t1))
    norm = f"fps={FPS},scale={vw}:{vh},setsar=1,format=yuv420p"
    fc = [f"[0:v]trim={t0:.3f}:{t1:.3f},setpts=PTS-STARTPTS,{norm}[tv]",
          f"color=white:s={vw}x{vh}:r={FPS}:d={FLASH},{norm}[fv]",
          f"[0:v]trim={start:.3f}:{payoff:.3f},setpts=PTS-STARTPTS,{norm},"
          f"tpad=stop_mode=clone:stop_duration={freeze:.2f}[b1v]",
          f"[0:v]trim={payoff:.3f}:{end:.3f},setpts=PTS-STARTPTS,{norm}[b2v]"]
    if has_a:
        af = "aresample=44100,aformat=channel_layouts=stereo"
        fc += [f"[0:a]atrim={t0:.3f}:{t1:.3f},asetpts=PTS-STARTPTS,{af}[ta]",
               f"anullsrc=r=44100:cl=stereo,atrim=0:{FLASH}[fa]",
               f"[0:a]atrim={start:.3f}:{payoff:.3f},asetpts=PTS-STARTPTS,{af},apad=pad_dur={freeze:.2f}[b1a]",
               f"[0:a]atrim={payoff:.3f}:{end:.3f},asetpts=PTS-STARTPTS,{af}[b2a]",
               "[tv][ta][fv][fa][b1v][b1a][b2v][b2a]concat=n=4:v=1:a=1[v][a]"]
        maps = ["-map", "[v]", "-map", "[a]"]
    else:
        fc += ["[tv][fv][b1v][b2v]concat=n=4:v=1:a=0[v]"]
        maps = ["-map", "[v]"]
    out = Path(out)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{base:.3f}", "-t", f"{span:.3f}", "-i", str(src), "-filter_complex", ";".join(fc), *maps,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "192k", str(out)],
                   check=True)
    lead = teaser + FLASH
    p_rel = payoff - start

    def remap(t):
        """seconds from the cut start -> seconds in the edited video"""
        return lead + (t if t < p_rel else t + freeze)

    total = lead + (end - start) + freeze
    return out, total, remap, {"teaser": round(teaser, 2), "flash_at": round(teaser, 2),
                                "payoff_at": round(remap(p_rel), 2), "freeze": freeze}

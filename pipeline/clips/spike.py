"""Spike: Lag Spike Lore's own reactor character (Atul picked the CRT-monitor bot, 2026-12-09).

A small CRT robot with a pixel face, a heartbeat antenna and a 999ms ping badge. On a clip it pops in
from the bottom-right corner 1-3 times, right after a moment a viewer would react to, says one line
(Kokoro, pitched up slightly and crunched so it sounds like a robot) with a speech bubble, mouth
flapping while it talks, then slides out. The clip's own audio ducks under the line."""
import random, subprocess, wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

LIME = (182, 255, 59); RED = (255, 61, 61); INK = (17, 17, 19); SCREEN = (10, 14, 10)
BODY = (38, 40, 46); BODY2 = (28, 30, 35); WHITE = (245, 245, 245)
FACES = {
    "neutral": [(3, 3), (4, 3), (3, 4), (4, 4), (11, 3), (12, 3), (11, 4), (12, 4)] + [(x, 8) for x in range(6, 10)],
    "shocked": [(3, 2), (4, 2), (3, 3), (4, 3), (3, 4), (4, 4), (11, 2), (12, 2), (11, 3), (12, 3), (11, 4), (12, 4)]
               + [(7, 7), (8, 7), (6, 8), (9, 8), (6, 9), (9, 9), (7, 10), (8, 10)],
    "laughing": [(2, 4), (3, 3), (4, 3), (5, 4), (10, 4), (11, 3), (12, 3), (13, 4)] + [(x, 7) for x in range(5, 11)]
                + [(5, 8), (10, 8), (6, 9), (7, 9), (8, 9), (9, 9)],
    "deadpan": [(x, 4) for x in (2, 3, 4, 5, 10, 11, 12, 13)] + [(x, 8) for x in range(6, 10)],
    "dead": [(2, 2), (4, 4), (3, 3), (4, 2), (2, 4), (11, 2), (13, 4), (12, 3), (13, 2), (11, 4)]
            + [(x, 8) for x in range(5, 11)] + [(6, 9), (8, 9), (10, 9)],
}
EYES_ONLY = {k: [c for c in v if c[1] <= 5] for k, v in FACES.items()}
TALK_MOUTH = [(x, 7) for x in range(6, 10)] + [(5, 8), (10, 8), (5, 9), (10, 9)] + [(x, 10) for x in range(6, 10)]
VOICE = {"engine": "kokoro", "voice": "am_fenrir", "speed": 1.1, "fallback_windows_voice": False}


def _font(size):
    for f in ("/usr/share/fonts/opentype/inter/Inter-Black.otf", "/usr/share/fonts/truetype/inter/Inter-Black.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def draw(face="neutral", size=420, talking=False, ping="999ms"):
    """Spike as an RGBA image. talking=True draws an open mouth (alternate with the closed face)."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 640
    R = lambda b, **k: d.rounded_rectangle([v * s for v in b], **k)
    d.line([(320 * s, 150 * s), (320 * s, 70 * s)], fill=BODY, width=max(2, int(12 * s)))
    d.line([(250 * s, 70 * s), (300 * s, 70 * s), (312 * s, 40 * s), (326 * s, 110 * s), (338 * s, 70 * s), (390 * s, 70 * s)],
           fill=LIME, width=max(2, int(9 * s)), joint="curve")
    R([200, 500, 440, 640], radius=int(26 * s), fill=BODY2)
    R([150, 515, 205, 610], radius=int(20 * s), fill=BODY2)
    R([435, 515, 490, 610], radius=int(20 * s), fill=BODY2)
    R([90, 140, 550, 500], radius=int(46 * s), fill=BODY)
    R([125, 175, 515, 440], radius=int(28 * s), fill=SCREEN)
    for y in range(180, 440, 10):
        d.line([(130 * s, y * s), (510 * s, y * s)], fill=(16, 22, 16), width=max(1, int(2 * s)))
    P = int(24 * s); ox = int((320 - 8 * 24) * s) + int(6 * s); oy = int(196 * s)
    cells = (EYES_ONLY.get(face, EYES_ONLY["neutral"]) + TALK_MOUTH) if talking else FACES.get(face, FACES["neutral"])
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    for x, y in cells:
        gd.rectangle([ox + x * P, oy + y * P, ox + x * P + P - 2, oy + y * P + P - 2], fill=LIME + (255,))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(max(1, 10 * s))))
    for x, y in cells:
        d.rectangle([ox + x * P, oy + y * P, ox + x * P + P - 2, oy + y * P + P - 2], fill=LIME)
    R([400, 455, 560, 520], radius=int(32 * s), fill=RED)
    d.text((480 * s, 487 * s), "LOST" if face == "dead" else ping, fill=WHITE, font=_font(int(38 * s)), anchor="mm")
    d.ellipse([140 * s, 455 * s, 160 * s, 475 * s], fill=LIME)
    return im


def bubble(text, width=600):
    """White speech bubble with the tail on the right (Spike sits to its right)."""
    f = _font(50)
    words, lines, cur = str(text).upper().split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if f.getlength(t) > width - 80 and cur:
            lines.append(cur); cur = w
        else:
            cur = t
    lines.append(cur)
    lines = lines[:3]
    h = 60 * len(lines) + 70
    im = Image.new("RGBA", (width + 60, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, width, h], radius=40, fill=WHITE)
    d.polygon([(width - 50, h - 70), (width + 55, h - 25), (width - 40, h - 10)], fill=WHITE)
    for i, ln in enumerate(lines):
        d.text((width / 2, 35 + 30 + i * 60), ln, fill=INK, font=_font(50), anchor="mm")
    return im


def _voice(text, out):
    from .. import tts
    raw = Path(out).with_suffix(".raw.wav")
    tts.synth(text, raw, {"voice": VOICE})
    with wave.open(str(raw)) as w:
        sr = w.getframerate()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af",
                    f"asetrate={sr}*1.06,aresample=44100,acrusher=bits=10:mix=0.25,highpass=f=120,loudnorm=I=-15",
                    "-ar", "44100", "-ac", "2", str(out)], check=True)
    raw.unlink(missing_ok=True)
    with wave.open(str(out)) as w:
        return w.getnframes() / w.getframerate()


def overlay(video, out, reactions, work, W=1080, H=1920):
    """Burn Spike's reactions into a finished video. reactions = [{t, face, line}] (seconds in the video)."""
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                               capture_output=True, text=True).stdout.strip() or 0)
    reacts = []
    for r in sorted(reactions or [], key=lambda r: float(r.get("t", 0)))[:3]:
        t, line = float(r.get("t", 0)), str(r.get("line") or "").strip()
        if not line or not 0.3 <= t < dur - 1.0 or (reacts and t < reacts[-1]["end"] + 0.4):
            continue
        i = len(reacts)
        wav = work / f"spike{i}.wav"
        d = _voice(line, wav)
        face = r.get("face") if r.get("face") in FACES else "deadpan"
        draw(face, 420).save(work / f"spike{i}_c.png")
        draw(face, 420, talking=True).save(work / f"spike{i}_o.png")
        bubble(line).save(work / f"spike{i}_b.png")
        reacts.append({"t": t, "speak": t + 0.25, "d": d, "end": min(dur - 0.05, t + 0.25 + d + 0.5), "wav": wav, "i": i})
    if not reacts:
        return None
    inputs, fc, cur, n = ["-i", str(video)], [], "0:v", 1
    for r in reacts:
        i, t0, t1, s0, s1 = r["i"], r["t"], r["end"], r["speak"], r["speak"] + r["d"]
        x, y_rest = W - 440, H - 640
        # slide up from below in 0.2 s, slide back down at the end
        y = f"'if(lt(t,{t0 + 0.2:.2f}),{H}-({H}-{y_rest})*(t-{t0:.2f})/0.2,if(gt(t,{t1 - 0.2:.2f}),{y_rest}+({H}-{y_rest})*(t-{t1 - 0.2:.2f})/0.2,{y_rest}))'"
        talk = f"between(t,{s0:.2f},{s1:.2f})*lt(mod(t,0.24),0.12)"
        inputs += ["-i", str(work / f"spike{i}_c.png"), "-i", str(work / f"spike{i}_o.png"), "-i", str(work / f"spike{i}_b.png")]
        fc.append(f"[{cur}][{n}:v]overlay=x={x}:y={y}:enable='between(t,{t0:.2f},{t1:.2f})*not({talk})'[s{i}a]")
        fc.append(f"[s{i}a][{n + 1}:v]overlay=x={x}:y={y}:enable='{talk}'[s{i}b]")
        fc.append(f"[s{i}b][{n + 2}:v]overlay=x={x - 640}:y={y_rest + 20}:enable='between(t,{s0:.2f},{t1 - 0.15:.2f})'[s{i}]")
        cur, n = f"s{i}", n + 3
    vol = "+".join(f"between(t,{r['speak']:.2f},{r['speak'] + r['d']:.2f})" for r in reacts)
    fc.append(f"[0:a]volume='if({vol},0.35,1)':eval=frame[base]")
    mix = ["[base]"]
    for r in reacts:
        inputs += ["-i", str(r["wav"])]
        fc.append(f"[{n}:a]adelay={int(r['speak'] * 1000)}:all=1,volume=1.1[v{r['i']}]")
        mix.append(f"[v{r['i']}]")
        n += 1
    fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[aout]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc),
                    "-map", f"[{cur}]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-t", f"{dur:.2f}", str(out)], check=True)
    for r in reacts:
        r["wav"].unlink(missing_ok=True)
    return out

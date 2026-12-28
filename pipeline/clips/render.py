"""Builds the finished 1080x1920 Short with ffmpeg: framing, punch-in zooms, emoji/meme pop-ups, captions
(libass), sound effects and narration. No Remotion or browser needed, so a clip renders in a few minutes."""
import random, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from . import sfx
from .moments import duration

ROOT = Path(__file__).resolve().parent.parent.parent
FONTS = ROOT / "render" / "public" / "fonts"
CAPTION_FONT = FONTS / "Inter-Black.otf"
EMOJI_FONTS = ["/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", "C:/Windows/Fonts/seguiemj.ttf"]
W, H, FPS = 1080, 1920, 30

# ---------- captions (ASS) ----------

def _ass_time(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

def _esc(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")

def chunks(words, max_words=3, gap=0.35):
    """Group [{t,end,word}] into 1-3 word caption pops."""
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["t"] - cur[-1]["end"] > gap or cur[-1]["word"][-1:] in ".?!,"):
            out.append(cur); cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return [{"t": c[0]["t"], "end": c[-1]["end"], "text": join_words(x["word"] for x in c)} for c in out]

def join_words(ws):
    """Whisper splits "$10,000" into "$10" ",000" and "y'all" into "y" "'all": glue those back together."""
    out = ""
    for w in ws:
        if out and not (w[:1] in ",.!?%'’:;" or out.endswith(("$", "#", "@"))):
            out += " "
        out += w
    return out

def write_ass(path, caps, hook=None, label=None, credit=None, total=60.0, emphasis=(), cap_y=1180, top_text=None,
              top_style="Top"):
    """caps = [{t,end,text}]. hook = top text for the first seconds. label = small corner tag (e.g. 'fictional story')."""
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Black,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,9,4,5,60,60,0,1
Style: Hook,Inter Black,78,&H0045C8FF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,8,3,8,70,70,190,1
Style: Small,Inter Black,34,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,4,0,7,40,40,60,1
Style: Top,Inter Black,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,8,60,60,110,1
Style: TopW,Inter Black,62,&H00000000,&H00000000,&H00FFFFFF,&H00FFFFFF,0,0,0,0,100,100,0,0,3,22,0,2,90,90,1530,1
Style: Mid,Inter Black,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,1,0,1,0,4,5,120,120,0,1
Style: Credit,Inter Black,38,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,4,0,2,40,40,150,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    emph = {e.lower().strip(".,!?") for e in emphasis}
    for i, c in enumerate(caps):
        end = caps[i + 1]["t"] if i + 1 < len(caps) and caps[i + 1]["t"] - c["end"] < 0.6 else c["end"] + 0.25
        words = []
        for w in c["text"].split():
            hot = w.lower().strip(".,!?\"'") in emph
            words.append(("{\\c&H0045C8FF&}" if hot else "") + _esc(w.upper()) + ("{\\c&H00FFFFFF&}" if hot else ""))
        pop = "{\\pos(%d,%d)\\fscx72\\fscy72\\t(0,90,\\fscx108\\fscy108)\\t(90,150,\\fscx100\\fscy100)}" % (W // 2, cap_y)
        ev.append(f"Dialogue: 1,{_ass_time(c['t'])},{_ass_time(end)},Cap,,0,0,0,,{pop}{' '.join(words)}")
    if top_text:  # meme caption bar (\N = line break). A list [{t, text}] changes the caption over time.
        steps = top_text if isinstance(top_text, list) else [{"t": 0, "text": top_text}]
        steps = sorted([x for x in steps if x.get("text")], key=lambda x: float(x.get("t", 0)))
        for k, x in enumerate(steps):
            t0 = 0.0 if k == 0 else float(x["t"])
            t1 = float(steps[k + 1]["t"]) if k + 1 < len(steps) else total
            ev.append(f"Dialogue: 2,{_ass_time(t0)},{_ass_time(t1)},{top_style},,0,0,0,,"
                      + ("" if k == 0 else "{\\fscx85\\fscy85\\t(0,100,\\fscx100\\fscy100)}")
                      + "\\N".join(_esc(y) for y in str(x["text"]).split("\n")))
    if hook and not top_text:
        ev.append(f"Dialogue: 2,{_ass_time(0)},{_ass_time(min(3.2, total))},Hook,,0,0,0,,"
                  "{\\fscx80\\fscy80\\t(0,120,\\fscx100\\fscy100)}" + _esc(hook.upper()))
    if label:
        ev.append(f"Dialogue: 2,{_ass_time(0)},{_ass_time(total)},Small,,0,0,0,,{_esc(label)}")
    if credit:
        ev.append(f"Dialogue: 2,{_ass_time(0)},{_ass_time(total)},Credit,,0,0,0,,{_esc(credit)}")
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")

# ---------- meme pop-ups ----------

def _emoji_font(size=109):
    for f in EMOJI_FONTS:
        if Path(f).exists():
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                continue
    return None

def popup_png(path, emoji="", text="", picture=None):
    """A reaction sticker: a silly picture (white sticker border, slight tilt) or a big emoji, with optional
    bold meme text under it."""
    img = Image.new("RGBA", (620, 620), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ef = _emoji_font()
    y = 10
    if picture:
        try:
            pic = Image.open(picture).convert("RGBA")
            pic.thumbnail((380, 380))
            card = Image.new("RGBA", (pic.width + 24, pic.height + 24), (255, 255, 255, 255))
            card.alpha_composite(pic, (12, 12))
            card = card.rotate(random.choice([-6, -4, 4, 6]), expand=True, resample=Image.BICUBIC)
            card.thumbnail((440, 440))
            img.alpha_composite(card, ((620 - card.width) // 2, y))
            y += card.height + 6
            emoji = ""
        except Exception:
            pass
    if emoji and ef:
        e = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(e).text((10, 10), emoji, font=ef, embedded_color=True)
        e = e.crop(e.getbbox() or (0, 0, 160, 160)).resize((300, 300), Image.LANCZOS)
        img.alpha_composite(e, ((620 - 300) // 2, y))
        y += 310
    if text:
        f = ImageFont.truetype(str(CAPTION_FONT), 72)
        t = text.upper()[:22]
        while d.textlength(t, font=f) > 600 and f.size > 40:
            f = ImageFont.truetype(str(CAPTION_FONT), f.size - 4)
        tw = d.textlength(t, font=f)
        d.text(((620 - tw) / 2, y), t, font=f, fill=(255, 255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0, 255))
    img = img.crop(img.getbbox() or (0, 0, 620, 620))
    img.save(path)
    return img.size

POS = {"top": (0.5, 0.31), "center": (0.5, 0.42), "left": (0.27, 0.33), "right": (0.73, 0.33), "bottom": (0.5, 0.75)}
MEME_TOP, MEME_H = 470, 1210   # meme layout: caption bar above, the clip in a 1080x1210 window, black below

# ---------- the render ----------

def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])

def render(out, work, *, video=None, start=0.0, length, framing="fit", audio=None, keep_source_audio=True,
           zooms=(), popups=(), sounds=(), caps=(), hook=None, label=None, credit=None, emphasis=(),
           generated_bg=False, seed=0, layout="full", top_text=None, music=None, music_vol=0.35,
           look=None, top_style="Top", trim_bottom=0.0):
    """One ffmpeg pass. video = source file (None + generated_bg = generated background).
    audio = narration WAV (stories). zooms = [{t,dur,scale}]; popups = [{t,dur,emoji,text,pos}];
    sounds = [{t,name,vol}]; caps = [{t,end,text}]."""
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    inputs, fc = [], []
    meme = layout == "meme"
    BH = MEME_H if meme else H
    if video:
        _, vw, vh, has_a = duration(video)
        inputs += ["-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", str(video)]
        pre = f"crop=iw:trunc(ih*{1 - trim_bottom:.3f}/2)*2:0:0," if trim_bottom > 0 else ""  # cut a stream overlay off the bottom
        if framing == "fill" or vh >= vw:  # already vertical, or crop the centre to fill the frame
            fc.append(f"[0:v]{pre}scale={W}:{BH}:force_original_aspect_ratio=increase,crop={W}:{BH},setsar=1,fps={FPS}[base]")
        else:  # landscape on a blurred copy of itself, slightly cropped at the sides so it's bigger
            fw = int(W * 1.32) // 2 * 2
            fc.append(f"[0:v]{pre}split[a][b];[a]scale={W}:{BH}:force_original_aspect_ratio=increase,crop={W}:{BH},"
                      f"boxblur=24:2,eq=brightness=-0.12,setsar=1[bg];[b]scale={fw}:-2,setsar=1[fg];"
                      f"[bg][fg]overlay=(W-w)/2:(H-h)/2-{0 if meme else 60},fps={FPS}[base]")
    else:
        has_a = False
        rng = random.Random(seed)
        colors = rng.choice([("#59ffa0", "#120a29"), ("#ffd23f", "#1b1035"), ("#ff6ad5", "#0b1a2e"), ("#5ce1ff", "#1d0d1f")])
        inputs += ["-f", "lavfi", "-t", f"{length:.2f}", "-i",
                   f"life=s=135x240:mold=10:r={FPS}:ratio=0.09:seed={seed % 100000}:life_color={colors[0]}:"
                   f"death_color={colors[1]}:stitch=1"]
        fc.append(f"[0:v]scale={W}:{BH}:flags=neighbor,hue=h=t*14,format=yuv420p,setsar=1[base]")
    cur = "base"
    if look == "nostalgic":  # soft, warm, dreamy: like an old phone video remembered
        fc.append(f"[{cur}]split[n1][n2];[n2]gblur=sigma=14[glow];[n1][glow]blend=all_mode=screen:all_opacity=0.35,"
                  f"eq=saturation=1.3:contrast=1.04:gamma=1.04,colorbalance=rs=0.05:bs=-0.04,vignette=PI/5[lk]")
        cur = "lk"
    if zooms:  # snap punch-ins on the whole frame (the meme "zoom" beat)
        z = "+".join(f"{max(0.0, float(x.get('scale', 1.3)) - 1):.3f}*between(it,{float(x['t']):.2f},"
                     f"{float(x['t']) + float(x.get('dur', 0.8)):.2f})" for x in zooms)
        fc.append(f"[{cur}]zoompan=z='1+{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{BH}:fps={FPS}[zm]")
        cur = "zm"
    if meme:  # black canvas: caption bar on top, the clip in the middle
        fc.append(f"[{cur}]pad={W}:{H}:0:{MEME_TOP}:black[pd]")
        cur = "pd"
    n_in = 1
    # Atul (2026-12-09): no random emojis slapped on clips. Only real pictures or a punchline label survive.
    popups = [x for x in popups if x.get("picture") or str(x.get("text") or "").strip()]
    for i, p in enumerate(popups):
        png = work / f"pop{i}.png"
        pw, ph = popup_png(png, p.get("emoji", ""), p.get("text", ""), p.get("picture"))
        fx, fy = POS.get(p.get("pos", "center"), POS["center"])
        if meme:  # keep pop-ups inside the clip window
            fy = (MEME_TOP + fy * MEME_H) / H
        t0, t1 = float(p["t"]), float(p["t"]) + float(p.get("dur", 1.2))
        inputs += ["-i", str(png)]
        fc.append(f"[{cur}][{n_in}:v]overlay={int(fx * W - pw / 2)}:{int(fy * H - ph / 2)}:"
                  f"enable='between(t,{t0:.2f},{t1:.2f})'[p{i}]")
        cur, n_in = f"p{i}", n_in + 1
    ass = work / "captions.ass"
    write_ass(ass, list(caps), hook=hook, label=label, credit=credit, total=length, emphasis=emphasis,
              cap_y=MEME_TOP + int(MEME_H * 0.74) if meme else 1180, top_text=top_text,
              top_style=top_style)
    fc.append(f"[{cur}]subtitles=filename='{_ff(ass)}':fontsdir='{_ff(FONTS)}',format=yuv420p[vout]")

    # audio: source and/or narration, plus effects
    mix = []
    if video and has_a and keep_source_audio:
        fc.append(f"[0:a]aresample=44100,volume={0.35 if audio else 1.0}[src]")
        mix.append("[src]")
    if audio:
        inputs += ["-i", str(audio)]
        fc.append(f"[{n_in}:a]aresample=44100,volume=1.0[nar]")
        mix.append("[nar]"); n_in += 1
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fc.append(f"[{n_in}:a]aresample=44100,volume={music_vol:.2f},atrim=0:{length:.2f}[mus]")
        mix.append("[mus]"); n_in += 1
    for i, s in enumerate(sounds):
        try:
            p = sfx.path(s["name"] if s.get("name") in sfx.ALL else "pop", work)
        except KeyError:
            continue
        inputs += ["-i", str(p)]
        ms = int(float(s["t"]) * 1000)
        fc.append(f"[{n_in}:a]aresample=44100,volume={float(s.get('vol', 0.7)):.2f},adelay={ms}|{ms}[s{i}]")
        mix.append(f"[s{i}]"); n_in += 1
    if not mix:
        inputs += ["-f", "lavfi", "-t", f"{length:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
        mix.append(f"[{n_in}:a]")
    fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,alimiter=limit=0.9,"
              f"aformat=channel_layouts=stereo[aout]" if len(mix) > 1 else
              f"{mix[0]}alimiter=limit=0.9,aformat=channel_layouts=stereo[aout]")
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
           "-t", f"{length:.2f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    _run(cmd)
    _run(["ffmpeg", "-v", "error", "-y", "-ss", f"{min(1.5, length / 2):.2f}", "-i", str(out), "-frames:v", "1",
          "-vf", "scale=360:-2", str(Path(out).parent / "thumb.jpg")])
    return out

def _ff(p):
    """Path for an ffmpeg filter argument (escape : and ' for Windows drive letters)."""
    return str(Path(p)).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

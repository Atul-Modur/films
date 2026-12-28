"""Relatable meme Shorts: a setup caption in a black bar on top ("Bro: 'if you crash we're playing Fortnite' / Me:"),
a funny clip from free stock footage as the punchline, silly generated music, a sound effect and zoom on the beat."""
import json, os, random
from pathlib import Path
from .. import llm
from ..jsonout import parse
from . import db as cdb, music, render, stock

SYSTEM = """You make niche, creative meme Shorts for teens and gamers. Format: a caption bar on top, a short silly
clip underneath as the punchline. The best ones are SPECIFIC and a little unhinged: a tiny story or a weirdly exact
situation that a certain group instantly recognises, not a generic "me when" joke.
Good: 'The one kid in the group project who says "I'll do the title page"' / 'POV: the Roblox obby says
"easy" and it's stage 47' / 'My dog when the delivery guy walks past the SAME house he's walked past 900 times' /
'Speedrunners when the game has one frame of lag' / mini stories that change the caption mid-clip
(setup -> twist: 'Bro said "trust me, I've done this before"' ... then 'He had not done this before').
Second format, "nostalgic" (Atul's reference): a POV with an exact year and a tiny, painfully specific childhood
memory everyone had, e.g. 'POV: It's 2016, you're playing Temple Run and your sibling says "if you die, it's my
turn"' / 'POV: it's 2012 and the whole family is waiting for the one computer to finish loading'. Soft, warm,
bittersweet; the clip just has to feel like that memory (kids playing, old screens, rain on a window, a bus ride).
Title like 'Those were the days 😭💗'. Pick mood "nostalgic" for these, "silly" for jokes.
Third format, "aesthetic" (another of Atul's references): full-screen footage, no bars, ONE short line in
sentence case in the middle ("Chinese students are my inspiration" style, but never about real identifiable kids
or any ethnic group; use the clip's vibe: "4 AM library arc", "he locked in after one bad grade",
"discipline > motivation"). Slow, moody, slowed-phonk music. Pick mood "aesthetic" for these.
Fourth format, "split" (Atul's reference edAZQ-Yi3mg): two clips stacked, the top one is the situation, the
bottom one is the absurd "real life" version of it (e.g. top: a dog slipping on a floor / bottom: astronauts
bunny-hopping on the Moon), with a hand-drawn red circle on the bottom clip and a red arrow pointing up at the
top one, like someone annotating "this is literally that". Caption: a short line ("Keys keys keys o algo" energy,
4-8 words, can be deadpan). Pick mood "split" and give "pick2" (the bottom clip).
Bad: generic Minecraft/Fortnite "when you need X" jokes, anything you've seen a thousand times.
Never use footage of real tragedies, wars, weapons tests, accidents with victims, or real people's suffering as
the punchline, even if it's public domain; animals, objects, machines, slapstick and harmless fails only.
Rules: the clip must actually fit the caption (judge by its description); no insults about real people, groups or
bodies; no swearing beyond "bro"/"lowkey"-level slang; fine for 13+."""

def plan(con, cfg, item_id):
    mc = cfg.get("memes") or {}
    qs = (mc.get("focus_queries") if os.getenv("FILMS_MEME_MOOD", "") == "focus" else None) or mc.get("queries") or ["funny dog"]
    queries = random.sample(qs, k=min(5, len(qs)))
    cands = []
    for q in queries:
        for c in stock.find(cfg, q, 10):
            if 4 <= c["duration"] <= 60 and c.get("desc"):
                cands.append(c)
    random.shuffle(cands)
    cands = cands[:30]
    if not cands:
        return None
    told = [r["title"] for r in con.execute("SELECT title FROM items WHERE kind='meme' AND title IS NOT NULL ORDER BY id DESC LIMIT 60")]
    shown = [{"i": i, "clip": c["desc"], "seconds": c["duration"]} for i, c in enumerate(cands)]
    angles = mc.get("angles") or ["something oddly specific from school life"]
    force = os.getenv("FILMS_MEME_MOOD", "")
    if force:
        angles = [a for a in angles if f"mood {force}" in a] or angles
    pdf = force in ("pdf", "focus")  # focus = pdf + only the research-backed angles. Atul 2026-12-11: follow the clipping-page guide (PDF) word for word
    if pdf:
        angles = [a for a in angles if "mood nostalgic" not in a and "mood aesthetic" not in a and "mood split" not in a] or angles
    angle = random.choice(angles) + (f" — use mood \"{force}\"" if force and not pdf else "")
    prompt = f"""Niche angle for this one: {angle}
Channel style: {cfg.get("style_notes") or "-"}
Memes already posted (don't repeat the joke): {json.dumps(told) if told else "none"}

Free stock clips you can use (description from the stock site):
{json.dumps(shown, indent=1)}

Pick ONE clip and write the meme. Reply with JSON only:
{{"pick": 0, "why": "one line", "mood": "silly | nostalgic | aesthetic | split", "pick2": 1,
  "send_to": {{"who": "who a viewer sends this to", "they_type": "what they'd type, e.g. 'bro this is you'"}},
  "caption": "the top caption, max 16 words; use \\n for a line break before a 'Me:' style punch",
  "twist": {{"t": 4.0, "text": "optional second caption that replaces the first mid-clip (mini story), or empty"}},
  "start": 0.0, "seconds": 9,
  "punch_t": 2.5,
  "sound": "vine_boom|bruh|sad_trombone|airhorn|boing|laugh_track|crickets|dun_dun|wow|sigma|fart|damage|record_stop|whoosh|ding|pop|riser|drum_hit (meme sounds: pick the funniest fit)",
  "zoom": true,
  "popup": {{"emoji": "😭", "text": "", "t": 3.0, "picture": "optional 2-3 words for a silly photo sticker, e.g. 'surprised cat'"}},
  "title": "the channel-style title (casual, 😭🙏, #funny #viral + one topic tag)",
  "description": "one short line + 3 hashtags",
  "tags": ["..."]}}
start/seconds = which part of the clip (6-12 seconds); punch_t = seconds from start where the funniest moment is."""
    if pdf:
        prompt += """

THIS ONE FOLLOWS ATUL'S CLIPPING GUIDE WORD FOR WORD (mood must be "silly"):
- Invent a meme format/joke that is NOT in the posted list and that you haven't seen a thousand times online.
  A reaction to chaos is funny; pretty footage isn't. Pick a clip with a clear payoff (a fail, an animal winning,
  instant karma: a brag then disaster within 3 seconds, "called it", life-sim irony).
- Edit grammar (done for you): teaser of the payoff first -> white flash + whoosh -> setup -> payoff with a
  freeze -> reaction hold with the punchline label -> hard cut so it loops. So: seconds 9-13, punch_t at 70-85%
  of seconds, and at least 6 s of footage before punch_t.
- "caption" is the HOOK shown on top from frame one: ALL CAPS, adds context, never describes ("X DOES Y" is
  banned), provocative claim > curiosity gap, contains a search keyword (game, animal, place). Good hooks:
  "HE PROMISED CHAT NO MORE CRASHING", "GTA 6 COPS DON'T DO ROLEPLAY". No emoji in it. No twist.
- "punchline": 1-3 WORDS ALL CAPS for the reaction hold, e.g. "INSURANCE: DENIED", "CALL DROPPED",
  "GRANDMA DOWN", "INTRUSIVE THOUGHTS LOADING...". Never the same idea as the hook. No emoji.
- "title" (the post caption): 1-6 words in a friend's voice with the search keyword, sentence case, exactly one
  emoji, never a question. e.g. "day one and lucia already has a record". Never "official", "leak", "giveaway".
- "description": the title line, a blank line, "Credit: <footage author> (<provider>)", a blank line, then 3-5
  hashtags (#<keyword> #<specific> #gaming #funnymoments style). Never end with a question.
- popup: leave empty (no emoji stickers). "sound": the payoff sound.
- Send test: you must be able to name who a viewer sends it to. No obvious friend = pick another clip.
Add "punchline" to the JSON."""
        if mc.get("research_brief"):
            prompt += "\n\nRESEARCH BRIEF (copy what works, avoid what flopped):\n" + mc["research_brief"]
        if force == "focus":  # research-led runs: only the winning angles
            angle = random.choice([a for a in (mc.get("angles") or []) if a.startswith(("GAME MECHANIC", "SCHOOL POV"))] or [angle])
            prompt = prompt.replace(prompt.split("\n", 1)[0], f"Niche angle for this one: {angle}", 1)
    p = parse(llm.ask(prompt, cfg, model_key="clips_writer", system=SYSTEM, timeout=300))
    if pdf:
        p.update({"pdf": True, "mood": "silly", "popup": {}, "twist": {}})
    c = cands[max(0, min(len(cands) - 1, int(p.get("pick", 0))))]
    p["clip"] = {k: c.get(k) for k in ("id", "url", "duration", "author", "page", "provider", "license", "desc")}
    if p.get("mood") == "split":
        j = int(p.get("pick2", -1)) if str(p.get("pick2", "")).lstrip("-").isdigit() else -1
        if not (0 <= j < len(cands)) or cands[j]["id"] == c["id"]:
            p["mood"] = "silly"
        else:
            p["clip2"] = {k: cands[j].get(k) for k in ("id", "url", "duration", "author", "page", "provider", "license", "desc")}
    return p

def make(con, cfg, item):
    p = json.loads(item["plan"])
    work = cdb.OUT / str(item["id"])
    work.mkdir(parents=True, exist_ok=True)
    c = p["clip"]
    secs = max(5.0, min(14.0, float(p.get("seconds", 9))))
    start = max(0.0, min(float(p.get("start", 0)), c["duration"] - secs))
    seg = work / "clip.mp4"
    secs = stock.cut(c, secs, seg, start=start, size=(1080, 1920) if p.get("mood") == "aesthetic" else (1080, 1210))
    if p.get("mood") == "split" and p.get("clip2"):
        return _split(con, cfg, item, p, work, seg, secs)
    punch = max(0.5, min(secs - 0.5, float(p.get("punch_t", secs / 2))))
    if p.get("pdf"):
        return _pdf_cut(con, cfg, item, p, work, seg, secs, punch)
    sounds = [{"t": punch, "name": p.get("sound") or "boom", "vol": 0.7}]
    zooms = [{"t": punch, "dur": min(1.2, secs - punch), "scale": 1.25}] if p.get("zoom", True) else []
    pop = p.get("popup") or {}
    pic = None
    if pop.get("picture") and not str(pop["picture"]).startswith("optional"):
        pic, pc = stock.picture(str(pop["picture"])[:60], work)
        if pc:
            src = json.loads(con.execute("SELECT source FROM items WHERE id=?", (item["id"],)).fetchone()[0] or "{}")
            src.setdefault("stock", []).append(pc)
            cdb.update(con, item["id"], source=src)
    popups = [{"t": max(0.0, min(secs - 1, float(pop.get("t", punch)))), "dur": 1.6, "emoji": pop.get("emoji", ""),
               "text": pop.get("text", ""), "picture": pic, "pos": "bottom"}] if (pop.get("emoji") or pop.get("text") or pic) else []
    nost = p.get("mood") == "nostalgic"
    aes = p.get("mood") == "aesthetic"
    if aes:  # calm full-screen edit: no sound effects, no punch-in, no pop-ups
        sounds, zooms = [], []
    if nost:  # calm: no boom, no punch-in; a soft ding at most
        sounds, zooms = ([{"t": punch, "name": "ding", "vol": 0.3}] if p.get("sound") == "ding" else []), []
    mus, mcred = music.get(cfg, "meme", work / "music.wav", secs, seed=item["id"] * 31,
                           mood="nostalgic" if nost else "aesthetic" if aes else None)
    if mcred:  # re-read: the sticker credit may have just been added
        src = json.loads(con.execute("SELECT source FROM items WHERE id=?", (item["id"],)).fetchone()[0] or "{}")
        src["music"] = mcred
        cdb.update(con, item["id"], source=src)
    out = work / "video.mp4"
    top = p.get("caption")
    tw = p.get("twist") or {}
    if tw.get("text") and not str(tw["text"]).startswith("optional") and 1.0 < float(tw.get("t", 0)) < secs - 1:
        top = [{"t": 0, "text": top}, {"t": float(tw["t"]), "text": tw["text"]}]
        sounds.append({"t": float(tw["t"]), "name": "record_stop", "vol": 0.55})
    if aes:
        popups, top = [], p.get("caption")
    render.render(out, work, video=seg, start=0, length=secs, framing="fill", keep_source_audio=False,
                  zooms=zooms, popups=popups, sounds=sounds, layout="full" if aes else "meme", top_text=top,
                  music=mus, music_vol=0.8 if (nost or aes) else 0.55,
                  look="nostalgic" if nost else None, top_style="TopW" if nost else "Mid" if aes else "Top")
    seg.unlink(missing_ok=True); mus.unlink(missing_ok=True)
    return out


def _annotation(path, rng):
    """Transparent 1080x1920 PNG: a wobbly hand-drawn red circle on the bottom clip, an arrow up to the top one."""
    import math
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    red = (235, 30, 30, 255)
    cx, cy, rx, ry = 560 + rng.randint(-60, 60), 1440 + rng.randint(-40, 40), 330, 230
    pts = []
    for k in range(0, 400):  # a bit more than one lap, like a real marker circle
        a = k / 400 * 2.15 * math.pi - 0.4
        wob = 1 + 0.05 * math.sin(a * 3 + 1.3) + 0.03 * math.sin(a * 7)
        pts.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a)))
    d.line(pts, fill=red, width=16, joint="curve")
    # arrow: from the circle's top-left up into the top clip, slightly curved
    x0, y0, x1, y1 = cx - 150, cy - ry - 10, 300 + rng.randint(-40, 40), 700
    arc = [(x0 + (x1 - x0) * t + 60 * math.sin(math.pi * t), y0 + (y1 - y0) * t) for t in [i / 40 for i in range(41)]]
    d.line(arc, fill=red, width=16, joint="curve")
    ang = math.atan2(arc[-1][1] - arc[-4][1], arc[-1][0] - arc[-4][0])
    for da in (2.6, -2.6):
        d.line([arc[-1], (arc[-1][0] + 70 * math.cos(ang + da), arc[-1][1] + 70 * math.sin(ang + da))], fill=red, width=16)
    im.save(path)
    return path

def _split(con, cfg, item, p, work, top, secs):
    import subprocess
    c2 = p["clip2"]
    top2 = work / "top.mp4"
    bot = work / "bottom.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(top), "-vf", "scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(top2)], check=True)
    stock.cut(c2, secs, bot, start=None, size=(1080, 960))
    ann = _annotation(work / "annotation.png", random.Random(item["id"]))
    stacked = work / "stacked.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(top2), "-i", str(bot), "-loop", "1", "-i", str(ann),
                    "-filter_complex", f"[0:v][1:v]vstack=inputs=2,setsar=1[st];[st][2:v]overlay=0:0:enable='gte(t,0.8)':shortest=1,"
                    f"trim=0:{secs:.2f},format=yuv420p[v]", "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "19", "-r", "30", str(stacked)], check=True)
    src = json.loads(con.execute("SELECT source FROM items WHERE id=?", (item["id"],)).fetchone()[0] or "{}")
    src.setdefault("stock", []).append({k: c2.get(k) for k in ("id", "author", "page", "provider", "license")})
    mus, mcred = music.get(cfg, "meme", work / "music.wav", secs, seed=item["id"] * 31, mood="phonk")
    if mcred:
        src["music"] = mcred
    cdb.update(con, item["id"], source=src)
    out = work / "video.mp4"
    render.render(out, work, video=stacked, start=0, length=secs, framing="fill", keep_source_audio=False,
                  sounds=[{"t": 0.8, "name": "pop", "vol": 0.6}], layout="full", top_text=p.get("caption"),
                  top_style="Mid", music=mus, music_vol=0.9)
    for x in (top, top2, bot, stacked, mus):
        if x:
            Path(x).unlink(missing_ok=True)
    return out


def _pdf_cut(con, cfg, item, p, work, seg, secs, punch):
    """The guide's grammar: [teaser] -> [white flash + whoosh] -> [setup] -> [payoff + freeze]
    -> [reaction hold + punchline] -> hard cut. Hook on top from frame one, no emoji anywhere on screen."""
    from . import edit
    punch = max(2.5, min(secs - 0.8, punch))
    edited, total, remap, info = edit.payoff_first(seg, work / "edited.mp4", 0.0, secs, punch, teaser=2.6, freeze=0.8)
    sounds = [{"t": max(0.0, info["flash_at"] - 0.25), "name": "whoosh", "vol": 0.7},
              {"t": info["payoff_at"], "name": p.get("sound") or "vine_boom", "vol": 0.7}]
    pl = str(p.get("punchline") or "").strip().upper()[:28]
    popups = [{"t": info["payoff_at"] + 0.1, "dur": max(1.0, total - info["payoff_at"] - 0.1), "emoji": "",
               "text": pl, "pos": "center"}] if pl else []
    mus, mcred = music.get(cfg, "meme", work / "music.wav", total, seed=item["id"] * 31)
    src = json.loads(con.execute("SELECT source FROM items WHERE id=?", (item["id"],)).fetchone()[0] or "{}")
    if mcred:
        src["music"] = mcred
    cdb.update(con, item["id"], source=src, plan={**p, "edit": info})
    out = work / "video.mp4"
    render.render(out, work, video=edited, start=0, length=total, framing="fill", keep_source_audio=False,
                  zooms=[], popups=popups, sounds=sounds, layout="meme", top_text=str(p.get("caption") or "").upper(),
                  music=mus, music_vol=0.5, top_style="Top")
    for x in (seg, edited, mus):
        if x:
            Path(x).unlink(missing_ok=True)
    from .lore import _loudnorm
    _loudnorm(out)
    return out

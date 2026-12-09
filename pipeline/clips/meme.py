"""Relatable meme Shorts: a setup caption in a black bar on top ("Bro: 'if you crash we're playing Fortnite' / Me:"),
a funny clip from free stock footage as the punchline, silly generated music, a sound effect and zoom on the beat."""
import json, random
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
Bad: generic Minecraft/Fortnite "when you need X" jokes, anything you've seen a thousand times.
Never use footage of real tragedies, wars, weapons tests, accidents with victims, or real people's suffering as
the punchline, even if it's public domain; animals, objects, machines, slapstick and harmless fails only.
Rules: the clip must actually fit the caption (judge by its description); no insults about real people, groups or
bodies; no swearing beyond "bro"/"lowkey"-level slang; fine for 13+."""

def plan(con, cfg, item_id):
    mc = cfg.get("memes") or {}
    queries = random.sample(mc.get("queries") or ["funny dog"], k=min(4, len(mc.get("queries") or [1])))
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
    angle = random.choice(mc.get("angles") or ["something oddly specific from school life"])
    prompt = f"""Niche angle for this one: {angle}
Channel style: {cfg.get("style_notes") or "-"}
Memes already posted (don't repeat the joke): {json.dumps(told) if told else "none"}

Free stock clips you can use (description from the stock site):
{json.dumps(shown, indent=1)}

Pick ONE clip and write the meme. Reply with JSON only:
{{"pick": 0, "why": "one line", "mood": "silly | nostalgic | aesthetic",
  "send_to": {{"who": "who a viewer sends this to", "they_type": "what they'd type, e.g. 'bro this is you'"}},
  "caption": "the top caption, max 16 words; use \\n for a line break before a 'Me:' style punch",
  "twist": {{"t": 4.0, "text": "optional second caption that replaces the first mid-clip (mini story), or empty"}},
  "start": 0.0, "seconds": 9,
  "punch_t": 2.5,
  "sound": "boom|record_stop|ding|pop|drum_hit|whoosh",
  "zoom": true,
  "popup": {{"emoji": "😭", "text": "", "t": 3.0, "picture": "optional 2-3 words for a silly photo sticker, e.g. 'surprised cat'"}},
  "title": "the channel-style title (casual, 😭🙏, #funny #viral + one topic tag)",
  "description": "one short line + 3 hashtags",
  "tags": ["..."]}}
start/seconds = which part of the clip (6-12 seconds); punch_t = seconds from start where the funniest moment is."""
    p = parse(llm.ask(prompt, cfg, model_key="clips_writer", system=SYSTEM, timeout=300))
    c = cands[max(0, min(len(cands) - 1, int(p.get("pick", 0))))]
    p["clip"] = {k: c.get(k) for k in ("id", "url", "duration", "author", "page", "provider", "license", "desc")}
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
    punch = max(0.5, min(secs - 0.5, float(p.get("punch_t", secs / 2))))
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

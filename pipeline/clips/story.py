"""Brainrot stories: Claude writes a fast, weird, captioned story; Kokoro narrates; it plays over gameplay."""
import json, random, wave
from .. import llm, tts
from ..jsonout import parse
from . import db as cdb, render, sources

SYSTEM = """You write narration for a "brainrot" story Shorts channel: fast, weird, gripping stories told over
gameplay footage, the kind teenagers watch to the end. Voice: a friend telling you something insane,
casual and punchy ("so in 2011...", "and here's where it gets weird"), short sentences, zero filler.
Rules:
- First sentence is the hook and must make someone stop scrolling. No "in this video", no greetings.
- Build tension, one twist, then a payoff or an unsettling last line that loops back to the hook.
- Truthfulness: say what KIND of story it is. kind "true" = real events, every fact must be accurate and checkable
  (search the web to confirm); kind "legend" = a myth, creepypasta or rumour, and the narration says so
  ("legend says", "people claim"); kind "fiction" = made up, and it must not pretend to be real
  (no real private people, no real victims). Never invent fake facts about real people or real incidents.
- Fine for teens: no gore, sexual content, slurs, self-harm, hate, or harassment of real people.
- No other creator's characters, catchphrases or copyrighted story; legends and public events are fine.
- Make it FUNNY as well as interesting: jokes, absurd comparisons, a "bro really said..." aside or two.
- Funny inserts: at 2-4 beats, cut to a 2-3 second funny reaction clip from free stock footage (describe it in
  2-4 plain search words a stock site would match: "shocked cat", "man facepalm", "dog running away", "baby crying").
- Silly pictures: 1-3 beats can show a silly picture sticker instead of an emoji ("picture": 2-3 search words
  for a free photo, e.g. "surprised cat", "goat screaming", "confused dog", "potato").
- Meme beats: mark 2-4 moments for a reaction pop-up (an emoji, optional 1-3 word meme text) and a sound
  effect (meme sounds: vine_boom, bruh, sad_trombone, airhorn, boing, laugh_track, crickets, dun_dun, wow, sigma,
  damage, record_stop, whoosh, ding, pop, riser, drum_hit). Use them where a viewer would react.
GENUINELY INTERESTING (Atul's main ask): every story must contain at least two real, surprising, checkable facts
woven into the plot (e.g. Napoleon really was mobbed by rabbits at a hunt, Tesla really fell in love with a pigeon,
Ben Franklin really proposed the turkey jokes, Einstein really turned down being president of Israel). Search the
web to confirm each one. The viewer should leave knowing something weird and true. No generic plots: be specific,
escalate, give each character a voice that fits who they really were, and land a twist nobody saw coming.
CROSSOVERS (several famous people in one brainrot story): use the cast you are given, long-dead historical figures
only. It is kind "fiction" and the narration makes that obvious from line one ("imagine...", "so in this
universe..."). Only make fun of what they are publicly known for; nothing sexual, hateful, or degrading. Never put
living celebrities, influencers or streamers in a story. Real facts in a crossover must still be true, and you list
them in "sources"."""

def write(con, cfg, item_id):
    sc = cfg.get("story") or {}
    told = [r["title"] for r in con.execute("SELECT title FROM items WHERE kind='story' AND title IS NOT NULL "
                                            "ORDER BY id DESC LIMIT 80")]
    lanes = [l if isinstance(l, dict) else {"lane": l, "weight": 1} for l in (sc.get("lanes") or [])] \
        or [{"lane": "weird true internet stories", "weight": 1}]
    lane = random.choices([l["lane"] for l in lanes], weights=[float(l.get("weight", 1)) for l in lanes])[0]
    extra = ""
    if lane.startswith("crossover"):
        cast = random.sample(sc.get("cast") or ["Napoleon", "Albert Einstein", "Nikola Tesla"],
                             k=min(random.choice([3, 4]), len(sc.get("cast") or [1, 2, 3])))
        seeds = random.sample(sc.get("premises") or ["they end up in the same group chat"],
                              k=min(3, len(sc.get("premises") or [1])))
        extra = (f"\nCast (use all of them): {', '.join(cast)}"
                 f"\nPremise ideas (pick one or invent something funnier in the same spirit): {json.dumps(seeds)}"
                 "\nUse their real quirks and at least two real weird facts about them as plot points."
                 "\nPictures: you can use the characters' portraits as silly picture stickers"
                 " (picture: e.g. 'Napoleon portrait').")
    lo, hi = sc.get("words", [140, 190])
    prompt = f"""Write one story Short. Lane: {lane}{extra}
Channel style (follow it, especially for the title): {cfg.get("style_notes") or "-"}
Length: {lo}-{hi} words of narration.
Stories already told (never repeat one, or the same incident): {json.dumps(told) if told else "none yet"}

Reply with JSON only:
{{"title": "under 60 chars in the channel style, no clickbait the story doesn't pay off",
  "kind": "true | legend | fiction",
  "hook": "the caption bar on top for the whole video, meme style, max 12 words, e.g. 'POV: you find a door that isn't on the map' or 'Bro: \\"it's just a game\\"\\nThe game:'",
  "lines": ["sentence 1 (the hook)", "sentence 2", "..."],
  "emphasis": ["up to 6 single words to colour in the captions"],
  "beats": [{{"line": 0, "emoji": "one emoji", "text": "optional 1-3 words", "sound": "boom", "zoom": true, "insert": "shocked cat", "picture": "confused dog"}}],
  "description": "1-2 sentences + 3 hashtags (#shorts is added for you)",
  "tags": ["..."],
  "sources": ["for true stories: where the facts can be checked"]}}"""
    s = parse(llm.ask(prompt, cfg, model_key="clips_writer", system=SYSTEM, con=None, item_id=None,
                      web=True, timeout=600))  # every story now carries real facts to check
    if not s.get("lines"):
        raise ValueError("story has no lines")
    s["lane"] = lane
    return s

def _word_times(lines, spans):
    """Spread each line's words over its spoken span, weighted by word length (no forced alignment needed)."""
    out = []
    for line, (t0, d) in zip(lines, spans):
        words = line.split()
        if not words:
            continue
        speak = max(0.3, d - 0.12)
        weights = [len(w.strip(".,!?\"'")) + 2 for w in words]
        tot, t = sum(weights), t0
        for w, k in zip(words, weights):
            dur = speak * k / tot
            out.append({"t": round(t, 3), "end": round(t + dur, 3), "word": w})
            t += dur
    return out

def make(con, cfg, item):
    s = json.loads(item["plan"])
    work = cdb.OUT / str(item["id"])
    work.mkdir(parents=True, exist_ok=True)
    vcfg = {"voice": {"engine": "kokoro", "voice": "am_puck", "speed": 1.18, "fallback_windows_voice": False,
                      **((cfg.get("story") or {}).get("voice") or {})}}
    wavs = []
    for i, line in enumerate(s["lines"]):
        p = work / f"line{i:02d}.wav"
        tts.synth(line, p, vcfg)
        wavs.append(p)
    narr = work / "narration.wav"
    spans = tts.concat(wavs, narr, gap_s=0.05)
    for p in wavs:
        p.unlink(missing_ok=True)
    with wave.open(str(narr)) as w:
        total = w.getnframes() / w.getframerate() + 0.6
    words = _word_times(s["lines"], spans)
    caps = render.chunks(words, max_words=2)
    popups, sounds, zooms, inserts, pictures = [], [{"t": 0.0, "name": "whoosh", "vol": 0.6}], [], [], []
    for b in s.get("beats") or []:
        i = int(b.get("line", 0))
        if not 0 <= i < len(spans):
            continue
        t = spans[i][0] + min(0.4, spans[i][1] / 3)
        pic = None
        if b.get("picture"):
            from . import stock
            pic, pc = stock.picture(str(b["picture"])[:60], work)
            if pc:
                pictures.append(pc)
        if b.get("emoji") or b.get("text") or pic:
            popups.append({"t": t, "dur": 1.6, "emoji": b.get("emoji", ""), "text": b.get("text", ""), "picture": pic,
                           "pos": random.choice(["top", "left", "right"])})
        if b.get("sound"):
            sounds.append({"t": t, "name": b["sound"], "vol": 0.55})
        if b.get("zoom"):
            zooms.append({"t": t, "dur": 0.7, "scale": 1.22})
        if b.get("insert"):
            inserts.append({"t": max(0.0, t - 0.2), "dur": 2.4, "query": str(b["insert"])[:60]})
    # background: our own (or allowed) gameplay, muted; otherwise a generated loop
    bg, start, src_info = None, 0.0, None
    pool = sources.for_story(cfg)
    if pool:
        src = random.choice(pool)
        try:
            f = sources.pick_file(src, set())
            if f:
                bg = sources.fetch(src, f)
                dur = render.duration(bg)[0]
                start = random.uniform(0, max(0.0, dur - total - 1))
                src_info = {"source_id": src["id"], "creator": src.get("creator"), "credit": src.get("credit"),
                            "file": f["ref"], "start": round(start, 1), "end": round(start + total, 1),
                            "permission": src.get("permission"), "role": "background"}
        except Exception as e:
            cdb.log(con, item["id"], "story", f"own gameplay unavailable, trying stock footage: {str(e)[:160]}", "warn")
            bg = None
    if bg is None:  # free stock footage (Pexels/Pixabay licenses), fast-cut montage of one theme
        from . import stock
        bg, credits = stock.montage(cfg, total, work / "background.mp4", inserts=inserts)
        if bg is not None:
            src_info = {"source_id": "stock", "role": "background", "stock": credits + pictures,
                        "permission": {"type": "stock_license", "proof": ", ".join(sorted({c["license"] for c in credits}))}}
    if bg is None:  # Atul (2026-12-08): never post a story over the generated background
        raise RuntimeError("no background footage: add PEXELS_API_KEY / PIXABAY_API_KEY or our own gameplay")
    label = {"fiction": "fictional story", "legend": "internet legend"}.get(s.get("kind"))
    credit = f"gameplay: {src_info['credit']}" if src_info and src_info.get("credit") else None
    out = work / "video.mp4"
    from . import music
    mus, mcred = music.get(cfg, "story", work / "music.wav", total, seed=item["id"])
    if mcred and src_info is not None:
        src_info["music"] = mcred
    render.render(out, work, video=bg, start=start, length=total, framing="fill", audio=narr,
                  keep_source_audio=False, zooms=zooms, popups=popups, sounds=sounds, caps=caps,
                  label=label, credit=credit, emphasis=s.get("emphasis") or [], seed=item["id"] * 7919,
                  layout="meme", top_text=s.get("hook"), music=mus, music_vol=float((cfg.get("music") or {}).get("story_volume", 0.16)))
    mus.unlink(missing_ok=True)
    narr.unlink(missing_ok=True)
    if bg.name == "background.mp4":
        bg.unlink(missing_ok=True)
    return out, src_info, total

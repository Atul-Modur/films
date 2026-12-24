"""Clip Shorts: find hype moments in allowlisted footage, Claude picks the funniest and plans the meme edit."""
import json, random
from pathlib import Path
from .. import llm
from ..jsonout import parse
from . import db as cdb, moments, render, sources

SYSTEM = """You are the editor of a gaming clips Shorts channel (Roblox and other games). You get a few candidate
moments from footage the creator allowed us to clip, with transcripts. Pick the ONE moment a viewer would
replay or send to a friend, and plan a meme edit on top: punch-in zooms on reactions, reaction pop-ups
(emoji + 1-3 word meme text), sound effects on beats, and a short hook at the top.
Rules:
- Our edit must ADD something (context, jokes, timing); never just re-post the footage.
- Respect the creator's rules exactly (credit, length, banned topics). Keep the credit on screen.
- Don't change what happened or put words in anyone's mouth; captions follow the transcript.
- Fine for teens: no slurs, sexual content or harassment; skip a moment that relies on them.
- If none of the moments is actually funny or interesting, skip (that's better than a weak video).
The edit grammar (payoff-first): we open on a 2-3 s teaser of the funniest moment with the hook, white flash +
whoosh, then play it from the setup, freeze ~0.6 s on the payoff, and hold on the reaction with a punchline label,
then hard cut so it loops. So pick a moment with a clear setup and a payoff at ~70-85% of the cut.
Text rules: the hook ADDS context, never describes ("STREAMER DOES X" is banned); good: "HE PROMISED CHAT NO MORE
CRASHING", "NASA SAID BE CAREFUL"; put a search keyword (game, place, person) in it. Punchline: 1-3 words, e.g.
"INSURANCE: DENIED", "CALL DROPPED". No emoji in hook/punchline text.
Send test: say who a viewer would send this to and what they'd type ("bro this is you"). No obvious friend = skip."""

def plan(con, cfg, item_id):
    """Pick a source + file, find moments, ask Claude. Returns (plan, source_info, local file) or None."""
    ok, _ = sources.allowed(cfg)
    if not ok:
        return None
    cc = cfg.get("clip") or {}
    lo, hi = cc.get("length_s", [18, 45])
    src = random.choice(ok)
    used_rows = con.execute("SELECT file, start, end FROM used WHERE source_id=?", (src["id"],)).fetchall()
    used_refs = {r["file"] for r in used_rows}
    for _try in range(4):  # free-licensed archives have lots of silent film: we need real talk + reactions
        f = sources.pick_file(src, used_refs)
        if not f:
            cdb.log(con, item_id, "finder", f"source {src['id']}: no video files found", "warn")
            return None
        path = sources.fetch(src, f)
        dur, _, _, has_audio = moments.duration(path)
        if has_audio or (src.get("permission") or {}).get("type") != "free_license":
            break
        used_refs.add(f["ref"])
        con.execute("INSERT INTO used VALUES (?,?,?,?,?,strftime('%s','now'))", (src["id"], f["ref"], 0, dur, item_id))
        con.commit()
        path.unlink(missing_ok=True)
    else:
        cdb.log(con, item_id, "finder", f"source {src['id']}: only silent footage found", "warn")
        return None
    if dur > cc.get("max_source_minutes", 240) * 60:
        cdb.log(con, item_id, "finder", f"source {src['id']}: file longer than max_source_minutes, skipped", "warn")
        return None
    avoid = [(r["start"], r["end"]) for r in used_rows if r["file"] == f["ref"]]
    sents, cands = [], []
    if cc.get("transcribe", True) and dur <= cc.get("full_transcript_max_minutes", 60) * 60:
        words = moments.transcribe_full(path)  # transcript-first: sentence windows, hype + talk ranked
        if words:
            cands, sents = moments.transcript_candidates(path, words, n=cc.get("candidates", 8),
                                                         length=(lo, hi), avoid=avoid)
            for c in cands:
                c["transcript"] = [{**w, "t": round(w["t"] - c["start"], 2), "end": round(w["end"] - c["start"], 2)}
                                   for w in words if c["start"] <= w["t"] < c["end"]]
    if not cands:  # no speech (or too long to transcribe whole): loudness peaks, transcribed one by one
        cands = moments.candidates(path, n=cc.get("candidates", 6), length=(lo, hi), avoid=avoid)
        for c in cands:
            c["transcript"] = moments.transcribe(path, c["start"], c["end"]) if cc.get("transcribe", True) else []
    if not cands:
        cdb.log(con, item_id, "finder", f"no fresh moments left in a {src['id']} file", "warn")
        return None
    perm = src.get("permission") or {}
    shown = [{"i": i, "start": c["start"], "end": c["end"], "hype_score": c["score"],
              "transcript": " ".join(f"[{w['t']:.1f}] {w['word']}" for w in c["transcript"]) or "(no speech)"}
             for i, c in enumerate(cands)]
    prompt = f"""Channel style (follow it, especially for the title): {cfg.get("style_notes") or "-"}
Creator: {src.get('creator')}  (credit: {f.get('credit') or src.get('credit') or 'our own footage'})
Footage: {f.get('name') or f['ref']}
Creator's rules: {perm.get('rules') or 'none beyond credit'}
Finished clip length: {lo}-{hi} seconds. Times in a transcript are seconds from the candidate's start.

Candidates:
{json.dumps(shown, indent=1)}

First score EVERY candidate 1-10 for its chance as a viral Short: hook in the first 2 seconds, emotional punch
(funny, shocking, wholesome), relatable, and makes sense on its own with no context. Then pick the best. If the best
scores under {cc.get("min_score", 6)}, skip.

Reply with JSON only:
{{"scores": [{{"i": 0, "score": 7, "reason": "short"}}],
  "skip": false, "why": "one line on why this one",
  "pick": 0, "cut_start": 0.0, "cut_end": 30.0,
  "title": "under 60 chars, what happens, hooky, no clickbait the clip doesn't pay off",
  "hook": "3-7 words, ALL CAPS, adds context with a search keyword (shown over the teaser)",
  "payoff_t": 12.0, "punchline": "1-3 WORDS", "payoff_sound": "vine_boom|bruh|sad_trombone|airhorn|boing|laugh_track|crickets|dun_dun|wow|sigma|fart|damage|record_stop|whoosh|ding|pop|riser|drum_hit",
  "send_to": {{"who": "your friend who always says 'trust me'", "they_type": "bro this is you"}},
  "framing": "fit (gameplay with blurred edges) or fill (crop the centre)",
  "zooms": [{{"t": 3.2, "dur": 0.8, "scale": 1.3}}],
  "popups": [],
  "spike": [{{"t": 6.0, "face": "neutral|shocked|laughing|deadpan|dead", "line": "max 10 words"}}],
  "sounds": [{{"t": 5.0, "name": "vine_boom|bruh|sad_trombone|airhorn|boing|laugh_track|crickets|dun_dun|wow|sigma|fart|damage|record_stop|whoosh|ding|pop|riser|drum_hit"}}],
  "emphasis": ["words to colour in captions"],
  "description": "1-2 sentences + 3 hashtags",
  "tags": ["..."]}}
cut_start/cut_end are seconds inside the picked candidate; all other times (payoff_t too) are seconds from
cut_start. Finished length (cut) 12-20 s, 12-16 preferred.
"spike": 1-3 reactions from Spike, the channel's own reactor (a tiny CRT-monitor robot with permanent 999 ping:
deadpan, judgy, quick, Gen Z). Each pops in right AFTER a moment a viewer reacts to (never over the creator's key
words) and says one line that riffs on what just happened in this clip: specific, funny, never generic hype
("W", "crazy", "bro what") and never mean about the creator. Popups: leave empty (no emoji stickers)."""
    p = parse(llm.ask(prompt, cfg, model_key="clips_editor", system=SYSTEM, timeout=400))
    best = max([float(x.get("score", 0)) for x in p.get("scores") or []] or [10])
    if best < float(cc.get("min_score", 6)):
        p["skip"], p["why"] = True, f"best moment only scored {best}/10. " + str(p.get("why", ""))
    if not p.get("skip") and not ((p.get("send_to") or {}).get("who")):
        p["skip"], p["why"] = True, "failed the send test (no one to send it to). " + str(p.get("why", ""))
    if p.get("skip"):
        cdb.log(con, item_id, "editor", f"skipped: {p.get('why', '')[:200]}")
        con.execute("INSERT INTO used VALUES (?,?,?,?,?,strftime('%s','now'))",
                    (src["id"], f["ref"], cands[0]["start"], cands[-1]["end"], item_id))
        con.commit()
        return None
    c = cands[max(0, min(len(cands) - 1, int(p.get("pick", 0))))]
    a = max(0.0, float(p.get("cut_start", 0)))
    b = min(c["end"] - c["start"], float(p.get("cut_end", c["end"] - c["start"])))
    if b - a < 6:
        a, b = 0.0, c["end"] - c["start"]
    b = min(b, a + hi)
    p["abs_start"], p["abs_end"] = round(c["start"] + a, 2), round(c["start"] + b, 2)
    if sents:  # never start or end mid-sentence
        s0, s1 = moments.snap(p["abs_start"], p["abs_end"], sents, c["start"], min(dur, c["start"] + a + hi + 3))
        if s1 - s0 >= 6:
            a, b = s0 - c["start"], s1 - c["start"]
            p["abs_start"], p["abs_end"] = s0, s1
    p["words"] = [{**w, "t": w["t"] - a, "end": w["end"] - a} for w in c["transcript"] if a <= w["t"] < b]
    info = {"source_id": src["id"], "creator": src.get("creator"), "credit": f.get("credit") or src.get("credit"),
            "page": f.get("page"), "file": f["ref"],
            "start": p["abs_start"], "end": p["abs_end"], "permission": perm, "role": "clip"}
    return p, info, path

def make(con, cfg, item, path):
    p, src = json.loads(item["plan"]), json.loads(item["source"])
    work = cdb.OUT / str(item["id"])
    work.mkdir(parents=True, exist_ok=True)
    length = p["abs_end"] - p["abs_start"]
    clamp = lambda xs: [x for x in xs or [] if 0 <= float(x.get("t", -1)) < length]
    zooms, popups = clamp(p.get("zooms"))[:2], clamp(p.get("popups"))[:4]
    sounds = [{"vol": 0.6, **s} for s in clamp(p.get("sounds"))[:6]]
    words = p.get("words") or []
    video, start, total = path, p["abs_start"], length
    pay = p.get("payoff_t")
    if pay is not None and 2.0 <= float(pay) <= length - 0.5:  # payoff-first: teaser, flash, freeze, punchline
        from . import edit
        video, total, remap, info = edit.payoff_first(path, work / "edited.mp4", p["abs_start"], p["abs_end"],
                                                     p["abs_start"] + float(pay))
        start = 0.0
        mv = lambda xs: [{**x, "t": round(remap(float(x["t"])), 2)} for x in xs]
        zooms, popups, sounds = mv(zooms), mv(popups), mv(sounds)
        words = [{**w, "t": round(remap(w["t"]), 2), "end": round(remap(w["end"]), 2)} for w in words]
        sounds += [{"t": max(0.0, info["flash_at"] - 0.25), "name": "whoosh", "vol": 0.7},
                   {"t": info["payoff_at"], "name": p.get("payoff_sound") or "record_stop", "vol": 0.5}]
        if p.get("punchline"):  # reaction hold: punchline label right after the freeze
            popups.append({"t": info["payoff_at"], "dur": min(2.2, total - info["payoff_at"]), "emoji": "",
                           "text": str(p["punchline"])[:28], "pos": "center"})
        p["edit"] = info
        cdb.update(con, item["id"], plan=p)
    caps = render.chunks(words, max_words=3)
    credit = src.get("credit")
    from . import music  # phonk under the clip, low enough that the real reactions stay on top
    mus, mcred = (None, None) if p.get("no_music") else music.get(cfg, "clip", work / "music.wav", total, seed=item["id"] * 7)
    if mcred:
        src["music"] = mcred
        cdb.update(con, item["id"], source=src)
    out = work / "video.mp4"
    render.render(out, work, video=video, start=start, length=total, framing=p.get("framing", "fit"),
                  zooms=zooms, popups=popups, sounds=sounds, caps=caps, hook=(p.get("hook") or "").upper() or None,
                  credit=f"clip: {credit}" if credit else None, emphasis=p.get("emphasis") or [],
                  music=mus, music_vol=float(p.get("music_vol") or (cfg.get("music") or {}).get("clip_volume", 0.14)),
                  trim_bottom=float(p.get("trim_bottom") or 0))
    if mus:
        Path(mus).unlink(missing_ok=True)
    if video != path:
        Path(video).unlink(missing_ok=True)
    reacts = clamp(p.get("spike"))[:3]
    if reacts and (cfg.get("spike") or {}).get("enabled", True):
        if pay is not None and p.get("edit"):   # times were written for the uncut clip: move them like the rest
            reacts = [{**r, "t": round(remap(float(r["t"])), 2)} for r in reacts]
        from . import spike
        try:
            withs = spike.overlay(out, work / "video_spike.mp4", reacts, work / "spike")
            if withs:
                Path(withs).replace(out)
        except Exception as e:
            cdb.log(con, item["id"], "spike", f"Spike overlay skipped: {str(e)[:200]}", "warn")
    return out

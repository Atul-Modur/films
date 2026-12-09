"""Clip Shorts: find hype moments in allowlisted footage, Claude picks the funniest and plans the meme edit."""
import json, random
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
- If none of the moments is actually funny or interesting, skip (that's better than a weak video)."""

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
    f = sources.pick_file(src, used_refs)
    if not f:
        cdb.log(con, item_id, "finder", f"source {src['id']}: no video files found", "warn")
        return None
    path = sources.fetch(src, f)
    dur = moments.duration(path)[0]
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
  "hook": "2-6 words on top for the first 3 seconds",
  "framing": "fit (gameplay with blurred edges) or fill (crop the centre)",
  "zooms": [{{"t": 3.2, "dur": 0.8, "scale": 1.3}}],
  "popups": [{{"t": 5.0, "dur": 1.2, "emoji": "💀", "text": "bro", "pos": "top|left|right|center|bottom"}}],
  "sounds": [{{"t": 5.0, "name": "boom|whoosh|ding|pop|riser|record_stop|drum_hit"}}],
  "emphasis": ["words to colour in captions"],
  "description": "1-2 sentences + 3 hashtags",
  "tags": ["..."]}}
cut_start/cut_end are seconds inside the picked candidate; all other times are seconds from cut_start."""
    p = parse(llm.ask(prompt, cfg, model_key="clips_editor", system=SYSTEM, timeout=400))
    best = max([float(x.get("score", 0)) for x in p.get("scores") or []] or [10])
    if best < float(cc.get("min_score", 6)):
        p["skip"], p["why"] = True, f"best moment only scored {best}/10. " + str(p.get("why", ""))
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
    caps = render.chunks(p.get("words") or [], max_words=3)
    credit = src.get("credit")
    out = work / "video.mp4"
    render.render(out, work, video=path, start=p["abs_start"], length=length, framing=p.get("framing", "fit"),
                  zooms=clamp(p.get("zooms"))[:6], popups=clamp(p.get("popups"))[:6],
                  sounds=[{"vol": 0.6, **s} for s in clamp(p.get("sounds"))[:8]], caps=caps, hook=p.get("hook"),
                  credit=f"clip: {credit}" if credit else None, emphasis=p.get("emphasis") or [])
    return out

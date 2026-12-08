"""Hook tournament: the first 2 seconds decide whether a Short is watched or swiped, so we never ship the
writer's first idea for them. After a script is written, Claude drafts several openings in different hook
styles, a separate "scrolling viewer" judge ranks them blind against the rest of the script, and the winner
replaces scene 1 (narration, on-screen text, opening visual) and the cover hook.

Every script records which hook style it used (script["hook"]["style"]), and the monitor records how many
viewers stayed past the first seconds, so the researcher can tell which styles work for OUR audience and
re-weight them (learned.json "hook_styles").

Rules come from public guidance on Shorts hooks (viewers decide in about 1-2 s; 70-80%+ "stayed to watch"
is a good hook) and the outlier Shorts Atul picked. Nothing from other channels is copied.
"""
import json, re
from . import db, learnings, llm
from .jsonout import parse

# The hook styles the tournament draws from. Keys are stable: they are stored on scripts and measured.
STYLES = {
    "impossible_claim": "State the thing that sounds impossible or wrong, flatly, as fact. ('This plug has no up side. Your phone still knows.')",
    "mid_disaster": "Open in the middle of the moment it goes wrong, already in motion. ('The ice is already splitting this pipe.')",
    "wrong_answer": "Say what everyone believes, then kill it in the same breath. ('Ice doesn't burst your pipes.')",
    "giant_number": "One huge, concrete number or versus, said first, shown huge. ('Eighty million grains. One bottle.')",
    "you_did_this": "Second person, something the viewer did today, with a hidden twist. ('You flipped your charger twice today for nothing.')",
    "stakes_clock": "A life, a fortune or a deadline on the line, with a clock. ('Ninety days. That's all this rover was built for.')",
    "what_if": "A vivid, absurd 'what if' the viewer can picture instantly. ('Blow an ant up to one metre and watch it crumble.')",
    "secret_inside": "Promise the hidden thing inside an object they own, while the object is on screen. ('There's a tiny wobble weight in your phone.')",
}

BANNED_OPENERS = ("have you ever", "did you know", "ever wondered", "ever wonder", "in this video", "today we",
                  "today i", "let's", "lets ", "so,", "hey", "welcome", "what's up", "here's why", "here is why",
                  "this is how", "imagine if", "you won't believe", "wait for it")

SYSTEM = """You write the first two seconds of YouTube Shorts for "Curious Minute", an original 3D-animated
science and tech explainer channel. On Shorts the viewer decides to stay or swipe in about one second,
usually before they have heard a full sentence. A great opening:
- starts mid-thought with the most surprising part: no greeting, no setup, no "did you know", no question
  that sounds like a quiz;
- is 4-10 spoken words (under 2.5 seconds), concrete, and makes the viewer feel "wait, what?" or "no way";
- is about the exact object on screen; the first frame is already MOVING (cracking, spinning, falling,
  zooming, flipping), big and centred, readable on a phone without sound;
- shows 1-4 huge on-screen words that add to the line (a number, a contradiction) rather than repeat it;
- is TRUE and is paid off by the rest of the script. A hook the video doesn't pay off is a lie and kills
  the next video too. Sound crazy, never be false.
Our 3D kit can show: real-looking objects built from primitives, cutaways, exploding parts, camera push-ins,
flowing streams/arrows, counters, stylised people, labels. No real footage, no logos, no real people."""

JUDGE = """You are a bored person scrolling YouTube Shorts at 11pm with the sound on low. You've seen every
"did you know" and every "how X works". For each opening you get the first spoken line, the on-screen words
and a description of the first moving frame. You decide in one second whether your thumb stops.
Be harsh and specific. Prefer openings that are concrete, strange, about one thing you can see, and that
create a question you NEED answered. Penalise anything generic, slow, quiz-like, vague, or that gives the
answer away. Penalise any opening the rest of the script does not truthfully pay off."""


def _clean(line):
    return re.sub(r"\s+", " ", (line or "")).strip()


def check(line):
    """Hard rules for a spoken first line. Returns a list of problems (empty = fine)."""
    s = _clean(line)
    low = s.lower()
    probs = []
    n = len(s.split())
    if n < 3 or n > 14:
        probs.append(f"{n} words (want 4-10, max 14)")
    if low.startswith(BANNED_OPENERS):
        probs.append("starts with a stock opener")
    return probs


def _calibration(con, cfg):
    """Real evidence for the judge: openings of our own videos with how many viewers stayed, and pairs of
    titles from the same outside channel that did far better / far worse than that channel usually does
    (same audience, so the difference is the packaging). Shown to the judge only; never written to the playbook."""
    own = []
    for it in con.execute("SELECT i.id, i.script, i.title FROM items i WHERE i.youtube_id IS NOT NULL AND i.lang IS NULL "
                          "ORDER BY i.id DESC LIMIT 30"):
        try:
            sc = json.loads(it["script"] or "{}")
        except Exception:
            continue
        m = con.execute("SELECT views FROM metrics WHERE item_id=? ORDER BY checked_at DESC LIMIT 1", (it["id"],)).fetchone()
        rt = None
        try:
            rt = con.execute("SELECT views, engaged_views FROM retention WHERE item_id=? ORDER BY checked_at DESC LIMIT 1",
                             (it["id"],)).fetchone()
        except Exception:
            pass
        first = (sc.get("scenes") or [{}])[0].get("narration", "")
        if not first or not m:
            continue
        stayed = (f"{100 * rt['engaged_views'] / rt['views']:.0f}% stayed" if rt and rt["engaged_views"] and rt["views"] else "stayed: n/a")
        own.append(f"- \"{first}\" | {m['views']} views | {stayed} | style {(sc.get('hook') or {}).get('style', '?')}")
    pairs = []
    try:
        for ch, in con.execute("SELECT channel_id FROM refs WHERE kind!='long' GROUP BY channel_id HAVING COUNT(*)>=6 "
                               "ORDER BY MAX(views) DESC LIMIT 8"):
            rows = [dict(r) for r in con.execute("SELECT title, views FROM refs WHERE channel_id=? AND kind!='long' "
                                                 "ORDER BY views DESC", (ch,))]
            med = sorted(r["views"] for r in rows)[len(rows) // 2] or 1
            hi, lo = rows[0], rows[-1]
            if hi["views"] >= 3 * med and lo["views"] <= med:
                pairs.append(f"- same channel: WON ({hi['views'] / med:.0f}x its usual) \"{hi['title']}\" vs "
                             f"FLOPPED ({lo['views'] / med:.1f}x) \"{lo['title']}\"")
    except Exception:
        pass
    out = ""
    if own:
        out += "Our own openings so far (small sample: a few hundred views can be luck; use as a hint only):\n" + "\n".join(own[:12]) + "\n\n"
    if pairs:
        out += "Titles from the same channel that won vs flopped (the gap is the packaging):\n" + "\n".join(pairs[:6]) + "\n\n"
    return out


def _weights():
    """Hook styles our own numbers favour (written by the researcher); empty until there's evidence."""
    w = (learnings.load().get("hook_styles") or {})
    return {k: float(v) for k, v in w.items() if k in STYLES}


def tournament(con, cfg, item, script):
    """Replace the opening of `script` with the best of several candidates. Never raises: on any failure the
    writer's own opening stays. Returns the script."""
    hc = cfg.get("hooks") or {}
    if hc.get("enabled") is False or not script.get("scenes"):
        return script
    try:
        n = int(hc.get("candidates", 8))
        w = _weights()
        styles = "\n".join(f"- {k}: {v}" + (f" [our data: {w[k]:.1f}x]" if k in w else "") for k, v in STYLES.items())
        rest = [{"narration": s["narration"], "on_screen": s.get("on_screen")} for s in script["scenes"][1:]]
        prompt = f"""Video title: {script.get("title")}
Current opening (scene 1): {json.dumps(script["scenes"][0], ensure_ascii=False)}
The rest of the script (what the video actually pays off): {json.dumps(rest, ensure_ascii=False)}

Hook styles (use at least {min(n, 6)} different ones; styles marked with our data did that many times better for us):
{styles}

Write {n} alternative openings for scene 1. Each replaces scene 1 completely, so it must flow into scene 2
as written, keep the facts true, and be paid off by the rest of the script. If scene 1 carried a fact the
later scenes need, keep that fact in the narration after the hook (narration may be 2 short sentences: the
hook, then a bridge; the hook sentence is what counts).

JSON only: {{"candidates": [{{"style": "one of the style keys", "hook_line": "the first sentence, 4-10 words",
  "narration": "full scene 1 narration starting with hook_line", "on_screen": "1-4 huge words",
  "visual": "the first frame, already moving, using our 3D kit", "cover_hook": "2-4 words for the cover",
  "cover_accent": "one word of cover_hook"}}]}}"""
        cands = parse(llm.ask(prompt, cfg, model_key="writer", system=SYSTEM + learnings.block("hooks"),
                              con=con, item_id=item["id"])).get("candidates") or []
        orig = script["scenes"][0]
        cands = [c for c in cands if isinstance(c, dict) and c.get("hook_line") and c.get("narration")
                 and _clean(c["narration"]).lower().startswith(_clean(c["hook_line"]).lower()[:12])]
        cands = [c for c in cands if not check(c["hook_line"])]
        first = _clean(orig.get("narration", "")).split(". ")[0]
        cands.append({"style": (script.get("hook") or {}).get("style", "writer"), "hook_line": first,
                      "narration": orig.get("narration"), "on_screen": orig.get("on_screen"), "visual": orig.get("visual"),
                      "cover_hook": (script.get("cover") or {}).get("hook"), "cover_accent": (script.get("cover") or {}).get("accent"),
                      "_original": True})
        if len(cands) < 2:
            return script
        listing = "\n".join(f"{i}. line: \"{c['hook_line']}\" | on screen: \"{c.get('on_screen')}\" | first frame: {c.get('visual')}"
                            for i, c in enumerate(cands))
        jprompt = f"""{_calibration(con, cfg)}The video (for checking the payoff): title "{script.get('title')}"; the rest says:
{" ".join(s["narration"] for s in script["scenes"][1:])}

Openings:
{listing}

Score every opening 1-10 for "my thumb stops", and mark any that the video does not truthfully pay off.
JSON only: {{"scores": [{{"i": 0, "stop": 7, "pays_off": true, "why": "one short line"}}], "best": 0}}"""
        j = parse(llm.ask(jprompt, cfg, model_key="reviewer", system=JUDGE, con=con, item_id=item["id"]))
        scores = {s.get("i"): s for s in (j.get("scores") or []) if isinstance(s, dict)}
        ok = [i for i in range(len(cands)) if scores.get(i, {}).get("pays_off", True) is not False]
        if not ok:
            return script
        best = max(ok, key=lambda i: (scores.get(i, {}).get("stop") or 0, -i))
        orig_i = len(cands) - 1
        b, bs = cands[best], scores.get(best, {})
        script["hook"] = {"style": b.get("style"), "line": b["hook_line"], "stop": bs.get("stop"),
                          "why": bs.get("why"), "candidates": len(cands) - 1,
                          "beat_original": best != orig_i, "original_stop": scores.get(orig_i, {}).get("stop")}
        if best != orig_i:
            s0 = dict(orig)
            s0.update({"narration": _clean(b["narration"]), "on_screen": b.get("on_screen") or orig.get("on_screen"),
                       "visual": b.get("visual") or orig.get("visual")})
            s0.setdefault("tone", "dramatic")
            script["scenes"][0] = s0
            if b.get("cover_hook") and len(b["cover_hook"]) <= 22:
                script["cover"] = {"hook": b["cover_hook"], "accent": b.get("cover_accent")}
        db.log(con, item["id"], "hooks", f"opening: \"{b['hook_line']}\" ({b.get('style')}, stop {bs.get('stop')}/10"
               + (f", beat the writer's {script['hook']['original_stop']}/10)" if best != orig_i else ", the writer's own)"))
    except Exception as e:  # never lose a script over its hook
        db.log(con, item["id"], "hooks", f"hook tournament skipped: {str(e)[:200]}", level="warn")
    return script

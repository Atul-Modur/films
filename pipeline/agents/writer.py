"""Script writer: brief (or rewrite request) -> scene-by-scene script in the house style."""
import json
from .. import db, hooks, learnings, llm
from ..jsonout import parse

READY = True
SYSTEM = """You write scripts for an original animated explainer Shorts channel ("how things work").
House style:
- 40-60 seconds, 140-200 spoken words: the narrator talks almost nonstop at about 200 words a minute.
  If a sentence doesn't move the story forward, cut it. No filler, no "let's take a look". Vertical 9:16.
- Tell it as a STORY, not a lecture (stories beat pure explanations by 10-100x on Shorts). Six beats:
  1. Open on the most surprising thing (the object, the number, the moment), in the first second. No intro.
     The first sentence is 4-10 words and sounds a little crazy but is true ("Ice doesn't burst your pipes.").
     Never open with "Have you ever", "Did you know", "Ever wondered", "Let's", "Today" or a quiz question.
  2. Who or what is at stake, in one sentence.
  3. The problem: someone doubts it, laughs at it, or a rule makes it look impossible.
  4. The twist nobody sees coming.
  5. The answer (the mechanism) comes at the END as the reward, not at the start.
  6. Loop: the last sentence leads straight back into the first, so a rewatch feels seamless.
  Don't make two videos in one (a story, then a separate lesson): let the story do the explaining.
  A useful trick: ask the question, give a funny or absurd wrong answer, then the real one.
- The topic is something the viewer has seen, used or lived (a gadget, a sound, a rule, a habit), with a
  hidden reason behind it, a loophole someone found, or something ordinary that caused something huge.
  Avoid famous stories everyone already knows.
- The picture must tell the story on mute: every scene's visual shows the beat on its own, with the
  on-screen text carrying the key word.
- Title opens a curiosity gap and names the exact thing, in plain words. Patterns that work: "Why ...?",
  "The <thing> that <did something surprising>", "What if ...?", "What happens when ...?". A title that only
  names a topic ("The science of X", "How X works") is not allowed.
- Put one concrete, striking number or contrast in the video (and on the cover when it fits): "a trillion
  times brighter", "90 nm vs 22 nm", "68%".
- One idea, explained with a single clear mental model, in 5-8 scenes.
- Every scene has: narration, on-screen text (max 6 words, punchy), and a visual
  description using our animation kit: simple flat shapes, labeled diagrams, arrows,
  zoom-ins, cutaways, counters, before/after splits. Stylised figures are fine; no real people's
  likeness, logos or footage.
- Give every line a delivery tone so the voice performs it: hooks are usually curious or dramatic,
  explanations calm or matter-of-fact, reveals excited, payoffs playful. Vary it; never all the same.
- Accurate. If a fact is uncertain, leave it out. No clickbait the video doesn't pay off.
- Before you answer, ask: if this weren't our video, would I watch it to the end? If not, sharpen it.
- Cover hook: 2-4 words (max 18 characters) printed huge on the cover over the 3D object. It makes
  a viewer need the answer: the question itself, a surprising claim, or one big number/versus
  ("CON?", "ZIP x100?", "90nm vs 22nm", "No electronics. How?"). It must not repeat the title, must be paid off by the
  video, and has no emoji, no "you won't believe", no "!!!". Pick ONE word in it to highlight."""

def run_item(con, cfg, item):
    brief = json.loads(item["brief"])
    notes = item["review_notes"]
    rewrite = item["stage"] == "rewrite"
    meta_langs = (cfg.get("localize") or {}).get("title_languages") or []
    loc_shape = json.dumps({l: {"title": "...", "description": "..."} for l in meta_langs})
    prompt = f"""Brief:
{json.dumps(brief, indent=2)}
{"This is a REWRITE of a published video that underperformed. Diagnosis: " + notes if rewrite and notes else ""}
{"Reviewer feedback on the previous draft, fix all of it: " + notes if not rewrite and notes else ""}

Reply with JSON only:
{{"title": "under 60 chars, curiosity + clarity",
  "description": "2-3 sentences + 3 hashtags",
  "tags": ["..."],
  "cover": {{"hook": "2-4 words", "accent": "the one word of the hook to highlight"}},
  "beats": "one line naming the surprising open, the problem, the twist and the answer",
  "scenes": [{{"narration": "...", "on_screen": "...", "visual": "...", "seconds": 8,
              "tone": "one of: curious, excited, dramatic, calm, playful, matter-of-fact"}}],
  "sources": ["where each key fact can be verified"],
  "localizations": {loc_shape}}}
"localizations": the title and description translated naturally (not word for word) into each language,
same hashtags, for YouTube's translated titles."""
    timely = bool(brief.get("timely"))
    if timely:
        prompt = ("This topic depends on recent news. Before writing, search the web and check every fact you use "
                  "against reliable sources (put them in sources). Leave out anything you can't confirm.\n\n" + prompt)
    script = parse(llm.ask(prompt, cfg, model_key="writer", system=SYSTEM + learnings.block("writer", "covers"),
                           con=con, item_id=item["id"], web=timely))
    script["playbook_version"] = learnings.version()
    script = hooks.tournament(con, cfg, item, script)  # several openings, judged by a "scrolling viewer"; best wins
    script["localizations"] = {k: v for k, v in (script.get("localizations") or {}).items()
                               if k in meta_langs and isinstance(v, dict) and v.get("title")}
    words = sum(len(s["narration"].split()) for s in script["scenes"])
    db.update_item(con, item["id"], stage="script", title=script["title"], script=script, review_notes=None)
    db.log(con, item["id"], "writer", f"script written ({len(script['scenes'])} scenes, {words} words)")

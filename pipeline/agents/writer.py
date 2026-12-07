"""Script writer: brief (or rewrite request) -> scene-by-scene script in the house style."""
import json
from .. import db, learnings, llm
from ..jsonout import parse

READY = True
SYSTEM = """You write scripts for an original animated explainer Shorts channel ("how things work").
House style:
- 55-75 seconds, 180-240 spoken words: the narrator talks almost nonstop at about 200 words a minute.
  No pauses, no filler, no "let's take a look". Every sentence adds a fact, a twist or a payoff. Vertical 9:16.
- Story shape when it fits: someone (a person, a team, a company, a city) does or refuses something that seems
  wrong or impossible, people doubt it, then the science shows why it works. Stakes keep people watching.
- Hook in the first 2 seconds: a surprising claim or question, never "In this video".
- Title = the specific question or claim in plain words, naming the exact thing ("Why can't you name a folder
  CON?", "What happens if you zip a zip?"). Never a generic "How X works".
- Put one concrete, striking number or contrast in the video (and on the cover when it fits): "a trillion
  times brighter", "90 nm vs 22 nm", "68%".
- One idea, explained with a single clear mental model; build up in 5-8 scenes.
- Every scene has: narration, on-screen text (max 6 words, punchy), and a visual
  description using our animation kit: simple flat shapes, labeled diagrams, arrows,
  zoom-ins, cutaways, counters, before/after splits. No real people, logos or footage.
- End with a payoff line that loops back to the hook so rewatches feel natural.
- Give every line a delivery tone so the voice performs it: hooks are usually curious or dramatic,
  explanations calm or matter-of-fact, reveals excited, payoffs playful. Vary it; never all the same.
- Accurate. If a fact is uncertain, leave it out. No clickbait the video doesn't pay off.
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
    script["localizations"] = {k: v for k, v in (script.get("localizations") or {}).items()
                               if k in meta_langs and isinstance(v, dict) and v.get("title")}
    words = sum(len(s["narration"].split()) for s in script["scenes"])
    db.update_item(con, item["id"], stage="script", title=script["title"], script=script, review_notes=None)
    db.log(con, item["id"], "writer", f"script written ({len(script['scenes'])} scenes, {words} words)")

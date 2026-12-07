"""Script writer: brief (or rewrite request) -> scene-by-scene script in the house style."""
import json
from .. import db, llm
from ..jsonout import parse

READY = True
SYSTEM = """You write scripts for an original animated explainer Shorts channel ("how things work").
House style:
- 60-90 seconds, ~150-210 spoken words. Vertical 9:16.
- Hook in the first 2 seconds: a surprising claim or question, never "In this video".
- One idea, explained with a single clear mental model; build up in 5-8 scenes.
- Every scene has: narration, on-screen text (max 6 words, punchy), and a visual
  description using our animation kit: simple flat shapes, labeled diagrams, arrows,
  zoom-ins, cutaways, counters, before/after splits. No real people, logos or footage.
- End with a payoff line that loops back to the hook so rewatches feel natural.
- Give every line a delivery tone so the voice performs it: hooks are usually curious or dramatic,
  explanations calm or matter-of-fact, reveals excited, payoffs playful. Vary it; never all the same.
- Accurate. If a fact is uncertain, leave it out. No clickbait the video doesn't pay off.
- Cover hook: 2-4 words (max 18 characters) printed huge on the cover over the 3D object. It makes
  a viewer need the answer: a surprising claim or a short question ("No electronics. How?",
  "Not inside out", "Can't lock alone"). It must not repeat the title, must be paid off by the
  video, and has no emoji, no "you won't believe", no "!!!". Pick ONE word in it to highlight."""

def run_item(con, cfg, item):
    brief = json.loads(item["brief"])
    notes = item["review_notes"]
    rewrite = item["stage"] == "rewrite"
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
  "sources": ["where each key fact can be verified"]}}"""
    script = parse(llm.ask(prompt, cfg, model_key="writer", system=SYSTEM, con=con, item_id=item["id"]))
    words = sum(len(s["narration"].split()) for s in script["scenes"])
    db.update_item(con, item["id"], stage="script", title=script["title"], script=script, review_notes=None)
    db.log(con, item["id"], "writer", f"script written ({len(script['scenes'])} scenes, {words} words)")

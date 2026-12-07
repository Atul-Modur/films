---
title: Curious Minute visual style guide (v1, 2026-12-06)
for: the render/animation system, the writer (beat sheets) and the reviewer
frames: films-research/frames/*.jpg (contact sheets, timestamps under each frame)
---

# Curious Minute visual style guide

Studied 2026-12-06: Jared Owen, Branch Education (long + Shorts), Animagraffs, Learn Engineering,
Kurzgesagt, Got2Learn, two high-view 3D Shorts, and Atul's reference video (Grow With Kaz,
"Next-Level 3D Animation With Claude AI"). Frame sheets are in `frames/`. Learn the techniques;
never copy any channel's models, art, logos, title cards or colour schemes.

## The one rule: show the real thing, then open it

Every good explainer we studied puts the **actual object** on screen, recognisable at a glance,
then **opens it** (cut, x-ray, explode, zoom) so the viewer watches the mechanism move.

Our first videos did the opposite: a rectangle labelled "CYLINDER", a circle labelled "pin", a key
emoji and a fake progress bar (`frames/00-our-current-sample.jpg`). Jared Owen covers the same
topic with the lock itself, cut in half, pins and springs visible, and the key physically lifting
them (`frames/05-jared-owen-lock-beats.jpg`). That gap is the whole problem.

**Hard rule:** no shape may stand in for a physical part. If the narration names a part, the
model of that part (right shape, right proportions, right material) is on screen.

## 1. How to reveal the inside (pick one per beat)

| Technique | What it looks like | Seen in | Use when |
|---|---|---|---|
| Section cut | Object sliced in half on a plane; cut faces in a flat contrasting colour; moving parts stay whole | Jared Owen lock 0:58–1:40; Got2Learn toilet (a flat 2D section works too); Kaz flintlock | Anything with an enclosed mechanism (locks, toilets, valves, pens, engines) |
| X-ray / ghosted shell | Outer casing 10–20% opacity with faint edges; the active inner part solid and coloured | Animagraffs engine 0:08–1:20; Branch pencil short 0:06–0:40 | You need context of the outside while showing the inside |
| Exploded view | Parts slide apart along one axis, hold, then slide back together | Branch HDD 0:30–1:00, 1:45, 2:40 | Introducing "what is it made of" (3–6 parts) |
| Zoom chain | Real context, then the object, then one part, then the micro-scale; each scale a continuous push-in or a circular "lens" transition | Branch CPU short 0:00–0:40; Branch HDD callout box 2:00 and 4:30 | Things whose secret is tiny (chips, magnets, cells, fibres) |
| Isolate | Everything except one component fades away; that component floats, enlarged, with its label | Learn Engineering fridge 0:45–1:20 | One part does the key job (capillary tube, flapper valve, spring) |
| Flow | Glowing pulses or arrows travel along the real path: water cyan, heat red/orange, cold blue, power/electricity yellow | Drivetrain short 0:01–0:03; Animagraffs coolant 3:20; fridge hot/cold labels; Got2Learn coloured water | Anything that moves fluid, heat, force or current |

## 2. Camera

- **Open in context, then push in.** Branch pencil: desk, then the pencil, then x-ray (0:00–0:06).
  Kaz rotary: car on road, hood opens, push into engine. For a Short compress this to 1–2 s.
- **One move per beat**, eased in and out: slow dolly-in, or orbit of 15–30°. Never keep spinning.
- **Hold the camera still while the mechanism moves** so the eye can follow the motion (Jared Owen
  holds a locked side view for the whole key insertion, 1:28–1:40).
- Cut, don't fly, when the concept changes (Kaz uses a hard cut + new title per beat).
- 9:16 framing: the object fills the middle ~60% of the frame; beat title in the top 15%;
  captions around 65–75% height; nothing important in the bottom 15% (Shorts UI).

## 3. Motion tracks the narration, word by word

Jared Owen's lock is the model (`frames/05`):

| Narration | On screen at that moment |
|---|---|
| "This outside part is called the Case" | Arrow + "Case" label on the housing (0:43) |
| "The inside part is called the Plug" | Arrow moves to the plug, label "Plug" (0:47) |
| "several vertical shafts… a spring, driver pin and key pin" | Cutaway rotates in; pins and springs visible (0:58–1:08) |
| "the pins must line up with the shear line" | Pins rest at different heights; gap line visible (1:16) |
| "watch what happens when we insert the wrong key" | Wrong key slides in, pins stop at the wrong heights (1:28) |
| "When we insert the correct key… the plug turns" | Pins align, plug rotates (1:33–1:40) |

Rules for the pipeline:
1. Every **noun that names a part** gets that part highlighted (accent colour or glow) and/or
   labelled, starting within ±0.3 s of the word (use TTS word timestamps).
2. Every **verb** (pushes, lifts, opens, fills, spins) is that motion actually happening at that time.
3. Nothing is shown more than 0.5 s before it is said, and nothing important is left over after.
4. One beat = one idea = 2–5 s. A 60 s Short has 12–20 beats.
5. While a part is not being talked about it stays neutral (no colour, no label).

## 4. Labels and text

- Thin leader line or small arrow from the part to a 1–3 word label (Jared Owen, Branch, Kaz).
- Label appears when the part is named and leaves when the beat ends. **Max 3 labels on screen.**
- Label type: clean sans, medium weight, white with a dark halo; never inside boxes.
- Optional beat title at the top, 1–3 words ("The plug", "Wrong key", "Sparks") as Kaz does.
- Captions: small, lower-middle, 1 line, synced to speech (Branch CPU short). The visual carries
  the explanation; captions do not replace it. No giant kinetic word captions over a static picture.
- Units and numbers as small callouts on the object ("−20°C", "0.6 mm"), like the fridge video.

## 5. Colour and materials

- The object keeps **believable materials**: brass, steel, porcelain, plastic, rubber, wood.
  Soft studio lighting, contact shadow, neutral dark background (our navy `#0E1A2B` works).
- **One highlight colour** for "the part we are talking about": our accent `#FFC845`
  (Animagraffs uses one yellow the same way, engine 0:20–0:45).
- Semantic colours, consistent across every video: water/air `#5BC0EB`, hot/fire/pressure
  `#FF6B5B`, cold blue, electricity/power glow `#FFC845`.
- Cut faces of a section: flat muted colour (e.g. desaturated coral or light grey), so the cut reads.
- Don't flatten the object into blueprint lines. The blueprint grid can stay as background only.

## 6. The first 3 seconds

What the winners do:
- **Lock Short, 4.6M views** (`frames/12`): frame 0 is already the padlock in cutaway with the key
  going in. No title, no intro, 5 s, loops perfectly.
- **Branch CPU Short, 608K** (`frames/15`): frame 0 is a phone, caption "Inside every smartphone is a…",
  already zooming in by 0:01.
- **Drivetrain Short, 191K** (`frames/14`): whole drivetrain on screen, glow pulse runs engine to wheels at 0:01.
- **Kaz flintlock** (`frames/01`): object + 1-word title + spoken question at 0:00.

Rules:
1. Frame 0 shows the **real object**, large, centred. No logo, no title card, no black frame.
2. Something moves in the first 0.5 s (camera push, part moving, pulse).
3. The spoken hook is a question or surprising claim about the object on screen.
4. By 3–6 s the object is opened (cut, x-ray or exploded).
5. Optional on-screen title ≤ 5 words.

## 7. Pacing for a 60 s Short

| Time | Job |
|---|---|
| 0–3 s | Hook: real object in context + question |
| 3–8 s | Reveal: cut / x-ray / explode into the inside |
| 8–45 s | 3–5 mechanism beats, each: name part → highlight → it moves → result |
| 45–55 s | Whole cycle once at real speed, no labels (the satisfying replay) |
| 55–60 s | One-line payoff, end on a frame that matches frame 0 so the Short loops |

## 8. What to avoid

- Labelled rectangles, circles or emoji standing in for parts (our current sample).
- Fake UI (progress bars, "measuring…"), icons and charts in place of the mechanism.
- Visuals unrelated to the sentence being spoken.
- Everything moving at once; constant camera spin; more than 3 labels.
- Inaccurate models. Kaz's car "didn't look the way we wanted" until reference images were used:
  build every model from a written spec of real parts and proportions.
- SFX or music louder than the voice (Kaz had to turn effects down).
- Long intros, logo stings, "In this video…".
- Copying another channel's models, title cards, colour schemes or logos.

## 9. Applying it in our stack (Remotion + React Three Fiber, `render/src/kit3d`)

- **Section cut:** `material.clippingPlanes` on the shell (already enabled via
  `gl.localClippingEnabled`); draw a flat cap with a stencil or a plane mesh in the cut colour.
- **X-ray:** shell `transparent, opacity 0.12–0.2, depthWrite false` + `EdgesGeometry` lines at
  0.3 opacity; active part full opacity in accent.
- **Exploded view:** each part has `explodeDir` (vector) and the beat drives `offset = dir * ease(t)`.
- **Zoom chain:** camera dolly to the part, then crossfade/lens-wipe to a separate scene at the next scale.
- **Flow:** points or short glowing capsules moving along a `CatmullRomCurve3` that follows the
  real pipe/shaft; or a tube with an animated dash offset.
- **Labels:** HTML overlay positioned by projecting the part's 3D anchor to screen each frame
  (`kit3d/Label.tsx`), leader line to it.
- **Models from primitives with real proportions:** lathe (bowls, pins, bulbs), extrude (key
  profiles, levers), cylinders/boxes with bevels. Every topic gets a written *part spec* first.

### Writer output: a beat sheet the renderer can follow

```json
{
  "object": "pin tumbler lock",
  "parts": [{"id": "plug", "shape": "cylinder", "dims_mm": [12, 25], "material": "brass"}, "..."],
  "beats": [
    {"t": [0.0, 2.6], "say": "Why does only one key open your door?",
     "shot": "context", "camera": "push-in front", "reveal": null,
     "action": "key slides into keyway", "highlight": [], "labels": []},
    {"t": [2.6, 5.8], "say": "Cut the lock in half and you find five tiny stacks of pins.",
     "shot": "side", "camera": "hold", "reveal": "section-cut",
     "action": "cut plane sweeps across", "highlight": ["pins"], "labels": ["Pins"]}
  ]
}
```

### Reviewer checks (render one still at the middle of every beat)

1. Is the object recognisable to a stranger without the narration? (yes/no)
2. Is the part named in this beat visible and highlighted? (yes/no)
3. Does the motion in this beat match the verb in the sentence? (yes/no)
4. ≤ 3 labels, no stand-in shapes, no emoji, no fake UI? (yes/no)
5. First frame: real object, motion within 0.5 s?
Any "no" sends the beat back for a re-render.

## References

| # | Video | Channel | Why watch |
|---|---|---|---|
| R | [I Just Unlocked Next-Level 3D Animation With Claude AI](https://www.youtube.com/watch?v=_A89siSfFXY&t=562s) | Grow With Kaz | Atul's reference. Claude-built 3D Shorts: flintlock (5:01), rotary engine (9:31), alcohol/brain (10:50). Key advice: direct the camera per scene, upload reference images, review and iterate. |
| 1 | [How does a Pin Tumbler Lock work?](https://www.youtube.com/watch?v=smIdInCQ-kU) | Jared Owen | Best example of word-by-word narration sync and clean section cut. |
| 2 | [How do Hard Disk Drives Work?](https://www.youtube.com/watch?v=wtdnatmVdIg) | Branch Education | Exploded views, zoom chain, callout boxes. |
| 3 | [How a Car Engine Works](https://www.youtube.com/watch?v=ZQvfHyfgBtA) | Animagraffs | X-ray shell, single highlight colour, flow arrows. |
| 4 | [How does a Refrigerator work?](https://www.youtube.com/watch?v=7NwxMyqUyJw) | Learn Engineering (Sabin / Lesics) | Real context first, isolate a component, hot/cold callouts. |
| 5 | [The Immune System Explained I](https://www.youtube.com/watch?v=zQGOcOUBi6s) | Kurzgesagt | Flat 2D done right: simple characters, scale bars, one idea per shot. |
| 6 | [How a Toilet Works](https://www.youtube.com/watch?v=4Q_jpBo6MlE) | Got2Learn | Same topic as our first video: a flat 2D section of the real toilet with coloured water. |
| 7 | [How Lock Works (Short)](https://www.youtube.com/watch?v=_g5a1xYmyRY) | A.k invention | 4.6M views; object + mechanism from frame 0; 5 s loop. |
| 8 | [How do Mechanical Pencils Work? (Short)](https://www.youtube.com/watch?v=vpR8piWPdKo) | Branch Education | Context push-in, x-ray with coloured parts, labels. |
| 9 | [How Power Travels From Engine to Wheels (Short)](https://www.youtube.com/watch?v=NgsHt1g3kO0) | Inside Machines-TK | Glow pulse along the real power path. |
| 10 | [Zooming Into a CPU (Short)](https://www.youtube.com/watch?v=Bez-2cvYja0) | Branch Education | Zoom chain + small synced captions. |
| — | [How a Manual Transmission and Clutch Works](https://www.youtube.com/watch?v=o1ED4FQjDGk), [How Jet Engines Work](https://www.youtube.com/watch?v=L24Wf0VlTE0) | Animagraffs | Not captured; more x-ray examples. |

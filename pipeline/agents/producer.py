"""Producer: script -> local voiceover -> 3D scene built and self-checked by the director agent ->
independent visual QA on stills (with fix rounds) -> one full render. Output: output/<id>/video.mp4."""
import json, subprocess, time
from pathlib import Path
from .. import db, tts, studio, sync

READY = True
ROOT = Path(__file__).resolve().parent.parent.parent
RENDER = ROOT / "render"
FPS = 30

def caption_words(cfg):
    return int((cfg.get("render") or {}).get("caption_words", 1))

def caption_chunks(text, start_f, frames, words_per_chunk=3):
    words = text.split()
    chunks = [" ".join(words[i:i + words_per_chunk]) for i in range(0, len(words), words_per_chunk)]
    total = sum(len(c) for c in chunks) or 1
    out, t = [], start_f
    for c in chunks:  # time proportional to characters: close enough for 2-4 word captions
        d = max(4 if words_per_chunk == 1 else 6, round(frames * (len(c) + 2) / (total + 2 * len(chunks))))
        out.append({"text": c.upper(), "start": t, "end": min(start_f + frames, t + d)})
        t += d
    return out

def _render(cfg, props_path, out_dir, total, key):
    studio.write_registry(key)
    video = out_dir / "video.mp4"
    r = subprocess.run([studio.npx(), "remotion", "render", "src/index.ts", "Explainer", str(video), f"--props={props_path}",
                        "--log=error", f"--concurrency={(cfg.get('render') or {}).get('concurrency', 2)}", *studio.gl_args(cfg)],
                       cwd=RENDER, capture_output=True, text=True, timeout=5400)
    if r.returncode != 0 or not video.exists():
        raise RuntimeError(f"render failed: {(r.stderr or r.stdout)[-1500:]}")
    render_cover(cfg, props_path, out_dir)
    return video

def render_cover(cfg, props_path, out_dir):
    """cover.jpg (full size, sent to YouTube as the thumbnail), thumb.png and thumb_small.jpg (dashboard cards).
    The cover composition is the hero 3D frame plus the hook; without a cover it falls back to an early frame."""
    has_cover = bool((json.loads(Path(props_path).read_text(encoding="utf-8")).get("cover") or {}).get("hook"))
    comp, frame = ("Cover", 0) if has_cover else ("Explainer", 45)
    for name, scale, fmt, q in (("cover.jpg", 1, "jpeg", 90), ("thumb.png", 1, "png", 90), ("thumb_small.jpg", 0.2, "jpeg", 70)):
        subprocess.run([studio.npx(), "remotion", "still", "src/index.ts", comp, str(out_dir / name), f"--props={props_path}",
                        f"--frame={frame}", f"--scale={scale}", f"--image-format={fmt}", *([f"--jpeg-quality={q}"] if fmt == "jpeg" else []), "--log=error",
                        *studio.gl_args(cfg)], cwd=RENDER, capture_output=True, timeout=600)

def run_item(con, cfg, item):
    """Any failure sends the item back to 'script' to retry next run; after 3 failures it is parked."""
    try:
        _produce(con, cfg, item)
    except Exception as e:
        fails = con.execute("SELECT COUNT(*) FROM events WHERE item_id=? AND agent='producer' AND level='error'",
                            (item["id"],)).fetchone()[0] + 1
        db.log(con, item["id"], "producer", f"failed ({fails}/3): {str(e)[:600]}", level="error")
        db.update_item(con, item["id"], stage="parked" if fails >= 3 else "script")

def _produce(con, cfg, item):
    script = json.loads(item["script"])
    out_dir = ROOT / "output" / str(item["id"])
    out_dir.mkdir(parents=True, exist_ok=True)
    db.update_item(con, item["id"], stage="producing")
    key = f"v{item['id']}"

    # 1) voiceover per scene -> exact scene timings
    wavs = []
    voice_cfg = tts.for_item(cfg, item["id"])  # alternates narrators between videos
    vc = voice_cfg.get("voice", {})
    narrator = Path(vc.get("reference_wav") or "").stem.replace("_ref", "").title() if vc.get("engine") == "chatterbox" else vc.get("voice")
    db.log(con, item["id"], "producer", f"voice: recording {len(script['scenes'])} lines ({narrator or 'default'} voice)")
    t0 = time.time()
    for i, s in enumerate(script["scenes"]):
        sync.set_now("producer", item["id"], f"recording voice, line {i + 1} of {len(script['scenes'])}", step="voice")
        p = out_dir / f"scene{i}.wav"
        _, wpm, retakes = tts.synth_checked(s["narration"], p, voice_cfg, tone=s.get("tone"))
        if retakes:
            db.log(con, item["id"], "producer", f"voice line {i + 1} retaken {retakes}x (sounded cut off or garbled)", level="warn")
        wavs.append(p)
    pub = RENDER / "public" / str(item["id"])
    pub.mkdir(parents=True, exist_ok=True)
    spans = tts.concat(wavs, pub / "voice.wav", gap_s=(cfg.get("voice") or {}).get("gap_s", 0.08))
    secs = spans[-1][0] + spans[-1][1]
    words = sum(len(s["narration"].split()) for s in script["scenes"])
    db.log(con, item["id"], "producer", f"voice done: {secs:.0f}s of narration, {words / secs * 60:.0f} words/min, in {time.time() - t0:.0f}s")
    scenes, captions = [], []
    for i, (s, (st, d)) in enumerate(zip(script["scenes"], spans)):
        sf, fr = round(st * FPS), max(FPS, round(d * FPS))
        scenes.append({"index": i, "start": sf, "frames": fr, "onScreen": s["on_screen"], "elements": []})
        captions += caption_chunks(s["narration"], sf, fr, caption_words(cfg))
    total = scenes[-1]["start"] + scenes[-1]["frames"] + 15
    music_dir = RENDER / "public" / "music"
    music = next(iter(sorted(music_dir.glob("*.mp3"))), None) if music_dir.exists() else None
    props = {"fps": FPS, "totalFrames": total, "audio": f"{item['id']}/voice.wav", "video": key,
             "music": f"music/{music.name}" if music else None, "scenes": scenes, "captions": captions}
    props_path = out_dir / "props.json"
    props_path.write_text(json.dumps(props), encoding="utf-8")

    # 2) director agent builds the 3D scene and checks its own stills
    db.log(con, item["id"], "producer", "director agent building 3D scene")
    sync.set_now("producer", item["id"], "director is building the 3D scene", step="scene")
    studio.direct(cfg, con, item, script, props_path, key)

    # 3) independent visual QA on stills (cheap), fix rounds, then ONE full render of the approved scene
    rounds = (cfg.get("studio") or {}).get("qa_fix_rounds", 2)
    for attempt in range(rounds + 1):
        sync.set_now("producer", item["id"], "visual QA: checking every scene matches the narration", step="qa")
        report = studio.visual_check(cfg, con, item, script, props_path)
        scenes_r = report.get("scenes", [])
        for s in scenes_r:  # a scene passes at score 6+ (the reviewer prompt is calibrated to that)
            if s.get("score") is not None:
                s["pass"] = bool(s.get("pass")) or (s.get("score") or 0) >= 6
        bad = [s for s in scenes_r if not s.get("pass")]
        if bad and attempt == rounds:
            # last round: accept a few near-misses rather than throw away a good video (never a broken scene)
            allowed = max(1, len(scenes_r) // 6)
            if len(bad) <= allowed and all((s.get("score") or 0) >= 4 for s in bad):
                db.log(con, item["id"], "producer", "accepted with one near-miss: " + "; ".join(
                    f"scene {s['i']}: {s.get('problem', '')[:120]}" for s in bad), level="warn")
                report["accepted_near_miss"] = [s["i"] for s in bad]
                for s in scenes_r:
                    s["pass"] = True
                bad = []
        (out_dir / "visual_check.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        db.log(con, item["id"], "producer", f"visual QA: {len(scenes_r) - len(bad)}/{len(scenes_r)} scenes pass")
        (out_dir / "scene.tsx").write_text((studio.VIDEOS / f"{key}.tsx").read_text(encoding="utf-8"), encoding="utf-8")  # keep a copy
        if not bad:
            break
        if attempt < rounds:
            notes = "\n".join(f"- scene {s['i']} (score {s.get('score')}): {s.get('problem', '')} -> {s.get('fix', '')}" for s in bad)
            sync.set_now("producer", item["id"], f"director fixing {len(bad)} scene(s)", step="scene")
            studio.direct(cfg, con, item, script, props_path, key, notes=notes)
    if bad:
        db.update_item(con, item["id"], stage="parked",
                       review_notes="Visual QA failed: " + "; ".join(f"scene {s['i']}: {s.get('problem', '')}" for s in bad))
        db.log(con, item["id"], "producer", "parked: visuals still don't match the narration", level="warn")
        return
    # 4) designed cover: hero 3D frame (QA's pick) + the writer's hook, over the first 0.4 s. It is an overlay:
    #    the narration starts on frame 0 underneath it, so the hook is heard at once (a silent still made viewers
    #    swipe). Shorts take their cover from the video; the API thumbnail is also tried at upload.
    try:
        cover = studio.cover_spec(script, report, props)
        props["cover"] = cover
        total += studio.cover_hold(props)
        props["totalFrames"] = total
        props_path.write_text(json.dumps(props), encoding="utf-8")
        db.log(con, item["id"], "producer", f"cover: \"{cover['hook']}\" on scene {cover['scene']}")
    except Exception as e:  # never lose a finished video over its cover
        db.log(con, item["id"], "producer", f"cover skipped: {str(e)[:200]}", level="warn")
    sync.set_now("producer", item["id"], f"rendering the full video ({total} frames)", step="render")
    db.log(con, item["id"], "producer", f"rendering {total} frames")
    t0 = time.time()
    video = _render(cfg, props_path, out_dir, total, key)
    db.log(con, item["id"], "producer", f"render done in {(time.time() - t0) / 60:.1f} min")
    db.update_item(con, item["id"], stage="review", video_path=str(video))

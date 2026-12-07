"""Localizer: makes dubbed versions of our published videos in other languages.

For one (video, language) per run: Claude translates the narration, headlines, 3D labels, cover hook, title
and description; the same cloned narrator speaks it (Chatterbox Multilingual, Kokoro fallback); the director's
finished 3D scene is re-timed to the new voice (scenes are timed by fractions, so it follows automatically)
and rendered once. No director or QA pass, so it costs one short Claude call per version.

Which language goes next adapts: languages whose dubbed videos get more views get more of the slots.
Which video: the best-performing recent English video that doesn't have that language yet.
"""
import json, re, shutil, statistics, time
from pathlib import Path
from .. import db, llm, tts, studio, sync
from ..jsonout import parse
from . import producer

READY = True
ROOT = Path(__file__).resolve().parent.parent.parent
RENDER = ROOT / "render"
NAMES = {"es": "Spanish (Latin American)", "pt": "Portuguese (Brazilian)", "hi": "Hindi", "fr": "French",
         "it": "Italian", "de": "German", "ja": "Japanese"}

SYSTEM = """You translate scripts for dubbed versions of short animated explainer videos. Write the way a
native-speaking science presenter would SAY it (natural, warm, punchy), not a word-for-word translation.
Keep each narration line about the same length as the English (within 15%) so it fits the animation.
Write numbers and units as words where a narrator would say them. Keep facts exactly as they are.
Headlines (on_screen) max 6 words. Labels 1-3 words. Cover hook 2-4 words, and its accent is one word of it.
Hindi: Devanagari script, everyday Hindi (common English tech words are fine, as Indian presenters use them)."""

# user-visible strings in the director's scene file: <Label text="..."/>, text={'...'}, and {text|label|name|title: '...'}
_LIT = re.compile(r"""(\btext\s*=\s*\{?\s*|\b(?:text|label|name|title)\s*:\s*)(["'`])((?:(?!\2)[^\\\n]|\\.){1,60}?)\2""")

def _labels(tsx):
    out = []
    for m in _LIT.finditer(tsx):
        s = m.group(3)
        if "${" in s or not re.search(r"[A-Za-z]", s) or s in out:
            continue
        out.append(s)
    return out[:40]

def _swap_labels(tsx, mapping):
    """Replace label strings with translations, written as JSON string literals (valid JS, any quotes or script).
    A JSX attribute (text="...") becomes text={"..."} because JSX attribute strings can't hold escapes."""
    def rep(m):
        t = mapping.get(m.group(3))
        if not isinstance(t, str) or not t.strip():
            return m.group(0)
        lit = json.dumps(" ".join(t.split()))
        pre = m.group(1)
        if pre.rstrip().endswith("="):
            return f"{pre}{{{lit}}}"
        return f"{pre}{lit}"
    return _LIT.sub(rep, tsx)

def _lang_weights(con, langs):
    """Median views of each language's dubbed videos relative to all dubbed videos (1.0 until there's data)."""
    views = {}
    for r in con.execute("SELECT i.lang, MAX(m.views) v FROM items i JOIN metrics m ON m.item_id=i.id "
                         "WHERE i.lang IS NOT NULL GROUP BY i.id"):
        views.setdefault(r["lang"], []).append(r["v"] or 0)
    allv = [v for vs in views.values() for v in vs]
    if len(allv) < 6:
        return {l: 1.0 for l in langs}
    med = statistics.median(allv) or 1
    return {l: max(0.25, min(3.0, statistics.median(views[l]) / med)) if len(views.get(l, [])) >= 3 else 1.0 for l in langs}

def _pick(con, cfg):
    lc = cfg.get("localize") or {}
    langs = lc.get("languages") or []
    since = time.time() - float(lc.get("lookback_days", 21)) * 86400
    cands = []
    for it in con.execute("SELECT * FROM items WHERE lang IS NULL AND youtube_id IS NOT NULL AND published_at > ? "
                          "AND stage IN ('live','done') ORDER BY id DESC", (since,)):
        d = ROOT / "output" / str(it["id"])
        if not ((d / "scene.tsx").exists() and (d / "props.json").exists()):
            continue
        v = con.execute("SELECT MAX(views) FROM metrics WHERE item_id=?", (it["id"],)).fetchone()[0] or 0
        have = {r[0] for r in con.execute("SELECT lang FROM items WHERE parent_id=? AND lang IS NOT NULL", (it["id"],))}
        cands.append((v, it, have))
    if not cands:
        return None, None
    w = _lang_weights(con, langs)
    made = {l: con.execute("SELECT COUNT(*) FROM items WHERE lang=?", (l,)).fetchone()[0] for l in langs}
    for lang in sorted(langs, key=lambda l: (made[l] + 1) / w[l]):
        best = sorted([c for c in cands if lang not in c[2]], key=lambda c: (-c[0], -c[1]["id"]))
        if best:
            return best[0][1], lang
    return None, None

def run(con, cfg):
    lc = cfg.get("localize") or {}
    if not lc.get("enabled") or not lc.get("languages"):
        return
    waiting = con.execute("SELECT COUNT(*) FROM items WHERE lang IS NOT NULL AND stage='scheduled'").fetchone()[0]
    if waiting >= int(lc.get("max_backlog", 2)):
        return
    for _ in range(int(lc.get("per_run", 1))):
        orig, lang = _pick(con, cfg)
        if not orig:
            db.log(con, None, "localizer", "nothing to dub yet (needs a published video with its 3D scene)")
            return
        make(con, cfg, orig, lang)

def _translate(con, cfg, script, labels, lang, item_id):
    src = {"title": script["title"], "description": script.get("description", ""), "tags": script.get("tags", [])[:12],
           "cover": script.get("cover") or {}, "scenes": [{"narration": s["narration"], "on_screen": s["on_screen"]}
                                                          for s in script["scenes"]], "labels": labels}
    prompt = f"""Translate this Short into {NAMES.get(lang, lang)} for a dubbed version.

{json.dumps(src, ensure_ascii=False, indent=1)}

Reply with JSON only, same shape:
{{"title": "under 70 characters", "description": "2-3 sentences + 3 hashtags in {NAMES.get(lang, lang)}",
  "tags": ["..."], "cover": {{"hook": "...", "accent": "..."}},
  "scenes": [{{"narration": "...", "on_screen": "..."}}],   (exactly {len(script['scenes'])} scenes, same order)
  "labels": {{"<english label>": "<translation>"}}}}"""
    out = parse(llm.ask(prompt, cfg, model_key="translator" if "translator" in cfg["models"] else "writer",
                        system=SYSTEM, con=con, item_id=item_id))
    if len(out.get("scenes") or []) != len(script["scenes"]):
        raise RuntimeError(f"translation returned {len(out.get('scenes') or [])} scenes, expected {len(script['scenes'])}")
    return out

def _record(lscript, voice_cfg, lang, out_dir, iid, strict=False):
    if strict:
        voice_cfg = {**voice_cfg, "voice": {**voice_cfg["voice"], "fallback_kokoro": False}}
    wavs = []
    for i, s in enumerate(lscript["scenes"]):
        sync.set_now("localizer", iid, f"recording {lang} voice, line {i + 1} of {len(lscript['scenes'])}", step="voice")
        p = out_dir / f"scene{i}.wav"
        tts.synth_checked(s["narration"], p, voice_cfg, tone=s.get("tone"), lang=lang)
        wavs.append(p)
    return wavs

def make(con, cfg, orig, lang):
    src_dir = ROOT / "output" / str(orig["id"])
    script = json.loads(orig["script"])
    tsx = (src_dir / "scene.tsx").read_text(encoding="utf-8")
    oprops = json.loads((src_dir / "props.json").read_text(encoding="utf-8"))
    iid = db.create_item(con, stage="producing", parent_id=orig["id"], lang=lang,
                         title=f"[{lang}] {orig['title']}", brief=json.loads(orig["brief"] or "{}"))
    out_dir = ROOT / "output" / str(iid)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = f"v{iid}"
    try:
        sync.set_now("localizer", iid, f"translating #{orig['id']} into {NAMES.get(lang, lang)}", step="script")
        labels = _labels(tsx)
        tr = _translate(con, cfg, script, labels, lang, iid)
        lscript = {**script, "title": tr["title"], "description": tr.get("description", ""), "tags": tr.get("tags", []),
                   "cover": tr.get("cover") or script.get("cover"), "localizations": {},
                   "scenes": [{**s, "narration": t["narration"], "on_screen": t["on_screen"]}
                              for s, t in zip(script["scenes"], tr["scenes"])],
                   "lang": lang, "original_youtube_id": orig["youtube_id"]}
        db.update_item(con, iid, title=lscript["title"], script=lscript)

        # voice: same narrator as the original video, speaking the new language
        voice_cfg = tts.for_item(cfg, orig["id"])
        try:  # one voice for the whole video: if the cloned voice fails on any line, redo every line with Kokoro
            wavs = _record(lscript, voice_cfg, lang, out_dir, iid, strict=voice_cfg["voice"].get("engine") == "chatterbox")
            engine = voice_cfg["voice"].get("engine")
        except Exception as e:
            db.log(con, iid, "localizer", f"cloned {lang} voice failed, using Kokoro: {str(e)[:200]}", level="warn")
            voice_cfg = {**voice_cfg, "voice": {**voice_cfg["voice"], "engine": "kokoro"}}
            wavs, engine = _record(lscript, voice_cfg, lang, out_dir, iid), "kokoro"
        db.log(con, iid, "localizer", f"{lang} voice recorded ({engine})")
        pub = RENDER / "public" / str(iid)
        pub.mkdir(parents=True, exist_ok=True)
        spans = tts.concat(wavs, pub / "voice.wav", gap_s=(cfg.get("voice") or {}).get("gap_s", 0.08))
        fps = oprops.get("fps", producer.FPS)
        scenes, captions = [], []
        for i, (s, (st, d)) in enumerate(zip(lscript["scenes"], spans)):
            sf, fr = round(st * fps), max(fps, round(d * fps))
            scenes.append({"index": i, "start": sf, "frames": fr, "onScreen": s["on_screen"], "elements": []})
            captions += producer.caption_chunks(s["narration"], sf, fr, producer.caption_words(cfg))
        total = scenes[-1]["start"] + scenes[-1]["frames"] + 15
        props = {**oprops, "audio": f"{iid}/voice.wav", "video": key, "scenes": scenes, "captions": captions}
        oc = oprops.get("cover") or {}
        if oc.get("hook"):
            n = oc.get("scene") if isinstance(oc.get("scene"), int) and oc["scene"] < len(scenes) else len(scenes) // 2
            c = lscript.get("cover") or {}
            props["cover"] = {**oc, "hook": c.get("hook") or oc["hook"], "accent": c.get("accent"), "scene": n,
                              "frame": scenes[n]["start"] + int(scenes[n]["frames"] * 0.6)}
            total += props["cover"].get("hold", studio.COVER_HOLD)
        props["totalFrames"] = total
        secs = total / fps
        if secs > float((cfg.get("localize") or {}).get("max_seconds", 175)):
            raise RuntimeError(f"dubbed version is {secs:.0f}s, too long for a Short")
        props_path = out_dir / "props.json"
        props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        scene_file = studio.VIDEOS / f"{key}.tsx"
        scene_file.write_text(_swap_labels(tsx, tr.get("labels") or {}), encoding="utf-8")
        db.log(con, iid, "localizer", f"{lang} version of #{orig['id']}: {len(labels)} labels, {secs:.0f}s of narration")
        sync.set_now("localizer", iid, f"rendering the {lang} version ({total} frames)", step="render")
        t0 = time.time()
        try:
            video = producer._render(cfg, props_path, out_dir, total, key)
        except Exception as e:  # translated label text broke the scene file: render with the English labels
            db.log(con, iid, "localizer", f"render with translated labels failed, using English labels: {str(e)[:200]}", level="warn")
            scene_file.write_text(tsx, encoding="utf-8")
            video = producer._render(cfg, props_path, out_dir, total, key)
        (out_dir / "scene.tsx").write_text(scene_file.read_text(encoding="utf-8"), encoding="utf-8")
        shutil.copy2(src_dir / "visual_check.json", out_dir / "visual_check.json") if (src_dir / "visual_check.json").exists() else None
        db.update_item(con, iid, stage="scheduled", video_path=str(video))
        db.log(con, iid, "localizer", f"{lang} version rendered in {(time.time() - t0) / 60:.1f} min, queued for upload")
    except Exception as e:
        db.update_item(con, iid, stage="failed", review_notes=str(e)[:500])
        db.log(con, iid, "localizer", f"{lang} version of #{orig['id']} failed: {str(e)[:500]}", level="error")

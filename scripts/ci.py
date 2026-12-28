"""Helpers for the GitHub Actions run (.github/workflows/pipeline.yml). Not used on the laptop.

  python scripts/ci.py prepare   # before a run: write secrets to files, adjust config for the cloud, fix stale items
  python scripts/ci.py prune     # after a run: drop big files of videos that are already uploaded
"""
import os, shutil, sqlite3, sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent

def prepare():
    tok = os.getenv("YOUTUBE_TOKEN_JSON", "").strip()
    if tok:
        (ROOT / "token.json").write_text(tok, encoding="utf-8")
    else:
        print("::warning::YOUTUBE_TOKEN_JSON secret is empty, so uploads and stats are off")
    tok2 = os.getenv("YOUTUBE_TOKEN_CLIPS_JSON", "").strip()
    if tok2:  # the second (clips) channel's own YouTube sign-in
        (ROOT / "token_clips.json").write_text(tok2, encoding="utf-8")
    tok3 = os.getenv("GMAIL_TOKEN_JSON", "").strip()
    if tok3:  # read-only inbox: the +tiktok reference emails (pipeline/clips/refs.py)
        (ROOT / "token_gmail.json").write_text(tok3, encoding="utf-8")
    if not os.getenv("CLAUDE_CODE_OAUTH_TOKEN"):
        print("::warning::CLAUDE_CODE_OAUTH_TOKEN secret is empty, so no new videos can be made")

    cfg_path = ROOT / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    r = cfg.setdefault("render", {})
    r["gl"] = os.getenv("FILMS_RENDER_GL", "swangle")      # no GPU on GitHub's machines: software 3D
    r["concurrency"] = int(os.getenv("FILMS_RENDER_CONCURRENCY", os.cpu_count() or 2))
    r["browser_executable"] = None
    v = cfg.setdefault("voice", {})
    # Same voice as config.yaml (FILMS_VOICE_ENGINE overrides). Chatterbox runs on CPU here, with Kokoro as fallback.
    engine = os.getenv("FILMS_VOICE_ENGINE") or v.get("engine", "kokoro")
    clips = [r["reference_wav"] for r in v.get("rotate") or [] if r.get("reference_wav")] + \
            ([v["reference_wav"]] if v.get("reference_wav") else [])
    missing = [c for c in clips if not (ROOT / c).exists()]
    if engine == "chatterbox" and missing:
        print(f"::warning::voice clip {missing[0]} isn't unlocked (VOICE_KEY secret missing?), so using Kokoro")
        engine = "kokoro"
    v["engine"] = engine
    v["fallback_kokoro"] = True
    v["fallback_windows_voice"] = False
    if os.getenv("GITHUB_ENV"):
        with open(os.environ["GITHUB_ENV"], "a") as f:
            f.write(f"VOICE_ENGINE={engine}\n")
    print(f"voice engine: {engine}")
    cfg.setdefault("llm", {})["method"] = "sdk"
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")

    db = ROOT / "data" / "pipeline.db"
    (ROOT / "data" / "runner.lock").unlink(missing_ok=True)
    if db.exists():
        con = sqlite3.connect(db)
        # Only one cloud run happens at a time, so anything still "producing" was cut off last time.
        n = con.execute("UPDATE items SET stage='script' WHERE stage='producing'").rowcount
        con.commit()
        if n:
            print(f"reset {n} interrupted video(s) back to 'script'")
        ap = os.getenv("FILMS_APPROVE", "").strip().lstrip("#")
        if ap.isdigit():  # Atul approved a parked/in-review video by hand: queue it for the next upload slot
            n = con.execute("UPDATE items SET stage='scheduled', updated_at=strftime('%s','now') "
                            "WHERE id=? AND (stage IN ('parked','review') OR (stage IN ('brief','script') AND ?))",
                            (int(ap), (ROOT / "output" / ap / "video.mp4").exists())).rowcount
            if n:
                con.execute("INSERT INTO events VALUES (?, strftime('%s','now'), 'owner', 'info', "
                            "'approved by hand: queued for the next upload slot')", (int(ap),))
            con.commit()
            print(f"approved video #{ap}" if n else f"::warning::video #{ap} isn't parked, in review, or rendered")

def prune():
    """Keep thumbnails and props for the dashboard; delete video/audio of uploaded or finished items."""
    db, out = ROOT / "data" / "pipeline.db", ROOT / "output"
    (ROOT / "data" / "runner.lock").unlink(missing_ok=True)
    now = ROOT / "data" / "now.json"
    if now.exists():  # the run was cut off mid-step: clear "now making" on the dashboard
        now.unlink()
        try:
            sys.path.insert(0, str(ROOT))
            from pipeline import config, sync  # noqa: F401  (config loads .env)
            sync.push()
        except Exception:
            pass
    _prune_clips(out)
    if not (db.exists() and out.exists()):
        return
    con = sqlite3.connect(db)
    for d in out.iterdir():  # keep the director's 3D scene with its video, for re-renders and debugging
        tsx = ROOT / "render" / "src" / "videos" / f"v{d.name}.tsx"
        if d.is_dir() and tsx.exists():
            shutil.copy2(tsx, d / "scene.tsx")
    finished = {str(i) for (i,) in con.execute("SELECT id FROM items WHERE stage IN ('live','done','failed')")}
    known = {str(i) for (i,) in con.execute("SELECT id FROM items")}
    for d in out.iterdir():
        if not d.is_dir() or d.name == "clips":  # output/clips/ belongs to the second channel (_prune_clips)
            continue
        if d.name not in known:
            shutil.rmtree(d)
            continue
        if d.name in finished:
            for f in d.iterdir():
                if f.suffix in (".mp4", ".wav"):
                    f.unlink()

def _prune_clips(out):
    """Clips channel: keep thumb + small files; drop the video once it's posted, failed or skipped."""
    cdb, cout = ROOT / "data" / "clips.db", out / "clips"
    shutil.rmtree(ROOT / "media", ignore_errors=True)  # downloaded source footage: fetched again when needed
    if not (cdb.exists() and cout.exists()):
        return
    con = sqlite3.connect(cdb)
    stage = dict(con.execute("SELECT CAST(id AS TEXT), stage FROM items"))
    for d in cout.iterdir():
        if not d.is_dir():
            continue
        if d.name not in stage:
            shutil.rmtree(d)
        elif stage[d.name] in ("live", "failed", "skipped"):
            for f in d.iterdir():
                if f.suffix in (".mp4", ".wav"):
                    f.unlink()

def previews():
    """Send a small (360p) copy of each newly made video to the dashboard so it can be watched there."""
    import subprocess, urllib.request
    url, token = os.getenv("WEB_SYNC_URL"), os.getenv("SYNC_TOKEN")
    out = ROOT / "output"
    if not (url and token and out.exists()):
        return
    sent = 0
    clips = sorted((out / "clips").iterdir()) if (out / "clips").is_dir() else []
    for d in sorted(out.iterdir()) + clips:
        video, mark, prev = d / "video.mp4", d / "preview_sent", d / "preview.mp4"
        if not video.exists() or mark.exists():
            continue
        pid = ("c" if d.parent.name == "clips" else "") + d.name   # c12 = clips channel video 12
        try:
            for scale, crf in ((360, 32), (300, 36), (240, 40)):
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", f"scale={scale}:-2",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-c:a", "aac", "-b:a", "64k",
                                "-movflags", "+faststart", str(prev)], check=True, timeout=600)
                if prev.stat().st_size < 3_800_000:
                    break
            req = urllib.request.Request(f"{url.rstrip('/')}/api/preview?id={pid}", data=prev.read_bytes(), method="POST",
                                         headers={"Content-Type": "video/mp4", "Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                if r.status == 200:
                    mark.touch()
                    sent += 1
        except Exception as e:
            print(f"::warning::preview upload failed ({type(e).__name__})")  # no details: this log is public
        finally:
            prev.unlink(missing_ok=True)
    print(f"previews sent: {sent}")
    if sent:
        try:
            sys.path.insert(0, str(ROOT))
            from pipeline import config, sync  # noqa: F401
            sync.push()
        except Exception:
            pass

if __name__ == "__main__":
    {"prepare": prepare, "prune": prune, "previews": previews}[sys.argv[1]]()

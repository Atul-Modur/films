"""The clips channel's run.  python -m pipeline.clips.runner make   (make videos, then post/stats)
                           python -m pipeline.clips.runner light  (post a ready video if a slot is due, stats)
Independent of Curious Minute: own config (clips.yaml), database (data/clips.db), YouTube sign-in
(token_clips.json) and upload slots. It only shares the Claude plan and the dashboard."""
import json, os, random, sys, time, traceback
from datetime import datetime
from pathlib import Path
from . import config as cconfig, db as cdb, sources

ROOT = Path(__file__).resolve().parent.parent.parent
NOW = ROOT / "data" / "clips_now.json"
TOKEN = ROOT / "token_clips.json"

def set_now(text=None, item_id=None):
    try:
        if text is None:
            NOW.unlink(missing_ok=True)
        else:
            NOW.parent.mkdir(parents=True, exist_ok=True)
            NOW.write_text(json.dumps({"text": text, "item_id": item_id, "since": time.time()}))
        from .. import sync
        sync.soon()
    except Exception:
        pass

# ---------------- make ----------------

def make_one(con, cfg):
    ok, bad = sources.allowed(cfg)
    for sid, pr in bad.items():
        cdb.log(con, None, "allowlist", f"source '{sid}' not used: {'; '.join(pr)}", "warn")
    from . import stock
    mix = {k: float(v) for k, v in (cfg.get("mix") or {"story": 1}).items()}
    if not ok:
        mix.pop("clip", None)              # clips need allowlisted footage
    if not stock.available(cfg):
        mix.pop("meme", None)              # memes need stock footage
        mix.pop("edit", None)
    from . import gameplay
    if not gameplay.available():
        mix.pop("game", None)              # gameplay skits need minetest + Xvfb on the machine
        mix.pop("lore", None)
    if not mix or sum(mix.values()) <= 0:
        mix = {"story": 1}
    kind = random.choices(list(mix), weights=list(mix.values()))[0]
    want = (os.getenv("FILMS_CLIPS_KIND") or "").strip().lower()
    if want.startswith("meme:"):  # e.g. meme:split / meme:nostalgic / meme:aesthetic
        os.environ["FILMS_MEME_MOOD"] = want.split(":", 1)[1]
        want = "meme"
    if want.startswith("game:"):  # e.g. game:little_bro_tnt / game:free_diamonds / game:tnt_tower
        os.environ["FILMS_GAME_TEMPLATE"] = want.split(":", 1)[1]
        want = "game"
    if want.startswith("campaign:"):  # e.g. campaign:speed_expedia or campaign:speed_expedia:2 (clips from a campaign's raw file)
        from . import campaign
        parts = want.split(":")
        campaign.run(con, cfg, parts[1], n=int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None,
                     set_now=set_now, redo="redo" in parts)
        os.environ["FILMS_CLIPS_KIND"] = "done"  # one campaign batch per run, however many makes were asked for
        return
    if want == "done":
        return
    if want in ("meme", "story", "clip", "edit", "game", "lore"):  # manual runs: make this kind
        kind = want
    item_id = cdb.create(con, kind, stage="planned")
    try:
        if kind == "meme":
            from . import meme
            set_now("picking a clip and writing the meme", item_id)
            p = meme.plan(con, cfg, item_id)
            if not p:
                cdb.update(con, item_id, stage="skipped", notes="no stock clips found")
                return
            cdb.update(con, item_id, title=p.get("title"), plan=p, stage="rendering",
                       source={"source_id": "stock", "role": "clip", "stock": [{k: p["clip"].get(k) for k in
                               ("id", "author", "page", "provider", "license")}],
                               "permission": {"type": "stock_license", "proof": p["clip"].get("license")}})
            cdb.log(con, item_id, "writer", f"meme: {p.get('caption', '')[:120]!r} over {p['clip'].get('desc', '')[:60]!r}")
            set_now("editing the meme (caption bar, music, punchline)", item_id)
            item = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
            return _finish(con, item_id, meme.make(con, cfg, item))
        if kind == "lore":
            from . import lore
            set_now("writing an INCIDENT lore story", item_id)
            p = lore.write(con, cfg, item_id)
            cdb.update(con, item_id, title=p.get("title"), plan=p, stage="rendering")
            cdb.log(con, item_id, "writer", f"lore: {p.get('title')!r}, {len(p['lines'])} lines, shots "
                    f"{[l['shot'] for l in p['lines']]}")
            set_now("narrating, recording the shots, editing", item_id)
            item = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
            return _finish(con, item_id, lore.make(con, cfg, item))
        if kind == "game":
            from . import game
            set_now("writing a gameplay skit", item_id)
            p = game.plan(con, cfg, item_id)
            cdb.update(con, item_id, title=p.get("title"), plan=p, stage="rendering")
            cdb.log(con, item_id, "writer", f"skit {p['template']}: {json.dumps(p.get('captions'))[:200]}")
            set_now("recording the gameplay and editing it", item_id)
            item = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
            return _finish(con, item_id, game.make(con, cfg, item))
        if kind == "edit":
            from . import beatedit
            set_now("planning a phonk edit", item_id)
            p = beatedit.plan(con, cfg, item_id)
            if not p:
                cdb.update(con, item_id, stage="skipped", notes="no edit plan")
                return
            cdb.update(con, item_id, title=p.get("title"), plan=p, stage="rendering")
            cdb.log(con, item_id, "writer", f"phonk edit: {p.get('theme', '')[:80]!r} / {p.get('text', '')!r}")
            set_now("cutting the edit on the beat", item_id)
            item = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
            out, src = beatedit.make(con, cfg, item)
            if not out:
                cdb.update(con, item_id, stage="skipped", notes="not enough stock clips for the theme")
                return
            cdb.update(con, item_id, source=src)
            return _finish(con, item_id, out)
        if kind == "clip":
            from . import editor
            set_now("finding a funny moment in allowed footage", item_id)
            got = editor.plan(con, cfg, item_id)
            if not got:  # nothing worth posting in that footage: make a story instead
                cdb.update(con, item_id, stage="skipped", notes="no good moment found")
                item_id, kind = cdb.create(con, "story", stage="planned"), "story"
            else:
                p, info, path = got
                cdb.update(con, item_id, title=p.get("title"), plan=p, source=info, stage="rendering")
                cdb.log(con, item_id, "editor", f"picked a moment from {info['creator']}: {p.get('why', '')[:160]}")
                set_now("editing the clip (zooms, memes, sounds, captions)", item_id)
                item = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
                out = editor.make(con, cfg, item, path)
                con.execute("INSERT INTO used VALUES (?,?,?,?,?,?)",
                            (info["source_id"], info["file"], info["start"], info["end"], item_id, time.time()))
                con.commit()
                return _finish(con, item_id, out)
        from . import story
        if not (sources.for_story(cfg) or stock.available(cfg)):
            cdb.update(con, item_id, stage="skipped", notes="no background footage")
            cdb.log(con, item_id, "maker", "no story made: no background footage yet (add PEXELS_API_KEY or our own gameplay)", "warn")
            return
        set_now("writing a story", item_id)
        s = story.write(con, cfg, item_id)
        cdb.update(con, item_id, title=s.get("title"), plan=s, stage="rendering")
        cdb.log(con, item_id, "writer", f"wrote a {s.get('kind', '?')} story ({len(' '.join(s['lines']).split())} words)")
        set_now("narrating and editing the story", item_id)
        item = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        out, info, _ = story.make(con, cfg, item)
        if info:
            cdb.update(con, item_id, source=info)
        return _finish(con, item_id, out)
    except Exception:
        cdb.update(con, item_id, stage="failed")
        cdb.log(con, item_id, "maker", traceback.format_exc()[-1500:], "error")

def _finish(con, item_id, out):
    from .moments import duration
    d, w, h, a = duration(out)
    if not (4 <= d <= 180 and (w, h) == (1080, 1920) and a):
        cdb.update(con, item_id, stage="failed")
        cdb.log(con, item_id, "check", f"render looks wrong ({d:.0f}s, {w}x{h}, audio={a})", "error")
        return
    cdb.update(con, item_id, stage="ready")
    cdb.log(con, item_id, "maker", f"ready to post ({d:.0f}s)")

# ---------------- publish ----------------

def _slot_open(con, cfg):
    p = cfg.get("publish") or {}
    if p.get("paused"):
        return False
    now = datetime.now()
    slots = sorted(p.get("hours", [11, 15, 19]))[: int(p.get("uploads_per_day", 3))]
    due = len(slots) if os.getenv("FILMS_POST_NOW") == "1" else sum(1 for h in slots if now.hour >= h)
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    done = con.execute("SELECT COUNT(*) FROM items WHERE published_at >= ?", (day0,)).fetchone()[0]
    last = con.execute("SELECT MAX(published_at) FROM items").fetchone()[0] or 0
    return done < due and time.time() - last > 1800

def _description(item):
    p, src = json.loads(item["plan"] or "{}"), json.loads(item["source"] or "null") or {}
    d = (p.get("description") or "").strip()
    perm = src.get("permission") or {}
    if item["kind"] == "story":
        note = {"fiction": "This is a fictional story.", "legend": "This is an internet legend, not confirmed fact."}.get(p.get("kind"))
        if note:
            d += "\n\n" + note
        if p.get("kind") == "true" and p.get("sources"):
            d += "\n\nSources: " + " | ".join(str(x) for x in p["sources"][:4])
    if p.get("pdf") and src.get("stock"):  # guide template: the Credit line names the real author + licence
        c0 = src["stock"][0]
        line = f"Credit: {c0.get('author') or 'unknown'} ({c0.get('provider') or c0.get('license') or ''})".replace(" ()", "")
        if c0.get("page"):
            line += f" {c0['page']}"
        import re as _re
        d = _re.sub(r"(?im)^credit:.*$", line, d) if _re.search(r"(?im)^credit:", d) else d + "\n\n" + line
    elif src.get("stock"):  # free stock footage: credit the creators anyway
        names = ", ".join(sorted({f"{c['author']} ({c['provider']})" for c in src["stock"] if c.get("author")}))[:400]
        if names:
            d += f"\n\nBackground footage: {names}"
    elif src.get("credit") and perm.get("type") != "own":
        what = "Clip" if src.get("role") == "clip" else "Gameplay"
        how = {"clipping_program": "via their clipping program", "written": "with permission"}.get(perm.get("type"), "")
        d += f"\n\n{what}: {src['credit']} ({how})".replace(" ()", "")
        if src.get("page"):
            d += f" {src['page']}"
    if src.get("license_note"):  # our own recorded gameplay (CC BY-SA game media)
        d += "\n\n" + src["license_note"]
    m = src.get("music") or {}
    if m.get("title"):
        d += f"\n\nMusic: {m['title']} by {m.get('artist') or 'unknown'} ({m.get('source') or ''}, {m.get('license') or ''})".replace(" (, )", "")
        if m.get("page"):
            d += f" {m['page']}"
    if "#shorts" not in d.lower():
        d += "\n\n#shorts"
    return d[:4900]

def _right_channel(con, cfg, yt):
    """Refuse to upload unless the clips sign-in is this channel (never Curious Minute's)."""
    me = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    want = (cfg.get("channel") or {}).get("youtube_channel_id")
    main_id = None
    if (ROOT / "token.json").exists():
        from googleapiclient.discovery import build
        from .. import auth
        try:
            main = build("youtube", "v3", credentials=auth.credentials(), cache_discovery=False)
            main_id = main.channels().list(part="id", mine=True).execute()["items"][0]["id"]
        except Exception:
            main_id = None
    ok = me["id"] != main_id and (me["id"] == want if want else
                                   me["snippet"]["title"].strip().lower() == str((cfg.get("channel") or {}).get("name", "")).strip().lower())
    if not ok:
        cdb.log(con, None, "publisher", f"NOT uploading: the clips sign-in is the channel '{me['snippet']['title']}', "
                "not this one. Sign in again with python -m pipeline.auth clips and pick the right channel.", "error")
    return ok

def _forced():
    """FILMS_CLIPS_POST=<id> (workflow input clips_post): Atul approved this one video, so it posts now even
    while uploads are paused. Only that item; nothing else is posted on that run."""
    v = (os.getenv("FILMS_CLIPS_POST") or "").strip().lower().lstrip("c#")
    return int(v) if v.isdigit() else None

def publish(con, cfg):
    forced = _forced()
    if forced is not None:
        ready = [r for r in cdb.items_in(con, "ready") if r["id"] == forced]
        if not ready:
            cdb.log(con, forced, "publisher", f"asked to post #{forced} but it is not ready to post", "warn")
            return
        if not TOKEN.exists():
            return
    else:
        ready = cdb.items_in(con, "ready")
        if not ready or not TOKEN.exists() or not _slot_open(con, cfg):
            return
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from .. import auth
    item = ready[0]
    video = cdb.OUT / str(item["id"]) / "video.mp4"
    if not video.exists():
        cdb.update(con, item["id"], stage="failed")
        cdb.log(con, item["id"], "publisher", "video file missing", "error")
        return
    set_now("uploading to YouTube", item["id"])
    pub = cfg.get("publish") or {}
    p = json.loads(item["plan"] or "{}")
    yt = build("youtube", "v3", credentials=auth.credentials(channel="clips"), cache_discovery=False)
    if not _right_channel(con, cfg, yt):
        return
    body = {"snippet": {"title": (item["title"] or "wait for it")[:100], "description": _description(item),
                        "tags": (p.get("tags") or [])[:15], "categoryId": str(pub.get("category_id", "20")),
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            # stories are narrated by an AI voice; clips are real footage with edits (no synthetic realism)
            "status": {"privacyStatus": pub.get("privacy", "public"), "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": item["kind"] == "story"}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    actual = (resp.get("status") or {}).get("privacyStatus") or pub.get("privacy", "public")
    cdb.update(con, item["id"], stage="live", youtube_id=resp["id"], privacy=actual, published_at=time.time())
    cdb.log(con, item["id"], "publisher", f"uploaded as {actual}: https://youtube.com/shorts/{resp['id']}")

# ---------------- stats ----------------

def monitor(con, cfg):
    if not TOKEN.exists():
        return
    rows = con.execute("SELECT i.id, i.youtube_id, i.published_at, MAX(m.checked_at) last FROM items i "
                       "LEFT JOIN metrics m ON m.item_id=i.id WHERE i.stage='live' GROUP BY i.id").fetchall()
    due = [r for r in rows if r["youtube_id"] and time.time() - r["published_at"] < 14 * 86400
           and time.time() - (r["last"] or 0) > 6 * 3600]
    if not due:
        return
    from googleapiclient.discovery import build
    from .. import auth
    yt = build("youtube", "v3", credentials=auth.credentials(channel="clips"), cache_discovery=False)
    for i in range(0, len(due), 50):
        part = due[i:i + 50]
        res = yt.videos().list(id=",".join(r["youtube_id"] for r in part), part="statistics,status").execute()
        by = {v["id"]: v for v in res.get("items", [])}
        for r in part:
            v = by.get(r["youtube_id"])
            if not v:
                continue
            st = v.get("statistics", {})
            con.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?)",
                        (r["id"], time.time(), (time.time() - r["published_at"]) / 3600, int(st.get("viewCount", 0)),
                         int(st.get("likeCount", 0) or 0), int(st.get("commentCount", 0) or 0)))
            cdb.update(con, r["id"], privacy=v["status"]["privacyStatus"])
    con.commit()

# ---------------- run ----------------

def main(mode="light"):
    from .. import config as _env  # noqa: F401  (loads .env on the laptop)
    cfg = cconfig.load()
    con = cdb.connect()
    con.execute("UPDATE items SET stage='failed' WHERE stage IN ('planned','rendering')")  # cut off last time
    # Atul (2026-12-08): stories over the generated background must never be posted
    con.execute("UPDATE items SET stage='skipped', notes='generated background: not posted' "
                "WHERE stage='ready' AND kind='story' AND (source IS NULL OR source='null')")
    con.commit()
    try:  # Atul's emailed TikTok/Shorts references -> data/clips_taste.md (read by every prompt)
        from . import refs
        if refs.fetch(con, cfg):
            cfg = cconfig.load()
    except Exception:
        cdb.log(con, None, "refs", traceback.format_exc()[-1500:], "error")
    steps = [("publisher", publish), ("monitor", monitor)]
    if mode == "make" and (_forced() is None or os.getenv("FILMS_CLIPS_KIND")):  # post-only unless a kind is asked for too
        backlog = len(cdb.items_in(con, "ready"))
        n = max(0, min(int(cfg.get("per_run", 1)), int(cfg.get("max_backlog", 4)) - backlog))
        if os.getenv("FILMS_CLIPS_KIND"):  # a manual sample run always makes one, backlog or not
            n = max(n, 1)
        kinds = [k.strip() for k in (os.getenv("FILMS_CLIPS_KIND") or "").split(",") if k.strip()]
        if len(kinds) > 1:  # a batch, e.g. "lore,lore,game:free_diamonds": one video per entry, in order
            def batch(c, k):
                for kind in kinds[:10]:
                    os.environ["FILMS_CLIPS_KIND"] = kind
                    os.environ.pop("FILMS_GAME_TEMPLATE", None); os.environ.pop("FILMS_MEME_MOOD", None)
                    make_one(c, k)
            steps = [("maker", batch)] + steps
        else:
            steps = [("maker", lambda c, k: [make_one(c, k) for _ in range(n)])] + steps
    for name, fn in steps:
        try:
            fn(con, cfg)
        except Exception:
            cdb.log(con, None, name, traceback.format_exc()[-1500:], "error")
    set_now()
    try:  # refresh the dashboard (both channels are in one snapshot)
        from .. import sync
        sync.push()
    except Exception:
        pass

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "light")

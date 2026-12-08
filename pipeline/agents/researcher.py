"""Style researcher: every few days, finds explainer Shorts and videos that are doing well right now,
studies their public metadata and thumbnails next to our own results, and rewrites the channel's
learned playbook (pipeline/learnings.py) that the scout, writer and director follow.

Iterative by design:
- each round's search queries come partly from the previous round (next_queries), so it keeps finding
  new channels doing similar work, and it revisits the strongest channels it found before (their latest uploads);
- each round judges the previous round's experiments against our own videos' numbers, grouped by the
  playbook version they were made under, and keeps, changes or drops rules accordingly.

YouTube terms: only public API metadata (titles, descriptions, durations, counts) and the public
thumbnail image, viewed in memory and never saved. Nothing is downloaded or reused. Other channels'
data lives in the refs table and is deleted after 30 days; the playbook keeps only general lessons
(no titles, channel names or numbers from other channels).
"""
import json, statistics, time, urllib.request
from datetime import datetime, timezone
from .. import db, learnings, strategy, youtube
from ..jsonout import parse

READY = True

DEFAULT_QUERIES = ["how it works 3d animation", "how does it work shorts", "engineering explained 3d",
                   "what's inside shorts", "science explained animation"]

SYSTEM = """You are the head of research for "Curious Minute", a faceless YouTube Shorts channel of original
60-90 second 3D "how things work" explainers (Remotion + three.js scenes built by an AI director, cloned
narrator voice, burned-in captions, a designed cover frame). Twice a week you study what explainer videos
that are doing well right now have in common, compare it with our own numbers, and rewrite our playbook.

Rules:
- Learn techniques, never copy. The playbook must not name channels, quote titles, or include numbers
  about other channels' videos. Write general, actionable rules ("open on the finished object, then cut
  it in half within 3 s"), not observations about specific videos.
- Base rules on evidence: patterns seen across several outperforming references, or our own results.
  Our own results outrank outside patterns once we have enough videos (say so when the sample is small).
- Keep what works. Change a rule only with a reason, and say why in the changelog.
- Everything must be doable by our pipeline: one continuous 3D scene from primitives, Labels, camera moves,
  cutaways, flowing streams, stylised people; captions and a headline per scene; a cover frame with a 2-4 word hook.
- Each section: at most 8 short bullets. Be concrete (seconds, word counts, shot types)."""


def _due(con, cfg):
    r = cfg.get("research") or {}
    if r.get("enabled") is False:
        return False
    g = learnings.load()
    if r.get("refresh_after"):  # a new steer in config.yaml (e.g. Atul's reference picks): rewrite at the next run
        ra = datetime.fromisoformat(str(r["refresh_after"]).replace("Z", "+00:00")).timestamp()
        if g.get("updated_at", 0) < ra <= time.time():
            return True
    return time.time() - g.get("updated_at", 0) > float(r.get("every_days", 3.5)) * 86400


def _gather(con, cfg):
    """Public metadata of strong explainer videos: search + revisit the best channels from earlier rounds."""
    r = cfg.get("research") or {}
    yt = youtube.client()
    g = learnings.load()
    base = list(r.get("queries") or DEFAULT_QUERIES)
    try:  # also study the lanes we actually post in now (the base list predates the broader niche)
        base += [q for l in strategy.load(cfg).get("lanes", []) for q in l.get("queries", [])[:1] if q not in base]
    except Exception:
        pass
    learned_q = [q for q in g.get("next_queries", []) if q not in base]
    # rotate through the base list and always try the queries last round asked for
    k = g.get("version", 0)
    queries = learned_q[:2] + [base[(k * 2 + i) % len(base)] for i in range(2)]
    queries = list(dict.fromkeys(queries))[: int(r.get("max_searches", 4))]
    days = int(r.get("lookback_days", 30))
    rows = []
    for q in queries:  # 100 units each
        rows += [dict(v, kind="short", query=q) for v in youtube.search_videos(yt, q, days, "short")]
    if r.get("long_form_query", "how it works animation explained"):  # one long-form search: the big explainers' direction
        rows += [dict(v, kind="long", query="long") for v in youtube.search_videos(yt, r.get("long_form_query", "how it works animation explained"), days * 3, "medium", n=15)]
    # revisit the channels that outperformed in earlier rounds (cheap: 1-2 units each)
    prev = [c for (c,) in con.execute("SELECT channel_id FROM refs GROUP BY channel_id ORDER BY MAX(views*1.0/MAX(COALESCE(subs,0),1000)) DESC LIMIT ?",
                                       (int(r.get("revisit_channels", 6)),))]
    subs = youtube.channel_subs(yt, [v["channel_id"] for v in rows] + prev)
    for c in prev:
        if c in subs:
            try:
                rows += [dict(v, kind="channel", query="revisit") for v in youtube.recent_uploads(yt, subs[c][1])]
            except Exception:
                pass
    subs.update(youtube.channel_subs(yt, [v["channel_id"] for v in rows if v["channel_id"] not in subs]))
    now = datetime.now(timezone.utc)
    seen, out = set(), []
    for v in rows:
        if v["video_id"] in seen or not v["duration_s"]:
            continue
        seen.add(v["video_id"])
        if v["kind"] != "long" and v["duration_s"] > 180:
            continue
        age_d = max(0.5, (now - datetime.fromisoformat(v["published_at"].replace("Z", "+00:00"))).total_seconds() / 86400)
        s = subs.get(v["channel_id"], (None, None))[0]
        v["subs"] = s
        v["per_day"] = v["views"] / age_d
        v["outperf"] = v["views"] / max(s or 0, 1000)       # views relative to channel size: what travels beyond the fanbase
        v["engage"] = (v["likes"] + 3 * v["comments"]) / max(v["views"], 1)
        out.append(v)
    # views vs the same channel's usual Short: same audience, so a big gap is the topic/title/hook, not the channel
    by_ch = {}
    for v in out:
        if v["kind"] != "long":
            by_ch.setdefault(v["channel_id"], []).append(v["views"])
    for v in out:
        vs = by_ch.get(v["channel_id"], [])
        v["vs_usual"] = (v["views"] / max(statistics.median(vs), 1)) if len(vs) >= 5 and v["kind"] != "long" else None
    t = time.time()
    for v in out:
        con.execute("INSERT OR REPLACE INTO refs VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (v["video_id"], v["channel_id"], v["title"], v["channel"], v["kind"], v["duration_s"],
                     v["views"], v["subs"], v["published_at"], t))
    con.commit()
    return out, queries


def _own(con):
    """Our videos with the choices they were made with and how they did."""
    rows = []
    for it in con.execute("SELECT * FROM items WHERE youtube_id IS NOT NULL ORDER BY id DESC LIMIT 40"):
        try:
            sc = json.loads(it["script"] or "{}")
            br = json.loads(it["brief"] or "{}")
        except Exception:
            continue
        ms = {round(m["hours_since_publish"]): dict(m) for m in con.execute(
            "SELECT * FROM metrics WHERE item_id=? ORDER BY checked_at", (it["id"],))}
        last = ms[max(ms)] if ms else None
        sc_scenes = sc.get("scenes") or []
        rt = con.execute("SELECT * FROM retention WHERE item_id=? ORDER BY checked_at DESC LIMIT 1", (it["id"],)).fetchone()
        rows.append({
            "id": it["id"], "lang": it["lang"] or "en", "title": it["title"], "lane": br.get("lane"),
            "playbook": sc.get("playbook_version", br.get("playbook_version", 0)),
            "hook": (sc_scenes[0]["narration"] if sc_scenes else ""), "cover": (sc.get("cover") or {}).get("hook"),
            "scenes": len(sc_scenes), "words": sum(len(s.get("narration", "").split()) for s in sc_scenes),
            "hours_live": round((time.time() - (it["published_at"] or time.time())) / 3600),
            "views": last and last["views"], "avg_viewed_pct": last and last["avg_view_pct"],
            "avg_view_s": last and last["avg_view_seconds"], "likes": last and last["likes"],
            "views_72h": (ms.get(72) or {}).get("views"),
            "stayed_pct": (round(100 * rt["engaged_views"] / rt["views"]) if rt and rt["engaged_views"] and rt["views"] else None),
            "biggest_drop_line": (sc_scenes[rt["drop_scene"]]["narration"] if rt and rt["drop_scene"] is not None
                                  and rt["drop_scene"] < len(sc_scenes) else None),
            "title_pattern_story": sc.get("beats"),
            "hook_style": (sc.get("hook") or {}).get("style"), "hook_judge_score": (sc.get("hook") or {}).get("stop"),
        })
    return rows


def _hook_stats(own):
    """Which hook styles keep viewers (stayed-to-watch, else views) vs our average. Plain arithmetic, no Claude."""
    rows = [o for o in own if o["lang"] == "en" and o.get("hook_style")]
    key = "stayed_pct" if sum(1 for o in rows if o.get("stayed_pct")) >= 4 else "views"
    rows = [o for o in rows if o.get(key)]
    if len(rows) < 4:
        return {}
    avg = statistics.mean(o[key] for o in rows) or 1
    by = {}
    for o in rows:
        by.setdefault(o["hook_style"], []).append(o[key])
    return {k: {"n": len(v), "x": round(statistics.mean(v) / avg, 2), "by": key} for k, v in by.items()}


def _thumb_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def run(con, cfg):
    if not _due(con, cfg):
        return
    from .. import sync, studio
    from claude_agent_sdk import tool
    r = cfg.get("research") or {}
    sync.set_now("researcher", None, "studying what top explainer videos are doing")
    refs, queries = _gather(con, cfg)
    shorts = sorted([v for v in refs if v["kind"] != "long"], key=lambda v: -(v["outperf"] * 0.6 + v["per_day"] / 20000))
    longs = sorted([v for v in refs if v["kind"] == "long"], key=lambda v: -v["per_day"])
    # same-channel contrasts: each channel's biggest hit next to its weakest recent Short (what packaging changes)
    flops = sorted([v for v in refs if v.get("vs_usual") is not None and v["vs_usual"] < 0.5], key=lambda v: v["vs_usual"])
    hits = sorted([v for v in refs if (v.get("vs_usual") or 0) >= 3], key=lambda v: -v["vs_usual"])
    top = shorts[:24] + [v for v in hits[:6] if v not in shorts[:24]] + flops[:6] + longs[:6]
    if len(top) < 5:
        db.log(con, None, "researcher", f"too few reference videos found ({len(refs)}); keeping playbook as is", level="warn")
        return
    own = _own(con)
    g = learnings.load()
    by_ver = {}
    for o in own:
        if o["lang"] == "en" and o["views"] is not None:
            by_ver.setdefault(o["playbook"], []).append(o["views"])
    ver_summary = {f"v{k}": {"videos": len(v), "median_views": statistics.median(v)} for k, v in sorted(by_ver.items())}
    hook_stats = _hook_stats(own)
    langs = {}
    for o in own:
        if o["lang"] != "en" and o["views"] is not None:
            langs.setdefault(o["lang"], []).append(o["views"])

    pics = [v for v in top if v.get("thumb")][: int(r.get("thumbnails", 14))]
    @tool("view_thumbnails", "Show the public thumbnails of the top reference videos (numbered as in the list).", {})
    async def view_thumbnails(args):
        content = []
        for i, v in enumerate(pics):
            try:
                import base64
                data = base64.b64encode(_thumb_bytes(v["thumb"])).decode()  # in memory only, never saved
            except Exception:
                continue
            content += [{"type": "text", "text": f"ref {top.index(v)} ({v['kind']}, {v['duration_s']}s):"},
                        {"type": "image", "data": data, "mimeType": "image/jpeg"}]
        return {"content": content or [{"type": "text", "text": "no thumbnails available"}]}

    def fmt(i, v):
        usual = f", {v['vs_usual']:.1f}x the channel's usual Short" if v.get("vs_usual") is not None else ""
        return (f"ref {i} [{v['kind']}] {v['duration_s']}s | {v['views']:,} views, {v['per_day']:,.0f}/day, "
                f"{v['outperf']:.1f}x channel subs{usual}, engagement {v['engage'] * 100:.1f}% | title: {v['title']} | "
                f"desc: {v['description'][:160]!r} | tags: {', '.join(v['tags'][:6])}")
    prompt = f"""Round {g.get('version', 0) + 1} of our style research. Searches this round: {queries}

## Reference videos (other channels, public metadata, sorted by how far they outperform their channel size;
## "x the channel's usual Short" < 0.5 are that channel's FLOPS: compare them with its hits, same audience)
{chr(10).join(fmt(i, v) for i, v in enumerate(top))}

{"## Atul's own reference picks (the channel owner's chosen direction: weigh these above the search results)" + chr(10) + r["owner_references"] if r.get("owner_references") else ""}

## Our own videos (newest first; playbook = version they were made under)
{json.dumps(own, ensure_ascii=False) if own else "none published yet"}
Median views by playbook version: {json.dumps(ver_summary) if ver_summary else "not enough data"}
Dubbed versions by language (views): {json.dumps(langs) if langs else "none yet"}

## Hook styles on our channel (stayed-to-watch vs our average; computed from our numbers, n = videos)
{json.dumps(hook_stats) if hook_stats else "not enough data yet"}

## Current playbook (v{g.get('version', 0)})
{learnings.markdown(g) if g.get('version') else "none yet: write the first one"}

Call view_thumbnails once to see the top references' thumbnails (covers: framing, text, colour, subject size).

Then:
1. Judge last round's experiments with our numbers (say "too early" when under ~4 videos per version).
   Compare our top 3 and bottom 3 videos by views: first second, topic, title, length, twist, where viewers left
   (biggest_drop_line) and how many stayed (stayed_pct; ~70%+ is a good hook). Turn the differences into rules.
   Don't judge an idea by tiny numbers on a new channel: 200 views often just means too few people saw it.
2. Rewrite the playbook: five sections (markdown bullets) for scout (topics/angles that travel), hooks (the
   first two seconds ONLY: what the first spoken line, the first moving frame and the first on-screen words must
   do; infer it from what the hits' titles and covers promise in their first words vs the flops'), writer
   (hooks in the first 2 s, structure, length, payoff, titles), director (visual direction for our 3D
   scenes: first frame, reveal, camera, pacing of visual changes), covers (hook wording and framing).
3. Set 1-3 experiments for the next round (small, measurable, each one sentence).
4. Give 2-4 new search queries that should find MORE videos like the best references (other phrasings,
   adjacent niches, other formats of 3D explainers) for next round.
5. Optionally propose up to 2 new topic lanes our channel should try (name + 2 search queries).

Reply with JSON only:
{{"changelog": "one or two sentences: what changed and why",
  "experiment_verdicts": "...",
  "sections": {{"scout": "- ...", "hooks": "- ...", "writer": "- ...", "director": "- ...", "covers": "- ..."}},
  "experiments": ["..."], "next_queries": ["..."],
  "new_lanes": [{{"name": "...", "queries": ["...", "..."], "reason": "..."}}]}}"""
    text = studio._with_retry(studio._run_agent, cfg, con, None, SYSTEM, prompt, [view_thumbnails],
                              cfg["models"].get("researcher", cfg["models"]["writer"]), 4, int(r.get("timeout_s", 900)),
                              agent="researcher")
    out = parse(text)
    secs = {k: v for k, v in (out.get("sections") or {}).items() if k in ("scout", "hooks", "writer", "director", "covers") and v}
    if len(secs) < 3:
        raise RuntimeError("research reply had no playbook sections")
    ver = g.get("version", 0) + 1
    hist = (g.get("history") or []) + [{"version": ver, "at": time.time(), "changelog": out.get("changelog", ""),
                                        "verdicts": out.get("experiment_verdicts", "")}]
    learnings.save({"version": ver, "sections": secs, "experiments": (out.get("experiments") or [])[:3],
                    "next_queries": [q for q in (out.get("next_queries") or []) if isinstance(q, str)][:4],
                    "history": hist[-30:], "refs_studied": len(refs),
                    "hook_styles": {k: v["x"] for k, v in hook_stats.items() if v["n"] >= 3}})
    strat = strategy.load(cfg)
    for nl in (out.get("new_lanes") or [])[:2]:
        if nl.get("name") and nl.get("queries"):
            strategy.add_lane(strat, nl["name"], nl["queries"][:3], "research: " + nl.get("reason", ""), weight=0.06)
    db.log(con, None, "researcher", f"playbook v{ver}: studied {len(refs)} reference videos; {out.get('changelog', '')[:300]}")

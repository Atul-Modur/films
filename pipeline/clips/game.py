"""Kind 'game': short gameplay skits we record ourselves in Minetest (see gameplay.py), edited as memes.

A template builds a real scene (house, actors, TNT...) and names its beats. Claude writes the joke for
those beats (caption bar text that changes at each beat, nametags, punchline, sounds, title), the scene
is played and recorded in the game, and the recording is cut on the director's marks."""
import json, random, subprocess
from pathlib import Path
from . import db as cdb, gameplay, music, render
from .. import llm

MATERIALS = [("default:wood", "default:cobble"), ("default:brick", "default:stone"),
             ("default:pine_wood", "default:wood"), ("default:sandstonebrick", "default:sandstone"),
             ("default:junglewood", "default:stonebrick")]


def _trees(rng, n=6, keep_out=12):
    pts = []
    while len(pts) < n:
        x, z = rng.randint(-22, 22), rng.randint(-6, 26)
        if abs(x) > keep_out or z > keep_out + 4:
            pts.append([x, 8, z])
    return pts


def little_bro_tnt(rng, names):
    """Someone finishes a house and celebrates; a second actor sneaks up, plants and lights TNT, and
    walks off; the house blows up and the owner is launched, lands face down; cut to the culprit leaving."""
    wall, roof = rng.choice(MATERIALS)
    size = rng.choice([7, 7, 9])
    tnt_x = size // 2 + 2
    ev = [
        {"t": 0, "do": "ground", "y": 7, "radius": 50},
        {"t": 0, "do": "camera", "from": [0.5, 9.2, -11 - size / 3], "look_at": [0.5, 9.6, 0]},
        {"t": 0.05, "do": "house", "at": [-(size // 2), 8, -2], "size": size, "height": 4, "node": wall, "roof": roof},
        {"t": 0.1, "do": "trees", "at": _trees(rng)},
        {"t": 0.15, "do": "node", "at": [-2, 8, -4], "node": "flowers:rose"},
        {"t": 0.15, "do": "node", "at": [3, 8, -4], "node": rng.choice(["flowers:tulip", "flowers:dandelion_yellow"])},
        {"t": 0.2, "do": "actor", "id": "a", "at": [0.5, 8, -5.5], "yaw": 3.14, "nametag": names.get("a", "me")},
        {"t": 0.2, "do": "actor", "id": "b", "at": [16, 8, 3], "yaw": 1.57, "nametag": names.get("b", "little bro"),
         "immune": True, "skin": "character.png^[colorize:" + rng.choice(["#3a6bff", "#ff4d6d", "#ffb703", "#8338ec"]) + ":70"},
        {"t": 1.5, "do": "jump", "id": "a", "power": 5, "mark": "setup"},
        {"t": 2.4, "do": "jump", "id": "a", "power": 5},
        {"t": 3.3, "do": "camera", "from": [12, 9.4, -6], "look_actor": "b", "mark": "reveal"},
        {"t": 3.3, "do": "walk", "id": "b", "to": [tnt_x - 0.2, 8, 1], "speed": 3},
        {"t": 7.0, "do": "anim", "id": "b", "anim": "mine"},
        {"t": 7.1, "do": "fill", "from": [tnt_x, 8, 0], "to": [tnt_x, 9, 2], "node": "tnt:tnt"},
        {"t": 7.5, "do": "tnt", "at": [tnt_x, 8, 1], "fuse": 3.4, "mark": "lit"},
        {"t": 7.7, "do": "walk", "id": "b", "to": [18, 8, 14], "speed": 1.4},
        {"t": 7.8, "do": "camera", "from": [0.5, 9.2, -12.5], "look_at": [1.5, 9.4, 0], "mark": "unaware"},
        {"t": 8.0, "do": "jump", "id": "a", "power": 5},
        {"t": 9.0, "do": "jump", "id": "a", "power": 5},
        {"t": 10.8, "do": "boom", "at": [1, 9, 0], "radius": 5, "launch_v": 12, "launch_h": 3.2, "mark": "boom"},
        {"t": 10.85, "do": "shake", "amount": 0.3},
        {"t": 10.9, "do": "camera", "from": [0.5, 9.2, -12.5], "to": [5, 11, -22], "look_actor": "a", "dur": 2.4},
        {"t": 14.2, "do": "camera", "from": [-3, 12.5, -11], "to": [-1, 12, -9], "look_actor": "b", "dur": 2.2, "mark": "aftermath"},
        {"t": 16.4, "do": "finish"},
    ]
    return {"time": round(rng.uniform(0.38, 0.5), 2), "area": 56, "seed": rng.randint(1, 9999), "events": ev}


def tnt_tower(rng, names):
    """Someone builds a ridiculous tower of TNT 'for one small hole', lights the bottom, stands way too
    close and admires it; chain reaction, giant crater, they get launched into the sky."""
    h = rng.choice([6, 8, 10])
    ev = [
        {"t": 0, "do": "ground", "y": 7, "radius": 50},
        {"t": 0, "do": "camera", "from": [0, 10, -14], "look_at": [0, 11, 0]},
        {"t": 0.1, "do": "trees", "at": _trees(rng, keep_out=10)},
        {"t": 0.2, "do": "actor", "id": "a", "at": [-2.5, 8, -3], "yaw": 3.14, "nametag": names.get("a", "me")},
        {"t": 1.0, "do": "fill", "from": [-1, 8, -1], "to": [1, 8 + h // 3, 1], "node": "tnt:tnt", "mark": "setup"},
        {"t": 1.9, "do": "fill", "from": [-1, 8, -1], "to": [1, 8 + 2 * h // 3, 1], "node": "tnt:tnt"},
        {"t": 2.8, "do": "fill", "from": [-1, 8, -1], "to": [1, 8 + h, 1], "node": "tnt:tnt"},
        {"t": 3.0, "do": "camera", "from": [0, 10, -14], "to": [-1, 12 + h / 2, -20], "look_at": [0, 9 + h / 2, 0], "dur": 2.0},
        {"t": 5.2, "do": "camera", "from": [-6, 9.4, -7], "look_actor": "a", "mark": "reveal"},
        {"t": 5.3, "do": "walk", "id": "a", "to": [-1.6, 8, -1.8], "speed": 2},
        {"t": 6.8, "do": "anim", "id": "a", "anim": "mine"},
        {"t": 7.0, "do": "tnt", "at": [-1, 8, -1], "fuse": 2.5, "mark": "lit"},
        {"t": 7.3, "do": "anim", "id": "a", "anim": "stand"},
        {"t": 7.4, "do": "camera", "from": [0, 10, -16], "look_at": [0, 9 + h / 2, 0], "mark": "unaware"},
        {"t": 8.0, "do": "jump", "id": "a", "power": 5},
        {"t": 9.6, "do": "boom", "at": [0, 9, 0], "radius": 6, "launch_v": 16, "launch_h": 3, "mark": "boom"},
        {"t": 9.65, "do": "shake", "amount": 0.35},
        {"t": 9.7, "do": "camera", "from": [0, 10, -16], "to": [-4, 13, -26], "look_actor": "a", "dur": 2.6},
        {"t": 13.4, "do": "camera", "from": [-8, 16, -10], "look_at": [0, 6, 0], "mark": "aftermath"},
        {"t": 15.4, "do": "finish"},
    ]
    return {"time": round(rng.uniform(0.38, 0.5), 2), "area": 56, "seed": rng.randint(1, 9999), "events": ev}


def free_diamonds(rng, names):
    """A block of diamonds sits alone in a field. The victim spots it and runs over, thrilled; right as
    they reach it the ground under them vanishes and they drop down a deep shaft into lava. The friend
    who built the trap walks up to the edge and celebrates."""
    d = rng.choice([10, 12, 14])
    ev = [
        {"t": 0, "do": "ground", "y": 7, "radius": 50},
        {"t": 0, "do": "camera", "from": [-9, 9.6, -9], "look_at": [0, 8.5, 0]},
        {"t": 0.1, "do": "trees", "at": _trees(rng, keep_out=9)},
        {"t": 0.15, "do": "fill", "from": [-2, 6 - d, -2], "to": [2, 6, 2], "node": "default:stone"},
        {"t": 0.15, "do": "fill", "from": [-1, 8 - d, -1], "to": [1, 6, 1], "node": "air"},
        {"t": 0.15, "do": "fill", "from": [-1, 7 - d, -1], "to": [1, 7 - d, 1], "node": "default:lava_source"},
        {"t": 0.15, "do": "fill", "from": [-1, 6 - d, -1], "to": [1, 6 - d, 1], "node": "default:obsidian"},
        {"t": 0.2, "do": "node", "at": [0, 8, 1], "node": "default:diamondblock"},
        {"t": 0.2, "do": "actor", "id": "a", "at": [-14, 8, -2], "yaw": -1.57, "nametag": names.get("a", "me")},
        {"t": 0.2, "do": "actor", "id": "b", "at": [6, 8, 7], "yaw": 2.4, "nametag": names.get("b", "my friend"),
         "immune": True, "skin": "character.png^[colorize:" + rng.choice(["#3a6bff", "#ff4d6d", "#ffb703", "#8338ec"]) + ":70"},
        {"t": 1.2, "do": "camera", "from": [-9, 9.6, -9], "to": [-6, 9.4, -6], "look_at": [0, 8.5, 0.5], "dur": 2, "mark": "setup"},
        {"t": 3.4, "do": "camera", "from": [-16, 9.4, -6], "look_actor": "a", "mark": "reveal"},
        {"t": 3.6, "do": "jump", "id": "a", "power": 5},
        {"t": 4.3, "do": "walk", "id": "a", "to": [0, 8, -0.4], "speed": 4.2},
        {"t": 7.0, "do": "camera", "from": [-5, 9.6, -6], "look_at": [0, 8.5, 0], "mark": "unaware"},
        {"t": 7.75, "do": "fill", "from": [-1, 7, -1], "to": [1, 8, 1], "node": "air", "mark": "boom"},
        {"t": 7.8, "do": "node", "at": [0, 8, 1], "node": "air"},
        {"t": 8.0, "do": "camera", "from": [0.2, 9.4, -0.3], "look_actor": "a"},
        {"t": 9.0, "do": "walk", "id": "b", "to": [1.4, 8, 2.4], "speed": 3},
        {"t": 10.6, "do": "camera", "from": [-3.5, 10, -4.5], "look_actor": "b", "mark": "aftermath"},
        {"t": 13.2, "do": "jump", "id": "b", "power": 5},
        {"t": 13.9, "do": "jump", "id": "b", "power": 5},
        {"t": 15.0, "do": "finish"},
    ]
    return {"time": round(rng.uniform(0.38, 0.5), 2), "area": 56, "seed": rng.randint(1, 9999), "events": ev}


TEMPLATES = {"little_bro_tnt": little_bro_tnt, "tnt_tower": tnt_tower, "free_diamonds": free_diamonds}
BEATS = ["setup", "reveal", "lit", "unaware", "boom", "aftermath"]

SYSTEM = """You write the jokes for Lag Spike Lore, a Shorts channel of gameplay skits recorded in a
blocky voxel sandbox game (Minecraft-like, but never call it Minecraft and never use Minecraft or Roblox
names, characters or mobs). Your audience is 12-20 year old gamers. The skit is already directed; you
write the words over it. Classic meme-caption format: a white caption bar above the gameplay whose
text changes at each beat. Funny means relatable and specific (little brothers, mom, friends who
"just want to help", 3am builds, school), short, lowercase-casual, Gen Z/Alpha voice, no cringe
explaining of the joke, no hashtags in captions. The caption at the first beat is the hook: it must
make someone stop scrolling in 1 second. The punchline lands at 'boom' or right after.
Never reuse a caption or title from the list of earlier ones. Reply with JSON only."""


def plan(con, cfg, item_id):
    rng = random.Random(item_id * 7919)
    used = [r[0] for r in con.execute("SELECT plan FROM items WHERE kind='game' AND plan IS NOT NULL")]
    counts = {k: sum(f'"template": "{k}"' in (u or "") for u in used) for k in TEMPLATES}
    import os
    name = os.getenv("FILMS_GAME_TEMPLATE") if os.getenv("FILMS_GAME_TEMPLATE") in TEMPLATES else \
        min(TEMPLATES, key=lambda k: (counts[k], rng.random()))
    doc = TEMPLATES[name].__doc__.strip().replace("\n", " ")
    earlier = [r[0] for r in con.execute("SELECT title FROM items WHERE title IS NOT NULL ORDER BY id DESC LIMIT 30")]
    prompt = f"""Channel style: {cfg.get("style_notes") or "-"}

The skit ({name}): {doc}
Beats, in order (each is a moment in the video): setup (the build / first shot), reveal (cut to the
other character or the plan), lit (the TNT is lit), unaware (cut back to the victim, still happy),
boom (the disaster: explosion / floor vanishes), aftermath (final shot).
Actors: "a" is the victim{', "b" is the culprit' if name in ('little_bro_tnt', 'free_diamonds') else ''}. Their nametags float over their heads (1-2 words).

Earlier titles (never reuse): {earlier[:30]}

JSON:
{{"template": "{name}",
 "names": {{"a": "nametag", "b": "nametag"}},
 "captions": {{"setup": "hook caption, max 12 words", "reveal": "caption or empty to keep the previous one",
              "boom": "punchline or empty", "aftermath": "final caption or empty"}},
 "sounds": {{"reveal": "one of: vine_boom, dun_dun, none", "boom": "one of: vine_boom, airhorn, none",
            "aftermath": "one of: bruh, sad_trombone, laugh_track, damage, none"}},
 "title": "casual title like 'Bro ... 😭🙏', max 60 chars, never ends with a question",
 "description": "1-2 casual lines + 3-5 hashtags (never #minecraft or #roblox; never say it is someone else's clip: we made it)",
 "why_funny": "one line"}}"""
    p = json.loads(_json(llm.ask(prompt, cfg, model_key="clips_writer", system=SYSTEM, timeout=300)))
    import re
    p["description"] = re.sub(r"#(minecraft|roblox)\w*", "", re.sub(r"(?i)[^.]*credit to the original[^.]*\.?", "", p.get("description", ""))).strip()
    p["template"] = name
    p["scene"] = _clear_shots(TEMPLATES[name](rng, p.get("names") or {}))
    return p


def _clear_shots(scene):
    """No tree right in front of a camera: drop trees within 5 blocks of any camera position."""
    cams = [e[k] for e in scene["events"] if e["do"] == "camera" for k in ("from", "to") if e.get(k)]
    for e in scene["events"]:
        if e["do"] == "trees":
            e["at"] = [t for t in e["at"] if all((t[0] - c[0]) ** 2 + (t[2] - c[2]) ** 2 > 25 for c in cams)]
    return scene


def _plain(text):
    """Caption font has no emoji: keep letters, numbers and punctuation only."""
    import re
    return re.sub(r"\s+", " ", re.sub(r"[^\u0000-\u024F\u2018-\u201F\u2026]", "", str(text or ""))).strip()


def _json(s):
    return s[s.index("{"):s.rindex("}") + 1]


def make(con, cfg, item):
    p = json.loads(item["plan"])
    work = cdb.OUT / str(item["id"])
    work.mkdir(parents=True, exist_ok=True)
    raw, marks, errs = gameplay.record(p["scene"], work / "gameplay.mp4", size=(720, 806))  # same shape as the meme window
    if errs:
        cdb.log(con, item["id"], "game", "director: " + " | ".join(errs)[:600], "warn")
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                  str(raw)], capture_output=True, text=True).stdout.strip() or 0)
    p["marks"] = marks
    caps = p.get("captions") or {}
    top, last = [], None
    for beat in BEATS:
        txt = _plain(caps.get(beat))
        t = marks.get(beat)
        if txt and t is not None and txt != last:
            top.append({"t": max(0.0, round(t if beat != "setup" else 0.0, 2)), "text": txt})
            last = txt
    if not top:
        top = [{"t": 0, "text": p.get("title", "")}]
    boom = marks.get("boom") or marks.get("blast_hit")
    sounds = []
    if boom is not None:
        sounds.append({"t": boom, "name": "boom", "vol": 0.95})
    for beat, name in (p.get("sounds") or {}).items():
        if name and name != "none" and marks.get(beat) is not None:
            at = marks[beat] + (0.25 if beat == "boom" else 0)
            if beat == "aftermath" and marks.get("landed") is not None:
                at = marks["landed"]
            sounds.append({"t": round(at, 2), "name": name, "vol": 0.7})
    zooms = [{"t": boom, "dur": 0.7, "scale": 1.18}] if boom is not None else []
    # phonk drops on the explosion: silence before it, so the build-up stays quiet and the boom hits
    mus, mcred = music.get(cfg, "clip", work / "music_raw.wav", max(3.0, total - (boom or 0)), seed=item["id"] * 13)
    music_path = None
    if mus:
        music_path = work / "music.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mus), "-af",
                        f"adelay={int((boom or 0) * 1000)}:all=1,apad=whole_dur={total + 1:.2f}", str(music_path)], check=True)
        Path(mus).unlink(missing_ok=True)
    src = {"source_id": "own_gameplay", "role": "gameplay", "credit": "Lag Spike Lore (recorded in Minetest)",
           "permission": {"type": "own", "proof": "recorded by our own pipeline"}, "license_note": gameplay.LICENSE}
    if mcred:
        src["music"] = mcred
    cdb.update(con, item["id"], plan=p, source=src)
    out = work / "video.mp4"
    render.render(out, work, video=raw, start=0, length=total, framing="fill", keep_source_audio=False,
                  zooms=zooms, sounds=sounds, layout="meme", top_text=top, music=music_path, music_vol=0.6,
                  top_style="Top")
    from .lore import _loudnorm
    _loudnorm(out)
    for f in (raw, music_path):
        if f:
            Path(f).unlink(missing_ok=True)
    return out

"""Kind 'lore': a narrated mock-epic "INCIDENT" story acted out in our own recorded gameplay.

From Atul's references (2026-12-09: "JUPITER 2011 INCIDENT 💀🔥" edit): a deadpan narrator tells an absurd
story as if it were a historic disaster, each line has its own shot, captions are big single words, and
slowed phonk plays under it. Our version: Claude writes the lines and picks a shot for each from SHOTS;
Kokoro narrates; the shots are played back to back in Minetest, timed to the narration, and recorded."""
import json, random, subprocess, wave, zlib
from pathlib import Path
from . import db as cdb, gameplay, music, render
from .. import llm, tts

SKINS = ["#3a6bff", "#ff4d6d", "#ffb703", "#8338ec", "#06d6a0", "#ff7b00", "#9b5de5", "#00bbf9"]


def _skin(name):
    return "character.png^[colorize:" + SKINS[zlib.crc32(str(name).encode()) % len(SKINS)] + ":70"


def _actor(i, name, at, yaw=3.14, **kw):
    return {"do": "actor", "id": i, "at": at, "yaw": yaw, "nametag": name, "skin": _skin(name), **kw}


# Each shot: (description for Claude, builder(t, d, a, b, rng) -> events). a/b = character names.
def _house(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.45}, {"t": t, "do": "house", "at": [-3, 8, 2], "size": 7, "node": "default:wood"},
            {"t": t, "do": "trees", "at": [[-12, 8, 8], [11, 8, 10], [-15, 8, -3]]},
            {**_actor("a", a, [0.5, 8, -1.5]), "t": t},
            {"t": t, "do": "camera", "from": [-6, 10, -12], "to": [5, 10, -11], "look_at": [0.5, 9.5, 1], "dur": d}]

def _portrait(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": rng.choice([0.45, 0.7])}, {"t": t, "do": "trees", "at": [[-6, 8, 9], [7, 8, 12]]},
            {**_actor("a", a, [0.5, 8, 0.5]), "t": t},
            {"t": t + 0.3, "do": "jump", "id": "a", "power": 4},
            {"t": t, "do": "camera", "from": [0.5, 9.6, -6], "to": [0.5, 9.5, -3], "look_at": [0.5, 9.4, 0.5], "dur": d}]

def _walk(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.5}, {"t": t, "do": "trees", "at": [[-6, 8, 16], [7, 8, 20], [-9, 8, 6]]},
            {**_actor("a", a, [0.5, 8, 14]), "t": t}, {"t": t + 0.1, "do": "walk", "id": "a", "to": [0.5, 8, -2], "speed": 3},
            {"t": t, "do": "camera", "from": [-1.5, 9.4, -6], "look_actor": "a", "dur": d}]

def _crowd(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.0, "node": "default:dirt_with_dry_grass"},
            {"t": t, "do": "crowd", "n": 7, "rows": 4, "gap": 2, "at": [0, 8, 4], "skin": "character.png^[colorize:#222222:150"},
            {"t": t, "do": "fill", "from": [-9, 8, 14], "to": [9, 8, 14], "node": "default:torch"},
            {"t": t, "do": "camera", "from": [0, 9.6, -8], "to": [0, 9.6, -2.5], "look_at": [0, 9.4, 6], "dur": d}]

def _sky(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.0}, {"t": t, "do": "trees", "at": [[-5, 8, 6], [4, 8, 8], [9, 8, 3]]},
            {"t": t, "do": "camera", "from": [0, 9, -6], "to": [0, 9, -6.5], "look_at": [0, 40, 25], "dur": d}]

def _boom(t, d, a, b, rng):
    k = max(1.2, d * 0.45)
    return [{"t": t, "do": "reset", "time": 0.45}, {"t": t, "do": "house", "at": [-3, 8, -1], "size": 7, "node": "default:brick"},
            {**_actor("a", a, [0.5, 8, -3.5]), "t": t}, {"t": t, "do": "fill", "from": [4, 8, 0], "to": [4, 9, 1], "node": "tnt:tnt"},
            {"t": t, "do": "camera", "from": [0.5, 9.4, -12], "look_at": [0.5, 9.5, 0]},
            {"t": t + k, "do": "boom", "at": [1, 9, 1], "radius": 5, "launch_v": 12, "launch_h": 3},
            {"t": t + k + 0.05, "do": "shake", "amount": 0.3},
            {"t": t + k + 0.1, "do": "camera", "from": [0.5, 9.4, -12], "to": [3, 11, -18], "look_actor": "a", "dur": max(0.5, d - k)}]

def _fall(t, d, a, b, rng):
    k = max(0.9, d * 0.35)
    return [{"t": t, "do": "reset", "time": 0.5}, {"t": t, "do": "fill", "from": [-2, -6, -2], "to": [2, 6, 2], "node": "default:stone"},
            {"t": t, "do": "fill", "from": [-1, -5, -1], "to": [1, 6, 1], "node": "air"},
            {"t": t, "do": "fill", "from": [-1, -6, -1], "to": [1, -6, 1], "node": "default:lava_source"},
            {**_actor("a", a, [0, 8, -0.2]), "t": t},
            {"t": t, "do": "camera", "from": [-5, 9.6, -6], "look_at": [0, 8.6, 0]},
            {"t": t + k, "do": "fill", "from": [-1, 7, -1], "to": [1, 7, 1], "node": "air"},
            {"t": t + k + 0.15, "do": "camera", "from": [0.2, 9.4, -0.3], "look_actor": "a"}]

def _tower(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.74}, {"t": t, "do": "fill", "from": [0, 8, 0], "to": [0, 22, 0], "node": "default:obsidian"},
            {**_actor("a", a, [0.5, 23, 0.5]), "t": t}, {"t": t, "do": "trees", "at": [[-8, 8, 6], [9, 8, 9]]},
            {"t": t, "do": "camera", "from": [-7, 9, -7], "to": [7, 9, -7], "look_at": [0.5, 22, 0.5], "dur": d}]

def _chase(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.5}, {"t": t, "do": "trees", "at": [[-7, 8, 2], [8, 8, 9], [-10, 8, 14]]},
            {**_actor("a", a, [0.5, 8, 20], yaw=0), "t": t}, {**_actor("b", b, [0.5, 8, 26], yaw=0, immune=True), "t": t},
            {"t": t + 0.1, "do": "walk", "id": "a", "to": [0.5, 8, -10], "speed": 6},
            {"t": t + 0.4, "do": "walk", "id": "b", "to": [0.5, 8, -10], "speed": 5.6},
            {"t": t, "do": "camera", "from": [-4, 9.6, -6], "look_actor": "a", "dur": d}]

def _lava(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.05}, {"t": t, "do": "fill", "from": [-12, 7, 3], "to": [12, 7, 16], "node": "default:lava_source"},
            {**_actor("a", a, [0.5, 8, 1.5], yaw=0), "t": t},
            {"t": t, "do": "camera", "from": [-3, 9.8, -5], "to": [3, 9.8, -5], "look_at": [0.5, 9, 6], "dur": d}]

def _meeting(t, d, a, b, rng):
    return [{"t": t, "do": "reset", "time": 0.45}, {"t": t, "do": "trees", "at": [[-6, 8, 8], [6, 8, 9]]},
            {**_actor("a", a, [-1.5, 8, 0.5], yaw=-1.57), "t": t}, {**_actor("b", b, [2.5, 8, 0.5], yaw=1.57, immune=True), "t": t},
            {"t": t + d * 0.5, "do": "jump", "id": "b", "power": 4},
            {"t": t, "do": "camera", "from": [0.5, 9.4, -6], "to": [0.5, 9.4, -4.5], "look_at": [0.5, 9.3, 0.5], "dur": d}]

def _build(t, d, a, b, rng):
    ev = [{"t": t, "do": "reset", "time": 0.45}, {**_actor("a", a, [-3, 8, -1.5]), "t": t},
          {"t": t, "do": "camera", "from": [-1, 10, -13], "look_at": [0.5, 12, 1]}]
    for i in range(8):
        ev.append({"t": round(t + d * i / 8, 2), "do": "fill", "from": [-2, 8 + i, -1], "to": [2, 8 + i, 3],
                   "node": "default:stonebrick" if i % 2 else "default:brick"})
    return ev

SHOTS = {
    "house": ("a character in front of their house in daylight, slow pan (normal life before it went wrong)", _house),
    "portrait": ("close-up of one character, camera pushes in (introducing someone)", _portrait),
    "walk": ("a character walks straight at the camera (arrives, decides something)", _walk),
    "crowd": ("at night, rows of identical dark figures stand perfectly still and stare at the camera (creepy, cult, 'they started chanting')", _crowd),
    "sky": ("looking up at the night sky with stars (space, the universe, something watching)", _sky),
    "boom": ("a house explodes and the character is launched into the air", _boom),
    "fall": ("the floor under a character vanishes and they drop down a shaft into lava", _fall),
    "tower": ("a character stands on top of a tall black pillar at sunset, camera circles below (power, legend)", _tower),
    "chase": ("one character sprints at the camera with another chasing them", _chase),
    "lava": ("at night a character stares out over a lake of lava (danger, ominous)", _lava),
    "meeting": ("two characters face each other (a deal, an argument, a reveal)", _meeting),
    "build": ("a giant structure rises floor by floor next to a character (building something huge)", _build),
}

SYSTEM = """You write narrated "INCIDENT" lore Shorts for Lag Spike Lore, acted out in a blocky voxel sandbox game.
The format (from the owner's references): a deadpan narrator tells a completely absurd story as if it were a real
historic disaster or ancient legend ("In 2011, on a server nobody remembers..."). It escalates from normal to
unhinged, gets a little eerie, and ends on a line that hits hard or loops. Short punchy sentences, dry humour,
Gen Z/Alpha audience, mock-serious tone. It is fiction: original characters with funny names only (no real
streamers, celebrities or living people, no Minecraft/Roblox names or characters). Fine for teens: no gore,
sexual content, slurs or hate. Never reuse a story or title from the list you are given. Reply with JSON only."""


def write(con, cfg, item_id):
    rng = random.Random(item_id * 131)
    told = [r[0] for r in con.execute("SELECT title FROM items WHERE title IS NOT NULL ORDER BY id DESC LIMIT 60")]
    shots = "\n".join(f"- {k}: {v[0]}" for k, v in SHOTS.items())
    prompt = f"""Channel style: {cfg.get("style_notes") or "-"}

Write one lore Short: 8-11 lines, each line 6-16 words, 25-40 seconds of narration in total.
Each line is acted out by one shot from this library (use at least 6 different shots; characters are "a" and "b"):
{shots}

Titles already used (never reuse): {told[:40]}

JSON:
{{"title": "THE <SOMETHING> INCIDENT style title with 💀🔥, max 60 chars",
 "names": {{"a": "main character (1-2 words, funny)", "b": "second character"}},
 "lines": [{{"text": "narration line", "shot": "one of the shot names", "who": "a or b", "word": "ONE WORD from this line to show huge, optional"}}],
 "sounds": [{{"line": 3, "name": "vine_boom|dun_dun|bruh|boom|record_stop|riser|wow"}}],
 "description": "1-2 lines + 3-5 hashtags (never #minecraft/#roblox; say it's a fictional story)",
 "why_good": "one line"}}"""
    p = json.loads(_json(llm.ask(prompt, cfg, model_key="clips_writer", system=SYSTEM, timeout=300)))
    p["lines"] = [l for l in p.get("lines") or [] if str(l.get("text") or "").strip()][:12]
    if len(p["lines"]) < 4:
        raise ValueError("lore story too short")
    for l in p["lines"]:
        if l.get("shot") not in SHOTS:
            l["shot"] = rng.choice(list(SHOTS))
    return p


def _loudnorm(path):
    """Shorts play around -14 LUFS; bring the final mix up to that."""
    tmp = Path(path).with_suffix(".ln.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-c:v", "copy", "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", str(tmp)])
    if r.returncode == 0 and tmp.exists():
        tmp.replace(path)


def _json(s):
    return s[s.index("{"):s.rindex("}") + 1]


def scene(p, spans, lead=1.0, seed=0):
    """One recording: each line's shot starts when its narration starts."""
    rng = random.Random(seed)
    names = p.get("names") or {}
    a, b = names.get("a", "Kevin"), names.get("b", "Big Steve")
    ev = [{"t": 0, "do": "ground", "y": 7, "radius": 34}, {"t": 0, "do": "camera", "from": [0, 10, -10], "look_at": [0, 9, 0]}]
    for i, (l, (t0, d)) in enumerate(zip(p["lines"], spans)):
        start = lead + t0 - (0.15 if i else 0.0)
        dur = (spans[i + 1][0] - t0) if i + 1 < len(spans) else d + 0.6
        who_a, who_b = (a, b) if l.get("who", "a") != "b" else (b, a)
        ev += SHOTS[l["shot"]][1](round(max(lead - 0.2, start), 2), max(0.8, dur), who_a, who_b, rng)
    end = lead + spans[-1][0] + spans[-1][1] + 0.8
    ev.append({"t": round(end, 2), "do": "finish"})
    return {"time": 0.45, "area": 40, "seed": seed or 7, "fov": 62, "events": sorted(ev, key=lambda e: e["t"])}


def make(con, cfg, item):
    p = json.loads(item["plan"])
    work = cdb.OUT / str(item["id"])
    work.mkdir(parents=True, exist_ok=True)
    vcfg = {"voice": {"engine": "kokoro", "voice": "am_michael", "speed": 0.98, "fallback_windows_voice": False,
                      **((cfg.get("lore") or {}).get("voice") or {})}}
    wavs = []
    for i, l in enumerate(p["lines"]):
        w = work / f"line{i:02d}.wav"
        tts.synth(l["text"], w, vcfg)
        wavs.append(w)
    narr = work / "narration.wav"
    spans = tts.concat(wavs, narr, gap_s=0.35)
    for w in wavs:
        w.unlink(missing_ok=True)
    with wave.open(str(narr)) as wf:
        total = wf.getnframes() / wf.getframerate() + 0.8
    sc = scene(p, spans, seed=item["id"])
    raw, marks, errs = gameplay.record(sc, work / "gameplay.mp4", size=(720, 1280), timeout=240)
    if errs:
        cdb.log(con, item["id"], "lore", "director: " + " | ".join(errs)[:600], "warn")
    from .story import _word_times
    words = _word_times([l["text"] for l in p["lines"]], spans)
    caps = render.chunks(words, max_words=1)   # one huge word at a time, like the references
    big = {str(l.get("word") or "").upper().strip(".,!?") for l in p["lines"] if l.get("word")}
    sounds = [{"t": 0.0, "name": "riser", "vol": 0.35}]
    for s in p.get("sounds") or []:
        i = int(s.get("line", -1))
        if 0 <= i < len(spans) and s.get("name"):
            sounds.append({"t": round(spans[i][0] + 0.2, 2), "name": s["name"], "vol": 0.6})
    for l, (t0, d) in zip(p["lines"], spans):
        if l["shot"] == "boom":
            sounds.append({"t": round(t0 + max(1.2, d * 0.45) - 0.15, 2), "name": "boom", "vol": 0.8})
    # slowed phonk under the voice (the "ULTRA SLOWED" sound from his references)
    mus, mcred = music.get(cfg, "story", work / "music_raw.wav", total / 0.82 + 1, seed=item["id"] * 3, mood="phonk")
    music_path = None
    if mus:
        music_path = work / "music.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mus), "-af",
                        "asetrate=44100*0.82,aresample=44100,lowpass=f=9000", "-ar", "44100", str(music_path)], check=True)
        Path(mus).unlink(missing_ok=True)
    src = {"source_id": "own_gameplay", "role": "gameplay", "credit": "Lag Spike Lore (recorded in Minetest)",
           "permission": {"type": "own", "proof": "recorded by our own pipeline"}, "license_note": gameplay.LICENSE}
    if mcred:
        src["music"] = {**mcred, "title": f"{mcred.get('title')} (slowed)"}
    cdb.update(con, item["id"], source=src)
    out = work / "video.mp4"
    render.render(out, work, video=raw, start=0, length=min(total, render.duration(raw)[0]), framing="fill",
                  audio=narr, keep_source_audio=False, sounds=sounds, caps=caps, emphasis=sorted(big),
                  label="fictional story", seed=item["id"], layout="full", top_text=None, music=music_path,
                  music_vol=float((cfg.get("music") or {}).get("story_volume", 0.16)) * 1.6)
    _loudnorm(out)
    for f in (raw, narr, music_path):
        if f:
            Path(f).unlink(missing_ok=True)
    return out

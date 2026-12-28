"""Our own game footage: real gameplay recorded in the cloud from Minetest (Luanti), an open-source
voxel game (engine LGPL-2.1, Minetest Game media CC BY-SA 3.0).

A scene is a JSON timeline (see game/director/init.lua for the actions: ground, house, fill, node,
actor, walk, jump, push, anim, tnt, boom, camera, shake, finish). The director mod plays it inside a
real game world while the client renders on a virtual screen (Xvfb, software GL) and ffmpeg records.
Every action can carry "mark": the recorder returns {mark: seconds into the recording}, so the editor
knows exactly where the payoff is (e.g. the explosion).

Needs: apt packages minetest (5.6+, ships minetest_game), xvfb, ffmpeg."""
import json, os, shutil, subprocess, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIRECTOR = HERE / "game" / "director"
LICENSE = ("Gameplay recorded by Lag Spike Lore in Minetest (minetest.net; engine LGPL-2.1). "
           "Minetest Game textures and sounds by celeron55, PilzAdam, BlockMen and contributors, CC BY-SA 3.0. "
           "This footage is shared under CC BY-SA 3.0.")


def _binary():
    for b in ("luanti", "minetest", "/usr/games/minetest", "/usr/games/luanti"):
        p = shutil.which(b) or (b if os.path.exists(b) else None)
        if p:
            return p
    return None


GAME_DIRS = ["/usr/share/games/minetest/games/minetest_game", "/usr/share/minetest/games/minetest_game",
             "/usr/share/luanti/games/minetest_game", "/usr/local/share/films/minetest_game"]


def _game_dir():
    return next((d for d in GAME_DIRS if os.path.isfile(os.path.join(d, "game.conf"))), None)


def available():
    return bool(_binary() and shutil.which("Xvfb") and shutil.which("ffmpeg"))


def _world(root, scene):
    w = root / "world"
    (w / "worldmods").mkdir(parents=True)
    shutil.copytree(DIRECTOR, w / "worldmods" / "director")
    (w / "world.mt").write_text("gameid = minetest_game\nbackend = sqlite3\nplayer_backend = sqlite3\n"
                                "auth_backend = sqlite3\ncreative_mode = true\nenable_damage = false\n")
    (w / "map_meta.txt").write_text(f"mg_name = flat\nseed = {scene.get('seed', 7)}\nwater_level = -10\n"
                                    "mg_flags = light,nocaves,nodungeons,nodecorations,biomes\n"
                                    "mgflat_spflags = nolakes,nohills\nmgflat_ground_level = 7\n[end_of_params]\n")
    (w / "scene.json").write_text(json.dumps(scene))
    return w


def record(scene, out, size=(720, 1280), fps=30, timeout=180):
    """Play `scene` and record it. Returns (video path, marks {name: seconds})."""
    exe = _binary()
    if not exe:
        raise RuntimeError("minetest is not installed (apt install minetest)")
    w_, h_ = size
    CHAT = 48   # the engine prints join/server lines at the top; record taller and crop them off
    h_ += CHAT
    root = Path(tempfile.mkdtemp(prefix="mt_"))
    home = root / "home"; home.mkdir()
    conf = home / "minetest.conf"
    conf.write_text(f"screen_w = {w_}\nscreen_h = {h_}\nfullscreen = false\nenable_sound = false\n"
                    f"fps_max = {fps}\nviewing_range = 120\nshow_debug = false\nenable_minimap = false\n"
                    "smooth_lighting = true\nenable_clouds = true\nenable_waving_leaves = true\n"
                    "enable_waving_plants = true\nenable_shaders = false\ntooltip_show_delay = 100000\n"
                    "show_nametag_backgrounds = false\nenable_tnt = true\ntnt_radius = 3\n")
    world = _world(root, scene)
    game = _game_dir()   # also put the game in the user path: newer engines don't bundle it
    if game:
        for d in (".minetest", ".luanti"):
            (home / d / "games").mkdir(parents=True, exist_ok=True)
            os.symlink(game, home / d / "games" / "minetest_game")
    display = f":{90 + os.getpid() % 200}"
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", f"{w_}x{h_}x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    env = {**os.environ, "DISPLAY": display, "HOME": str(home), "LIBGL_ALWAYS_SOFTWARE": "1"}
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    raw = root / "raw.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "x11grab", "-draw_mouse", "0",
                           "-framerate", str(fps), "-video_size", f"{w_}x{h_}", "-i", display,
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(raw)],
                          stdin=subprocess.PIPE, env=env)
    t0 = time.time()
    mt = subprocess.Popen([exe, "--config", str(conf), "--go", "--world", str(world), "--name", "cam",
                           "--password", ""], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                          text=True, bufsize=1)
    marks, log = {}, []
    def reader():
        for line in mt.stdout:
            log.append(line)
            if "MARK " in line:
                name = line.split("MARK ", 1)[1].strip()
                marks.setdefault(name, round(time.time() - t0, 2))
    th = threading.Thread(target=reader, daemon=True); th.start()
    try:
        mt.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        mt.kill()
    th.join(5)
    time.sleep(0.3)
    try:
        ff.communicate(b"q", timeout=20)
    except Exception:
        ff.kill()
    xvfb.terminate()
    errs = [l for l in log if "DIRECTOR ERROR" in l or "ERROR[" in l]
    if not raw.exists() or "start" not in marks:
        shutil.rmtree(root, ignore_errors=True)
        raise RuntimeError("gameplay recording failed: " + "".join((errs or log)[-8:]))
    # keep from the scene start (the world loading screen is cut) to the end mark
    a = max(0.0, marks["start"] + 1.0)   # world fog settles in the first second
    b = marks.get("end", a + 60)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{a:.2f}", "-to", f"{b:.2f}", "-i", str(raw),
                    "-vf", f"crop={w_}:{h_ - CHAT}:0:{CHAT}", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                    "-pix_fmt", "yuv420p", "-an", str(out)],
                   check=True)
    shutil.rmtree(root, ignore_errors=True)
    return out, {k: round(v - a, 2) for k, v in marks.items()}, errs

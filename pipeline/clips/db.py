"""State for the clips channel: its own SQLite file (data/clips.db), separate from Curious Minute's."""
import json, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = ROOT / "data" / "clips.db"
OUT = ROOT / "output" / "clips"
STAGES = ["planned", "rendering", "ready", "live", "failed", "skipped"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,               -- story | clip
  stage TEXT NOT NULL,
  title TEXT,
  plan TEXT,                        -- JSON: story script or clip edit plan
  source TEXT,                      -- JSON: {source_id, creator, credit, file, start, end, permission}
  youtube_id TEXT, privacy TEXT,
  notes TEXT,
  created_at REAL, updated_at REAL, published_at REAL
);
CREATE TABLE IF NOT EXISTS events (item_id INTEGER, at REAL, agent TEXT, level TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS metrics (item_id INTEGER, checked_at REAL, hours_since_publish REAL,
  views INTEGER, likes INTEGER, comments INTEGER);
CREATE TABLE IF NOT EXISTS used (    -- source moments already turned into a video, so nothing is posted twice
  source_id TEXT, file TEXT, start REAL, end REAL, item_id INTEGER, at REAL);
"""

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con

def create(con, kind, stage="planned", **f):
    now = time.time()
    f = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in f.items()}
    cols = ["kind", "stage", "created_at", "updated_at", *f]
    cur = con.execute(f"INSERT INTO items ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                      [kind, stage, now, now, *f.values()])
    con.commit()
    return cur.lastrowid

def update(con, item_id, **f):
    f = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in f.items()}
    f["updated_at"] = time.time()
    con.execute(f"UPDATE items SET {','.join(k + '=?' for k in f)} WHERE id=?", [*f.values(), item_id])
    con.commit()

def items_in(con, stage):
    return con.execute("SELECT * FROM items WHERE stage=? ORDER BY created_at", (stage,)).fetchall()

def log(con, item_id, agent, message, level="info"):
    con.execute("INSERT INTO events VALUES (?,?,?,?,?)", (item_id, time.time(), agent, level, message))
    con.commit()

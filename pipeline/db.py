"""SQLite state store. Each video is one row that moves through STAGES."""
import json, sqlite3, time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "pipeline.db"
STAGES = ["brief", "script", "producing", "review", "scheduled", "live", "rewrite", "done", "parked", "failed"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  parent_id INTEGER,              -- set when this is a rewrite of an earlier video
  stage TEXT NOT NULL,
  title TEXT,
  brief TEXT,                     -- JSON from the scout
  script TEXT,                    -- JSON from the writer
  video_path TEXT,
  youtube_id TEXT,
  privacy TEXT,                   -- private/unlisted/public as last seen on YouTube
  privacy_checked_at REAL,
  review_attempts INTEGER DEFAULT 0,
  review_notes TEXT,
  cost_usd REAL DEFAULT 0,
  created_at REAL, updated_at REAL, published_at REAL
);
CREATE TABLE IF NOT EXISTS metrics (
  item_id INTEGER, checked_at REAL, hours_since_publish REAL,
  views INTEGER, avg_view_pct REAL, avg_view_seconds REAL,
  likes INTEGER, subs_gained INTEGER
);
CREATE TABLE IF NOT EXISTS retention (  -- where viewers leave (YouTube Analytics), for the writer/research loop
  item_id INTEGER, checked_at REAL, views INTEGER, engaged_views INTEGER,
  curve TEXT,                     -- JSON [[elapsed_ratio, audience_watch_ratio], ...]
  drop_at REAL, drop_scene INTEGER  -- steepest drop after the first second, as a share of the video and its scene
);
CREATE TABLE IF NOT EXISTS events (
  item_id INTEGER, at REAL, agent TEXT, level TEXT, message TEXT
);
CREATE TABLE IF NOT EXISTS llm_calls (
  at REAL, item_id INTEGER, agent TEXT, backend TEXT, model TEXT,
  input_tokens INTEGER, output_tokens INTEGER, cache_read_tokens INTEGER,
  cost_usd REAL,                  -- API-equivalent cost reported by Claude Code / computed for API
  duration_ms INTEGER, ok INTEGER, error TEXT
);
CREATE TABLE IF NOT EXISTS trends (
  video_id TEXT PRIMARY KEY, title TEXT, channel TEXT, published_at TEXT,
  duration_s INTEGER, views INTEGER, views_per_hour REAL, fetched_at REAL
);
CREATE TABLE IF NOT EXISTS refs (             -- reference videos the researcher studied (other channels: 30-day limit)
  video_id TEXT PRIMARY KEY, channel_id TEXT, title TEXT, channel TEXT, kind TEXT,
  duration_s INTEGER, views INTEGER, subs INTEGER, published_at TEXT, fetched_at REAL
);
"""

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(items)")}
    if "lang" not in cols:  # NULL = the original English video; "es", "pt"... = a dubbed version of parent_id
        con.execute("ALTER TABLE items ADD COLUMN lang TEXT")
    # YouTube API policy III.E.4: other channels' data (search results) may be kept at most 30 days
    con.execute("DELETE FROM trends WHERE fetched_at < ?", (time.time() - 30 * 86400,))
    con.execute("DELETE FROM refs WHERE fetched_at < ?", (time.time() - 30 * 86400,))
    con.commit()
    return con

def create_item(con, stage="brief", **fields):
    now = time.time()
    fields = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in fields.items()}
    cols = ["stage", "created_at", "updated_at", *fields]
    vals = [stage, now, now, *fields.values()]
    cur = con.execute(f"INSERT INTO items ({','.join(cols)}) VALUES ({','.join('?'*len(cols))})", vals)
    con.commit()
    return cur.lastrowid

def update_item(con, item_id, **fields):
    fields = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in fields.items()}
    fields["updated_at"] = time.time()
    sets = ",".join(f"{k}=?" for k in fields)
    con.execute(f"UPDATE items SET {sets} WHERE id=?", [*fields.values(), item_id])
    con.commit()
    _live()

def items_in(con, stage):
    return con.execute("SELECT * FROM items WHERE stage=? ORDER BY created_at", (stage,)).fetchall()

def log(con, item_id, agent, message, level="info"):
    con.execute("INSERT INTO events VALUES (?,?,?,?,?)", (item_id, time.time(), agent, level, message))
    con.commit()
    _live()

def _live():
    try:
        from . import sync
        sync.soon()
    except Exception:
        pass

def log_llm(con, **f):
    f.setdefault("at", time.time())
    cols = list(f)
    con.execute(f"INSERT INTO llm_calls ({','.join(cols)}) VALUES ({','.join('?'*len(cols))})", list(f.values()))
    con.commit()

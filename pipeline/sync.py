"""Pushes the dashboard snapshot to the Vercel-hosted dashboard after each run.
Needs WEB_SYNC_URL (e.g. https://your-app.vercel.app) and SYNC_TOKEN in .env; does nothing otherwise."""
import json, os, threading, time, urllib.request
from pathlib import Path
from . import state

NOW = Path(__file__).resolve().parent.parent / "data" / "now.json"
_lock = threading.Lock()
_last = 0.0
_pending = None

def push():
    url, token = os.getenv("WEB_SYNC_URL"), os.getenv("SYNC_TOKEN")
    if not (url and token):
        return False
    body = json.dumps(state.build(with_thumbs=True), default=str).encode()
    req = urllib.request.Request(url.rstrip("/") + "/api/push", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status == 200

def set_now(agent=None, item_id=None, text=None, **extra):
    """What the pipeline is doing this moment, shown live on the dashboard. set_now() clears it."""
    try:
        NOW.parent.mkdir(parents=True, exist_ok=True)
        if agent is None:
            NOW.unlink(missing_ok=True)
        else:
            prev = json.loads(NOW.read_text()) if NOW.exists() else {}
            run = extra.pop("run", None) or prev.get("run")
            NOW.write_text(json.dumps({"agent": agent, "item_id": item_id, "text": text, "since": time.time(),
                                       "run": run, **extra}))
    except Exception:
        pass
    soon()

def soon(min_gap=12):
    """Push a fresh snapshot in the background, at most every min_gap seconds (later calls are coalesced)."""
    global _last, _pending
    if not (os.getenv("WEB_SYNC_URL") and os.getenv("SYNC_TOKEN")) or os.getenv("FILMS_LIVE_SYNC") == "0":
        return
    with _lock:
        if _pending is not None:
            return
        wait = max(0.0, _last + min_gap - time.time())
        _pending = threading.Timer(wait, _bg)
        _pending.daemon = True
        _pending.start()

def _bg():
    global _last, _pending
    try:
        push()
    except Exception:
        pass  # live updates are best effort; the end-of-run push still happens
    finally:
        with _lock:
            _last, _pending = time.time(), None

if __name__ == "__main__":
    from . import config  # loads .env
    print("pushed" if push() else "WEB_SYNC_URL / SYNC_TOKEN not set")

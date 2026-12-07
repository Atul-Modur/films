"""Pushes the dashboard snapshot to the Vercel-hosted dashboard after each run.
Needs WEB_SYNC_URL (e.g. https://your-app.vercel.app) and SYNC_TOKEN in .env; does nothing otherwise."""
import json, os, urllib.request
from . import state

def push():
    url, token = os.getenv("WEB_SYNC_URL"), os.getenv("SYNC_TOKEN")
    if not (url and token):
        return False
    body = json.dumps(state.build(with_thumbs=True), default=str).encode()
    req = urllib.request.Request(url.rstrip("/") + "/api/push", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status == 200

if __name__ == "__main__":
    from . import config  # loads .env
    print("pushed" if push() else "WEB_SYNC_URL / SYNC_TOKEN not set")

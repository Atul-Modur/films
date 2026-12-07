"""One-time YouTube sign-in. Run:  .venv\\Scripts\\python -m pipeline.auth
A browser opens; pick the channel's Google account. The token is saved to token.json
and refreshed automatically after that."""
import os
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from . import config  # loads .env

ROOT = Path(__file__).resolve().parent.parent
TOKEN = ROOT / "token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]

def credentials(interactive=False):
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES) if TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json())
    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("YouTube not signed in: run `python -m pipeline.auth` once")
        secret = ROOT / os.getenv("YOUTUBE_OAUTH_CLIENT_FILE", "client_secret.json")
        creds = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES).run_local_server(port=0)
        TOKEN.write_text(creds.to_json())
    return creds

if __name__ == "__main__":
    from googleapiclient.discovery import build
    yt = build("youtube", "v3", credentials=credentials(interactive=True), cache_discovery=False)
    ch = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    print("Signed in to channel:", ch["snippet"]["title"])

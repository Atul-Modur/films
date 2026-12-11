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
CHANNEL_TOKENS = {"clips": ROOT / "token_clips.json"}   # other channels' sign-ins: python -m pipeline.auth clips
GMAIL_TOKEN = ROOT / "token_gmail.json"   # python -m pipeline.auth gmail: read-only inbox, for the +tiktok reference emails
GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]

def gmail_credentials(interactive=False):
    creds = Credentials.from_authorized_user_file(str(GMAIL_TOKEN), GMAIL_SCOPES) if GMAIL_TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        GMAIL_TOKEN.write_text(creds.to_json())
    if not creds or not creds.valid:
        if not interactive:
            return None
        secret = ROOT / os.getenv("YOUTUBE_OAUTH_CLIENT_FILE", "client_secret.json")
        creds = InstalledAppFlow.from_client_secrets_file(str(secret), GMAIL_SCOPES).run_local_server(port=0)
        GMAIL_TOKEN.write_text(creds.to_json())
    return creds

def credentials(interactive=False, channel=None):
    token = CHANNEL_TOKENS[channel] if channel else TOKEN
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token.write_text(creds.to_json())
    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("YouTube not signed in: run `python -m pipeline.auth"
                               + (f" {channel}" if channel else "") + "` once")
        secret = ROOT / os.getenv("YOUTUBE_OAUTH_CLIENT_FILE", "client_secret.json")
        creds = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES).run_local_server(port=0)
        token.write_text(creds.to_json())
    return creds

if __name__ == "__main__":
    import sys
    from googleapiclient.discovery import build
    channel = sys.argv[1] if len(sys.argv) > 1 else None   # e.g. "clips" for the second channel
    if channel == "gmail":
        print("Signing in Gmail (read-only): pick the curi0usm9nute account itself, not a brand account.")
        gm = build("gmail", "v1", credentials=gmail_credentials(interactive=True), cache_discovery=False)
        print("Gmail signed in:", gm.users().getProfile(userId="me").execute()["emailAddress"], "->", GMAIL_TOKEN.name)
        print("Now add it to GitHub (PowerShell):  Get-Content token_gmail.json -Raw | gh secret set GMAIL_TOKEN_JSON -R Atul-Modur/films")
        sys.exit(0)
    if channel:
        print(f"Signing in the '{channel}' channel: pick THAT channel's Google account / brand account.")
    yt = build("youtube", "v3", credentials=credentials(interactive=True, channel=channel), cache_discovery=False)
    ch = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    if channel and TOKEN.exists():  # never let a second channel's sign-in point at the main channel
        main = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
        main_id = main.channels().list(part="id", mine=True).execute()["items"][0]["id"]
        if ch["id"] == main_id:
            CHANNEL_TOKENS[channel].unlink(missing_ok=True)
            sys.exit(f"That sign-in picked {ch['snippet']['title']} (the main channel), so it was NOT saved. "
                     f"Run it again and pick the {channel} channel on the 'Choose an account or brand account' screen.")
    print("Signed in to channel:", ch["snippet"]["title"], "->", (CHANNEL_TOKENS[channel] if channel else TOKEN).name)

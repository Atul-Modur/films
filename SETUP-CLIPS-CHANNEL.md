# Second channel: gaming clips + brainrot stories

Code: `pipeline/clips/`. Settings: `clips.yaml`. It has its own database (`data/clips.db`), its own YouTube
sign-in (`token_clips.json`) and its own upload slots, so Curious Minute keeps running exactly as before.
The dashboard has a tab per channel plus an **All channels** tab.

## What it makes (3 a day by default)

- **Stories**: Claude writes a fast, weird story (real incidents told accurately, internet/Roblox legends
  labelled as legends, or fiction labelled as fiction). A Kokoro voice narrates it with big pop captions,
  emoji/meme pop-ups, punch-in zooms and sound effects, over gameplay footage. With no footage yet it uses a
  generated moving background, so the channel can start today.
- **Clips**: from allowed footage only. It finds the hype moments (loud spikes against the stream's normal
  level), transcribes them, Claude picks the funniest and plans the edit (hook text, zooms, meme pop-ups,
  sound effects, captions). The creator's credit stays on screen and in the description.

All sound effects are generated from scratch, and meme pop-ups are emoji + text, so nothing in the edit
belongs to someone else.

## The rule on footage (why there's an allowlist)

Clipping only works when the creator allows it. Every source in `clips.yaml` needs a permission record
(`own`, `clipping_program` or `written`) with proof, or the pipeline refuses it and says why on the dashboard.
Footage must be **files the creator shares for clippers** (most clipping programs give a Google Drive folder),
or your own recordings. It never downloads from YouTube, Twitch, TikTok or Kick pages: their terms forbid it
even when the creator is fine with clipping, and the pipeline blocks those links.

## Setup (about 15 minutes, once)

### 1. Make the YouTube channel
1. Sign in to YouTube with the Google account that should own it (a new Gmail, or a "brand account" channel
   under your existing account: youtube.com -> profile picture -> Settings -> **Add or manage your channel(s)**
   -> **Create a channel**).
2. Pick the name and handle. Then put the name in `clips.yaml` (`channel.name`, `channel.handle`).
3. In YouTube Studio -> Settings -> Channel -> Feature eligibility, verify the phone number (needed for
   uploads over 15 minutes and custom thumbnails; harmless to do now).

### 2. Sign the pipeline in to it (laptop, PowerShell, inside the Films folder)
The same Google Cloud project and `client_secret.json` as Curious Minute are reused, so there's nothing new to
create in Google Cloud. Uploads have their own daily allowance, so 3 more a day fits.
```
git pull
.venv\Scripts\python -m pipeline.auth clips
```
A browser opens: **choose the NEW channel's account** (if it's a brand account, pick it on the "Choose an
account or brand account" screen). Click Advanced -> Go to ... (unsafe) -> Allow, like before.
It prints `Signed in to channel: <name> -> token_clips.json`. Check the name is the new channel.

### 3. Give the token to GitHub
```
gh secret set YOUTUBE_TOKEN_CLIPS_JSON -R Atul-Modur/films < token_clips.json
```
That's all. The next clips run (around 4:40 PM, 8:40 PM and 4:40 AM California time) makes a video, and the
hourly run posts it in the next slot (11 AM, 3 PM, 7 PM).

### 4. Optional: footage
- **Your own gameplay** (best background for stories, and clips of your own funny moments): record Roblox
  with OBS or the Xbox Game Bar (Win+Alt+R), drop the files in a Google Drive folder, set the folder to
  "Anyone with the link: Viewer", and add it to `clips.yaml` as the `own` source.
- **Creators' clipping programs**: join a creator's program (their Discord, website or a clipping platform),
  copy the rules page link into `permission.proof`, their credit format into `credit`, any rules into
  `permission.rules`, and the Drive folder they share into `drive_folder`.
- Drive folders are listed with the Google Drive API: in Google Cloud (project films-516922) open
  **APIs & Services -> Library -> Google Drive API -> Enable**. Same API key, no billing.

## Things to know
- `publish.paused: true` in `clips.yaml` stops this channel's uploads only.
- YouTube can demonetise channels that post repetitive, mass-produced content ("inauthentic content").
  The mix of real clips with our edit and original stories helps; keep an eye on the channel's monetisation
  page if you apply for the Partner Program.
- Stories are marked as AI-made (synthetic voice) when uploaded; clips aren't, since they're real footage.

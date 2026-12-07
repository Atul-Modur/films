# Films: automated Shorts pipeline

Original animated "how things work" Shorts, made and posted automatically.
Plan: https://claude.ai/artifact/YaN2WbF5BoxBigBM7X9QEb

Stages: brief -> script -> producing -> review -> scheduled -> live -> done
(review can send a video back to the writer; the monitor can queue a rewrite)

| Agent | What it does | Uses |
|---|---|---|
| scout | finds trending short videos, writes briefs, adapts topic lanes | YouTube Data API key, Claude |
| writer | brief -> scene-by-scene script in the house style | Claude |
| producer | storyboard, free local voice (Kokoro), Remotion animation render | Claude, Node |
| reviewer | accuracy/policy/quality/originality gate | Claude |
| publisher | uploads with AI disclosure, max N per day in set hours | YouTube OAuth |
| monitor | views/retention at 24h/72h/7d, re-weights topics, queues rewrites | YouTube OAuth |

## One-time setup (Windows)

1. Install **Python 3.11+** (tick "Add to PATH") and **Node.js 20+ LTS**.
2. Install **Claude Code** and sign in: open PowerShell, run `npm install -g @anthropic-ai/claude-code`,
   then `claude` and log in with your Claude account. The pipeline uses your plan (no API key needed).
3. **Google Cloud** (free): create a project, enable *YouTube Data API v3* and *YouTube Analytics API*.
   - Credentials -> Create API key -> put it in `.env` as `YOUTUBE_API_KEY`.
   - OAuth consent screen -> External -> add your Google account as a test user.
   - Credentials -> OAuth client ID -> Desktop app -> Download JSON -> save it in this folder
     as `client_secret.json`.
4. In PowerShell in this folder:
   ```
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   cd render; npm install
   npm install-scripts approve esbuild   # npm 11+ only: allow esbuild's setup script
   npm rebuild esbuild
   npx remotion browser ensure           # downloads the headless browser used for rendering
   cd ..
   copy .env.example .env
   notepad .env      # fill YOUTUBE_API_KEY and DASHBOARD_PASSWORD
   ```
5. Sign the pipeline in to your YouTube channel (a browser opens):
   `.venv\Scripts\python -m pipeline.auth`
6. Test one tick: `.venv\Scripts\python -m pipeline.runner`
   (first run downloads the voice model, about 120 MB, and Remotion's browser)
7. Make it run by itself: `powershell -ExecutionPolicy Bypass -File scripts\install_task.ps1`
8. Dashboard: http://localhost:8080 (password from `.env`).

## Hosted dashboard on Vercel (free, reach it from anywhere)

The laptop still does all the work. After every run it sends a status snapshot to your
Vercel site, which keeps it in a free Upstash Redis database. Videos stay on the laptop.

1. Sign up at https://vercel.com (free Hobby plan).
2. Make a sync token in PowerShell: `[guid]::NewGuid().ToString('N')` and copy it.
3. Deploy the site:
   ```
   cd web
   npx vercel          # log in, accept the defaults to create the project
   ```
4. In the Vercel dashboard, open the project:
   - Storage -> Create Database -> Upstash Redis (free plan) -> connect it to this project.
   - Settings -> Environment Variables: add `DASHBOARD_PASSWORD` (your choice) and
     `SYNC_TOKEN` (the token from step 2).
5. Deploy for real: `npx vercel --prod` (still inside `web\`). Note the URL it prints.
6. In the laptop's `.env` set `WEB_SYNC_URL=https://<your-project>.vercel.app` and
   `SYNC_TOKEN=<same token>`. Test with `.venv\Scripts\python -m pipeline.sync`; it should say "pushed".

The hosted page updates every 15 minutes (each pipeline run). The header shows when the
laptop last synced, so if that gets old, the laptop is off or asleep.

## Things to know
- If rendering fails with an esbuild error, run the two esbuild lines from step 4 again
  inside `render\` (npm 11 blocks package setup scripts until you approve them).
- Upload privacy comes from `publish.privacy` in `config.yaml`. Since November 2, 2026 Google no longer
  forces uploads from unaudited API projects to private, so no audit is needed at 2 videos a day
  (default quota: 100 uploads and 100 searches a day). Videos uploaded before the switch stay private
  until you make them public in YouTube Studio; the dashboard's "Needs you" box lists them.
- Trend data about other channels' videos is deleted after 30 days (YouTube API policy).
- The laptop must be on and awake for the pipeline to run (set sleep to "Never" when plugged in).
- Claude usage counts against your Claude plan's limits; see the dashboard's Claude usage panel.
- Background music: drop royalty-free .mp3 files into `render/public/music/` (optional).
- Remotion is free for individuals and companies of up to 3 people.
- Change topics, voice, posting hours and limits in `config.yaml`.

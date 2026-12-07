# Run the pipeline on GitHub (free), not the laptop

GitHub runs the pipeline on its own machines on a schedule (`.github/workflows/pipeline.yml`):

| Run | When (California time) | What it does |
|---|---|---|
| produce | ~5-6 AM and ~9-10 AM | finds topics, writes, builds and renders **one** 3D video, reviews it |
| light | ~3-4 PM and ~7-8 PM | uploads a ready video (private, max 2/day), checks stats |

The repo is **public** (that's what makes the minutes unlimited and free). What stays private:
- Your keys and tokens: they live in GitHub secrets, which nobody can read, and GitHub hides them in logs.
- Everything the pipeline remembers (database, scripts, videos waiting to upload): saved **encrypted**
  with your `STATE_KEY` on the repo's `state` branch. Without the key it's unreadable noise.
- Run logs are public, so they only show counts. Watch the details on your dashboard.

## 0. Create the repo (github.com, once)

1. Go to https://github.com/new
2. Repository name: `films`. Choose **Public**. Leave "Add a README" and the rest off.
3. Click **Create repository**. Then tell Claude it's there; Claude pushes the code.

## 1. Get your Claude token (laptop, once)

1. Open **PowerShell**.
2. Run: `claude setup-token`
3. A browser opens: sign in with your Claude account and approve.
4. PowerShell prints a long token starting with `sk-ant-oat`. Copy it (select it, then right-click).
   Keep it secret: it lets anyone use your Claude plan. It lasts a year.

## 2. Make your YouTube sign-in last (Google Cloud, once)

While the Google app is in "Testing", YouTube sign-ins expire every 7 days, which would stop uploads.

1. Go to https://console.cloud.google.com/auth/audience and pick your Films project at the top.
2. First fill in the **Branding** page (left menu): App name `Curious Minute`, your support email,
   Application home page `https://github.com/Atul-Modur/films`, Privacy policy link
   `https://github.com/Atul-Modur/films/blob/main/PRIVACY.md`, your email as developer contact. Click **Save**.
3. Back on **Audience**, under **Publishing status**, click **Publish app**, then **Confirm**.
   (No review is needed for your own use. Google shows an "unverified app" warning when you sign in; that's expected.)
4. Sign in again so you get a long-lasting token. In PowerShell inside the Films folder:
   `.venv\Scripts\python -m pipeline.auth`
   Pick the Curious Minute account. On the "Google hasn't verified this app" screen click **Advanced -> Go to ... (unsafe)**, then allow.
5. Open `token.json` in the Films folder with Notepad. You'll copy all of it in the next step.

## 3. Dashboard link on Vercel (free, once)

This gives you a link like `https://curious-minute.vercel.app` that works from your phone. It's password protected.

1. Go to https://vercel.com/signup and choose **Continue with GitHub** (Hobby plan, free).
2. Click **Add New... -> Project**. Find `films` in the list and click **Import**
   (if it isn't listed, click **Adjust GitHub App Permissions** and give Vercel access to `films`).
3. On the setup screen:
   - **Root Directory**: click **Edit**, choose `web`, click **Continue**.
   - **Framework Preset**: Other.
   - Open **Environment Variables** and add two:
     - `DASHBOARD_PASSWORD` = a password you'll type to open the dashboard
     - `SYNC_TOKEN` = a new random string: in PowerShell run `[guid]::NewGuid().ToString('N')` and copy it.
       Keep it handy: it also goes into GitHub in step 4.
   - Click **Deploy** and wait for the confetti.
4. Add the free database: in the project, open the **Storage** tab -> **Create Database** ->
   **Upstash for Redis** -> free plan -> **Create** -> make sure it's connected to this project -> **Connect**.
5. Redeploy so it sees the database: **Deployments** tab -> the top one -> **...** -> **Redeploy**.
6. Optional, a nicer link: **Settings -> Domains** -> edit the `.vercel.app` name, e.g. `curious-minute.vercel.app`.
7. Copy your link (shown on the project page). That's your dashboard. It fills in after the first GitHub run.

If you already set up Vercel from the laptop earlier, skip this and reuse that URL and SYNC_TOKEN.

## 4. Paste the secrets into GitHub

1. Open your repo on github.com -> **Settings** (top tab) -> left side **Secrets and variables** -> **Actions**.
2. Click **New repository secret** once for each row below. Name must match exactly; paste the value; click **Add secret**.

| Name | Value |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | the `sk-ant-oat...` token from step 1 |
| `YOUTUBE_TOKEN_JSON` | everything inside `token.json` (Ctrl+A, Ctrl+C in Notepad) |
| `YOUTUBE_API_KEY` | the `YOUTUBE_API_KEY=` value from your `.env` |
| `WEB_SYNC_URL` | your Vercel link from step 3, e.g. `https://curious-minute.vercel.app` |
| `SYNC_TOKEN` | the same `SYNC_TOKEN` you gave Vercel in step 3 |
| `STATE_KEY` | a new random password: in PowerShell run `[guid]::NewGuid().ToString('N')` and copy what it prints. Also save it in your password manager; without it the saved state can't be opened. |

Optional: if you're not on California time, open the **Variables** tab on the same page ->
**New repository variable** -> Name `TZ`, Value e.g. `America/New_York`.

## 5. Test it

1. Repo -> **Actions** tab -> **pipeline** (left) -> **Run workflow** -> mode **produce** -> **Run workflow**.
2. It takes about 30-45 minutes. A green tick means it worked. Open your dashboard link: the video appears there, then uploads (private) in the next posting window.

## 6. Turn off the laptop schedule (so videos aren't made twice)

In PowerShell: `Unregister-ScheduledTask -TaskName FilmsPipeline -Confirm:$false`
(The local dashboard task, FilmsDashboard, can stay or go; the Vercel dashboard keeps updating from GitHub.)

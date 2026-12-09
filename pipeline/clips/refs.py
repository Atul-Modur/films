"""Atul's taste references: TikTok / YouTube Shorts links he emails to curi0usm9nute+tiktok@gmail.com.

Reads that inbox (Gmail, read-only scope, token_gmail.json from `python -m pipeline.auth gmail`),
pulls the links and his note out of each email, and looks each link up with the platform's public
oEmbed endpoint (caption, creator, thumbnail). Nothing is downloaded. When new references arrive,
Claude rewrites data/clips_taste.md: a short, concrete brief of what he likes, which every clips
prompt reads together with style_notes (see config.load)."""
import base64, json, re, time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent.parent
TASTE = ROOT / "data" / "clips_taste.md"          # Lag Spike Lore brief
TASTE_MAIN = ROOT / "data" / "curious_taste.md"   # Curious Minute brief (explainer references)
ALIAS = "curi0usm9nute+tiktok@gmail.com"
URL_RE = re.compile(r"https?://(?:[\w-]+\.)*(?:tiktok\.com|youtube\.com|youtu\.be)/[^\s<>\"')\]]+", re.I)
UA = {"User-Agent": "Mozilla/5.0 (compatible; films-pipeline/1.0)"}

SCHEMA = """CREATE TABLE IF NOT EXISTS refs (
  msg_id TEXT, url TEXT, note TEXT, subject TEXT, received REAL,
  title TEXT, author TEXT, thumb TEXT, platform TEXT, PRIMARY KEY (msg_id, url))"""


def _body(payload):
    """Plain text of a Gmail message (text/plain parts first, else stripped html)."""
    texts, htmls = [], []
    def walk(p):
        data = (p.get("body") or {}).get("data")
        if data:
            t = base64.urlsafe_b64decode(data + "==").decode("utf-8", "replace")
            (texts if p.get("mimeType") == "text/plain" else htmls if p.get("mimeType") == "text/html" else []).append(t)
        for c in p.get("parts") or []:
            walk(c)
    walk(payload)
    if texts:
        return "\n".join(texts)
    return re.sub(r"<[^>]+>", " ", "\n".join(htmls))


def _note(text):
    """His own words around the links, without quoted replies or signatures."""
    keep = []
    for line in text.splitlines():
        if line.startswith(">") or re.match(r"^(On .+wrote:|--\s*$|Sent from )", line.strip()):
            break
        keep.append(URL_RE.sub("", line).strip())
    return re.sub(r"\s+", " ", " ".join(keep)).strip()[:500]


def _clean(url):
    url = url.rstrip(".,;")
    try:  # vm.tiktok.com / youtu.be short links: follow to the real page (HEAD only, no video download)
        if re.search(r"//(vm|vt)\.tiktok\.com|//youtu\.be/|/t/", url):
            url = requests.head(url, allow_redirects=True, timeout=15, headers=UA).url
    except Exception:
        pass
    return url.split("?")[0] if "tiktok.com" in url else url


def oembed(url):
    """Public metadata only: {title, author, thumb, platform}."""
    if "tiktok.com" in url:
        api, platform = "https://www.tiktok.com/oembed", "tiktok"
    else:
        api, platform = "https://www.youtube.com/oembed", "youtube"
    try:
        r = requests.get(api, params={"url": url, "format": "json"}, timeout=20, headers=UA)
        j = r.json() if r.ok else {}
    except Exception:
        j = {}
    return {"title": (j.get("title") or "")[:500], "author": j.get("author_name") or "",
            "thumb": j.get("thumbnail_url") or "", "platform": platform}


def fetch(con, cfg):
    """Pick up new reference emails. Returns the number of new links."""
    con.execute(SCHEMA)
    from ..auth import gmail_credentials
    creds = gmail_credentials()
    if not creds:
        return 0
    from googleapiclient.discovery import build
    gm = build("gmail", "v1", credentials=creds, cache_discovery=False)
    seen = {r[0] for r in con.execute("SELECT DISTINCT msg_id FROM refs")}
    res = gm.users().messages().list(userId="me", q=f"{{to:{ALIAS} deliveredto:{ALIAS}}} newer_than:90d", maxResults=50).execute()
    new = 0
    for m in res.get("messages", []):
        if m["id"] in seen:
            continue
        msg = gm.users().messages().get(userId="me", id=m["id"], format="full").execute()
        heads = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}
        text = heads.get("subject", "") + "\n" + _body(msg["payload"])
        urls = list(dict.fromkeys(_clean(u) for u in URL_RE.findall(text)))
        note = _note(_body(msg["payload"]))
        received = int(msg.get("internalDate", 0)) / 1000
        if not urls:  # a note with no link still tells us something
            con.execute("INSERT OR IGNORE INTO refs VALUES (?,?,?,?,?,?,?,?,?)",
                        (m["id"], "", note, heads.get("subject", ""), received, "", "", "", "note"))
        for u in urls:
            meta = oembed(u)
            if not meta["author"]:  # TikTok's share sheet puts the creator in the subject: "<name> on TikTok"
                mm = re.match(r"(.+?) on TikTok", heads.get("subject", ""))
                meta["author"] = mm.group(1).strip() if mm else ""
            con.execute("INSERT OR IGNORE INTO refs VALUES (?,?,?,?,?,?,?,?,?)",
                        (m["id"], u, note, heads.get("subject", ""), received,
                         meta["title"], meta["author"], meta["thumb"], meta["platform"]))
            new += 1
        con.commit()
    if new:
        summarize(con, cfg)
    return new


def listing(con, n=40):
    con.execute(SCHEMA)
    return [dict(r) for r in con.execute("SELECT * FROM refs ORDER BY received DESC LIMIT ?", (n,))]


def summarize(con, cfg):
    """Claude sorts the references by channel and writes a short taste brief for each."""
    from .. import llm
    refs = listing(con)
    lines = [f"- [{r['platform']}] {r['author'] or '?'}: \"{(r['title'] or '(no caption)')[:400]}\""
             + (f"  | Atul's note: {r['note']}" if r["note"] else "") + (f"  | subject: {r['subject']}" if r["subject"] else "")
             for r in refs]
    prompt = f"""Atul runs two YouTube Shorts channels:
- Lag Spike Lore: game clips, memes, brainrot stories.
- Curious Minute: short 3D explainers of how everyday things work.
He emails videos he likes as references. Here they are, newest first (caption, creator, his note):
{chr(10).join(lines)}

Sort each reference to the channel it fits (his note wins if it names one). For each channel with at
least one reference, write a taste brief (max 10 bullets) for its writers and editors: the formats,
humour or hook style, pacing, caption style, sounds and topics the references share, and what to
copy in spirit (never copy a specific video, character or song). Be concrete; quote his notes.
Reply with JSON only: {{"lag_spike_lore": "markdown bullets or empty", "curious_minute": "markdown bullets or empty"}}"""
    try:
        raw = llm.ask(prompt, cfg, model_key="clips_writer", timeout=240)
        j = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    except Exception:
        return
    TASTE.parent.mkdir(parents=True, exist_ok=True)
    for path, key in ((TASTE, "lag_spike_lore"), (TASTE_MAIN, "curious_minute")):
        brief = str(j.get(key) or "").strip()
        if brief:
            path.write_text(f"Updated {time.strftime('%Y-%m-%d')} from the videos Atul sent.\n{brief}\n", encoding="utf-8")


def taste():
    return TASTE.read_text(encoding="utf-8") if TASTE.exists() else ""

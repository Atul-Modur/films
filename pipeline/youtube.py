"""Thin wrappers over the official YouTube Data API v3 (API key, read-only)."""
import os, re
from datetime import datetime, timedelta, timezone
from googleapiclient.discovery import build

def client():
    return build("youtube", "v3", developerKey=os.environ["YOUTUBE_API_KEY"], cache_discovery=False)

def _iso_dur(s):
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return None
    h, mi, se = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + se

def top_recent(yt, query, region, lookback_days, max_duration_s, n=25):
    """Search costs 100 quota units; videos.list costs 1."""
    after = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    res = yt.search().list(q=query, part="id", type="video", order="viewCount", videoDuration="short",
                           publishedAfter=after, regionCode=region, maxResults=n).execute()
    ids = [i["id"]["videoId"] for i in res.get("items", [])]
    if not ids:
        return []
    vids = yt.videos().list(id=",".join(ids), part="snippet,statistics,contentDetails").execute()
    now = datetime.now(timezone.utc)
    out = []
    for v in vids.get("items", []):
        dur = _iso_dur(v["contentDetails"].get("duration"))
        if not dur or dur > max_duration_s:
            continue
        pub = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        hours = max(1.0, (now - pub).total_seconds() / 3600)
        views = int(v["statistics"].get("viewCount", 0))
        out.append({"video_id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                    "published_at": v["snippet"]["publishedAt"], "duration_s": dur, "views": views,
                    "views_per_hour": views / hours, "query": query})
    return sorted(out, key=lambda x: -x["views_per_hour"])

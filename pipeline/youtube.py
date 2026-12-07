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

def _video_rows(yt, ids):
    """videos.list in batches of 50 (1 unit each). Public metadata only."""
    out = []
    for i in range(0, len(ids), 50):
        res = yt.videos().list(id=",".join(ids[i:i + 50]), part="snippet,statistics,contentDetails").execute()
        for v in res.get("items", []):
            sn, st = v["snippet"], v.get("statistics", {})
            out.append({"video_id": v["id"], "channel_id": sn["channelId"], "channel": sn["channelTitle"],
                        "title": sn["title"], "description": (sn.get("description") or "")[:400],
                        "tags": (sn.get("tags") or [])[:12], "published_at": sn["publishedAt"],
                        "duration_s": _iso_dur(v["contentDetails"].get("duration")) or 0,
                        "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0) or 0),
                        "comments": int(st.get("commentCount", 0) or 0),
                        "thumb": ((sn.get("thumbnails") or {}).get("high") or (sn.get("thumbnails") or {}).get("default") or {}).get("url")})
    return out

def search_videos(yt, query, days, duration="short", n=25, language="en"):
    """Most-viewed videos for a query published in the last `days` (search.list = 100 units)."""
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    res = yt.search().list(q=query, part="id", type="video", order="viewCount", videoDuration=duration,
                           publishedAfter=after, relevanceLanguage=language, maxResults=n).execute()
    return _video_rows(yt, [i["id"]["videoId"] for i in res.get("items", [])])

def channel_subs(yt, channel_ids):
    """{channel_id: (subscribers or None, uploads playlist id)} (channels.list = 1 unit per 50)."""
    out = {}
    ids = list(dict.fromkeys(channel_ids))
    for i in range(0, len(ids), 50):
        res = yt.channels().list(id=",".join(ids[i:i + 50]), part="statistics,contentDetails").execute()
        for c in res.get("items", []):
            st = c.get("statistics", {})
            subs = None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0) or 0)
            out[c["id"]] = (subs, c["contentDetails"]["relatedPlaylists"]["uploads"])
    return out

def recent_uploads(yt, uploads_playlist, n=15):
    """A channel's latest uploads (playlistItems.list = 1 unit)."""
    res = yt.playlistItems().list(playlistId=uploads_playlist, part="contentDetails", maxResults=n).execute()
    return _video_rows(yt, [i["contentDetails"]["videoId"] for i in res.get("items", [])])

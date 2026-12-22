"""YouTube snapshots. Persist public counters only. Keep owner reports out of logs and Pages."""
import json
import re
import os
from datetime import datetime, timedelta
from .discovery import IST, weights, candidates, fresh, next_slot


def snapshot(api, feed, now):
    stories = {s["youtube"]: s for s in feed["shorts"] if len(s.get("youtube") or "") == 11}
    taken, rows = [], []
    for start in range(0, len(stories), 50):
        ids = list(stories)[start:start+50]
        result = api.videos().list(part="snippet,status,statistics", id=",".join(ids)).execute()
        for video in result["items"]:
            status = video["status"]
            visible = status["privacyStatus"] == "public"
            stamp = video["snippet"]["publishedAt"] if visible else status.get("publishAt")
            if not stamp:
                continue
            when = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(IST)
            taken.append(when)
            if not visible:
                continue
            story = stories[video["id"]]
            stats = video.get("statistics", {})
            age = (now - when).total_seconds()/3600
            for window in (1, 7):
                if 24*window <= age < 24*window + 24 and "viewCount" in stats and "likeCount" in stats:
                    title = video["snippet"]["title"]
                    options = candidates(story)
                    story.setdefault("ytSamples", {}).setdefault(str(window), dict(
                        window=window, hours=round(age, 1), views=int(stats["viewCount"]),
                        likes=int(stats["likeCount"]), domain=story["domain"],
                        variant=options.index(title) if title in options else None))
            rows.extend(story.get("ytSamples", {}).values())
    return taken, weights(rows)


def owner_report():
    """Optional separate OAuth grant. Never publish non-public channel analytics."""
    if not os.environ.get("YT_ANALYTICS_OAUTH"):
        return {}
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from .mirror import verify
    creds = Credentials.from_authorized_user_info(json.loads(os.environ["YT_ANALYTICS_OAUTH"]))
    verify(build("youtube", "v3", credentials=creds))
    end = datetime.now(IST).date() - timedelta(days=2)
    result = build("youtubeAnalytics", "v2", credentials=creds).reports().query(
        ids="channel==MINE", startDate=str(end-timedelta(days=27)), endDate=str(end),
        dimensions="video", metrics="views,averageViewDuration,averageViewPercentage,subscribersGained",
        sort="-views", maxResults=100).execute()
    return {v: pct for v, views, seconds, pct, subs in result.get("rows", []) if views >= 100}


def choose(feed, now, taken, signals, trends=()):
    slot = next_slot(now, taken)
    if not slot or slot.date().isoformat() >= os.environ.get("YT_TRIAL_END", "9999-12-31"):
        return None, None
    options = [s for s in feed["shorts"] if s.get("youtube") == "queued" and s.get("ytAuto")
               and slot.timestamp() - 7*86400 <= s["added"] <= slot.timestamp() and fresh(s, slot)]
    if not options:
        return None, None
    def rank(s):
        copy = (s["hook"] + " " + s["text"]).casefold()
        trend = any(re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", copy) for t in trends)
        age = (slot.timestamp() - s["added"]) / 86400
        recent = sum(x["domain"] == s["domain"] and len(x.get("youtube") or "") == 11
                     and abs(x["added"] - slot.timestamp()) < 86400 for x in feed["shorts"])
        return signals.get(s["domain"], 0) - age - recent + int(trend)
    return max(options, key=rank), slot


def collect(api, feed, checkpoint):
    now = datetime.now(IST)
    before = json.dumps(feed)
    taken, signals = snapshot(api, feed, now)
    if before != json.dumps(feed):
        checkpoint(feed)
    try:
        retention = owner_report()
        for domain in {s["domain"] for s in feed["shorts"]}:
            values = [retention[s["youtube"]] for s in feed["shorts"]
                      if s["domain"] == domain and s.get("youtube") in retention]
            if len(values) >= 3:
                signals[domain] = signals.get(domain, 0) + min(1, sum(values)/len(values)/100)
    except Exception:
        print("::warning::Owner analytics unavailable. Using public statistics only.")
    return choose(feed, now, taken, signals, trending_india()), signals


def trending_india():
    """Match Indian trending searches to candidates only. External strings never enter copy."""
    from urllib.request import urlopen
    from xml.etree import ElementTree
    try:
        with urlopen("https://trends.google.com/trending/rss?geo=IN", timeout=5) as response:
            xml = ElementTree.fromstring(response.read(500000))
        return [e.text.strip().casefold() for e in xml.findall("./channel/item/title")
                if e.text and 4 <= len(e.text.strip()) <= 80]
    except (OSError, ValueError, ElementTree.ParseError):
        return []


def playlist(api, story, video_id):
    """Resolve the channel’s AI playlist by exact title unless explicitly mapped."""
    mapping = json.loads(os.environ.get("YT_PLAYLISTS") or "{}")
    target = mapping.get(story["domain"]) or mapping.get(story["group"])
    names = {"AI": "AI & Technology Explained | NewsInShorts", "World": "World Affairs | NewsInShorts",
             "Trending": "Trending on GitHub | NewsInShorts"}
    if not target and story["domain"] in names and "YT_PLAYLISTS" in os.environ and not os.environ["YT_PLAYLISTS"]:
        page = api.playlists().list(part="snippet", mine=True, maxResults=50).execute()
        matches = [item["id"] for item in page["items"]
                   if item["snippet"]["title"] == names[story["domain"]]]
        if len(matches) == 1:
            target = matches[0]
    if target:
        api.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": target, "resourceId": {"kind": "youtube#video", "videoId": video_id}
        }}).execute()

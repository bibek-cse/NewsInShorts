"""YouTube snapshots. Persist public counters only. Keep owner reports out of logs and Pages."""
import json
import re
import os
from datetime import datetime, timedelta
from .discovery import IST, weights, candidates, fresh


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
                        likes=int(stats["likeCount"]), domain=story["domain"], anime=bool(story.get("anime")),
                        variant=options.index(title) if title in options else None))
            rows.extend(story.get("ytSamples", {}).values())
    return taken, weights(rows)


def looks(feed):
    """One line that compares anime reels with real-footage reels after their first day, AI and Trending only."""
    from statistics import median
    groups = {True: [], False: []}
    for s in feed["shorts"]:
        x = (s.get("ytSamples") or {}).get("1")
        if x and "anime" in x and x["domain"] in ("AI", "Trending"):
            groups[x["anime"]].append(x["views"])
    if not all(groups.values()):
        return ""
    say = lambda k, name: f"{name}: {len(groups[k])} reels, median {median(groups[k]):.0f} views"
    return f"First-day views. {say(True, 'Anime')}. {say(False, 'Real footage')}." + ("" if min(map(len, groups.values())) >= 5 else " Too few to judge yet.")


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


def when(s, now, used):
    """The public time of a short: its audience's next free peak, or soon for news."""
    from . import slots
    at = slots.next_release(s["lang"], used, now.timestamp(), soon=s["domain"] == "World" or len(s["sources"]) > 1, audience=(s.get("yt") or {}).get("audience"))
    slot = at and now + timedelta(seconds=round(at - now.timestamp()))
    return slot if slot and slot.date().isoformat() < (os.environ.get("YT_TRIAL_END") or "9999-12-31") else None


def choose(feed, now, taken, signals, trends=()):
    """The next short to upload and its public time. growth.py sets the daily mix. English leads, a Hindi
    short gets its turn after a few English ones, and each one gets a peak window of its own audience."""
    from . import audience, growth, viral
    known = audience.learn(feed, now.timestamp())
    options = [s for s in feed["shorts"] if s.get("youtube") == "queued" and s.get("ytAuto") and fresh(s, now) and not growth.spent(s, feed)
               and not viral.doubled(s, feed, now.timestamp()) and not growth.enough(s, feed, now.timestamp())]
    used = [d.timestamp() for d in taken]
    day = now.timestamp() - 86400
    recent = [s for s in feed["shorts"] if s.get("ytAt", 0) > day]
    def rank(s):
        copy = (s["hook"] + " " + s["text"]).casefold()
        trend = any(re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", copy) for t in trends)
        topics = s.get("topics") or []
        lasting = "learn" in topics or "ranking" in topics          # people search for these for months, so waiting costs nothing
        age = 0 if lasting else max(0, now.timestamp() - s["added"]) / 86400
        return (signals.get(s["domain"], 0) + audience.score(known, topics, s["domain"]) + int(trend) + growth.need(s, recent) + min(2, s.get("heat", 0) / 30) - bool(s.get("preprint")) - age
                + (s["lang"] == "en") - (.4 if s["lang"] == "en" else 1.2) * sum(x["lang"] == s["lang"] for x in recent)
                - 2 * any(x.get("pair") and x.get("pair") == s.get("pair") for x in recent if now.timestamp() < x["ytAt"]))
    for s in sorted(options, key=rank, reverse=True):
        if slot := when(s, now, used):
            return s, slot
    return None, None


def collect(api, feed, checkpoint):
    """Times already taken on the channel, and what has worked so far."""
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
    return taken, signals, trending_now()


def trending_now():
    """What India, the US and the UK search for now. It only orders the queue; outside strings never enter copy."""
    from . import viral
    return [t["name"] for t in viral.trends() if len(t["name"]) >= 4]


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

"""What goes to YouTube, and in which mix, while the channel is small.

Five uploads a day is all a new channel gets, so no slot is spent on the same story twice. A story goes up in one
language. Its translation follows only when the first version did well. Every story still goes in the app in every language."""
import os

# Uploads a day in each lane. World news follows what people search for now (viral.py); lessons and tools are found for months.
MIX = {"World": 2, "lesson": 1, "AI": 1, "Trending": 1}
WINNER = 500                      # first-day views that earn a translation
ABROAD = {"hi": 1, "bn": 1}       # uploads a day in these languages. English leads: YouTube can dub it for the rest of the world
GOAL = 1000                       # subscribers


def lane(s):
    topics = s.get("topics") or []
    return "lesson" if "learn" in topics or "ranking" in topics else s.get("domain")


def languages():
    """The channel's languages, from the repository variable YT_LANGS, such as "hi" or "en,hi"."""
    asked = [x.strip() for x in os.environ.get("YT_LANGS", "").lower().split(",")]
    return [x for x in asked if x in ("en", "hi", "bn")] or ["en", "hi"]


def up(s):
    return bool(s.get("ytAt") or len(s.get("youtube") or "") == 11 or s.get("youtube") in ("sending", "uploaded"))


def at_home(s):
    """A story for viewers in India: about India, or a lesson people there search for in their own language."""
    return bool({"india", "learn"} & set(s.get("topics") or []))


def spent(s, feed):
    """True when this version should stay off YouTube: another language of the story is there and was no hit."""
    if s["lang"] not in languages():
        return True
    if s["lang"] != "en" and "en" in languages() and not at_home(s) and s.get("pair") and any(x.get("pair") == s["pair"] and x.get("lang") == "en" and x.get("youtube") == "queued" for x in feed["shorts"]):
        return True                     # the English version goes first: once a translation is up, the rest of the world would never see it
    others = [x for x in feed["shorts"] if x is not s and x.get("pair") and x.get("pair") == s.get("pair") and x.get("lang") != s["lang"] and up(x)]
    return bool(others) and not any(((x.get("ytSamples") or {}).get("1") or {}).get("views", 0) >= WINNER for x in others)


def enough(s, feed, now):
    """True when a language other than English already has its uploads for the day."""
    if s["lang"] not in ABROAD or "en" not in languages():
        return False
    return sum(x["lang"] == s["lang"] and now - 86400 < x.get("ytAt", 0) for x in feed["shorts"] if x is not s) >= ABROAD[s["lang"]]


def need(s, recent):
    """How much today's mix still wants this lane: positive while it is short, negative once it is full."""
    left = MIX.get(lane(s), 1) - sum(lane(x) == lane(s) for x in recent)
    return 1.5 * left if left > 0 else -4 + left


def progress(api):
    """One line about the goal, from the public counters."""
    try:
        n = api.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
        subs, views = int(n["subscriberCount"]), int(n["viewCount"])
    except (KeyError, IndexError, TypeError, ValueError):
        return ""
    return f"Subscribers: {subs:,} of {GOAL:,}. All views: {views:,}."

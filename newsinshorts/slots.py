"""Today's plan: 5 to 7 stories at irregular times, different every day.

The timer wakes the workflow several times an hour; this compares what the plan wants by now with what was made today.
Runs on its own (python3 newsinshorts/slots.py), so the check needs no installs."""
import hashlib, os, random, sys, time

EARLY = 150
FIRST, LAST, GAP = 7, 22, 2          # India time: posts fall between 7 am and 10 pm, at least 2 hours apart


def plan(day, salt=""):
    """(hours, minute delays) for one India-time date, like '2026-12-21'."""
    rng = random.Random(hashlib.sha256(f"{salt}|{day}".encode()).digest())
    count = rng.randint(5, 7)
    while True:
        hours = sorted(rng.sample(range(FIRST, LAST + 1), count))
        if all(b - a >= GAP for a, b in zip(hours, hours[1:])):
            break
    return hours, [rng.randint(0, 40) for _ in hours]


def now_india(t=None):
    return time.gmtime((time.time() if t is None else t) + 19800)


def decide(t=None, salt=""):
    """Whether this hour is a planned one, its minute, and today's hours."""
    n = now_india(t)
    hours, waits = plan(time.strftime("%Y-%m-%d", n), salt)
    return (n.tm_hour in hours), (waits[hours.index(n.tm_hour)] if n.tm_hour in hours else 0), hours


def due(editions, t=None, salt=""):
    """(make some now, how many, today's hours). GitHub starts timers late or skips them, so this counts what the
    plan should have made by now and what was made today, and catches up three stories at a time. It works
    EARLY minutes ahead: a skipped timer then costs nothing, because YouTube has its own public times."""
    now = time.time() if t is None else t
    n = now_india(now)
    day = time.strftime("%Y-%m-%d", n)
    hours, waits = plan(day, salt)
    want = sum(h * 60 + w <= n.tm_hour * 60 + n.tm_min + EARLY for h, w in zip(hours, waits)) if n.tm_hour * 60 + n.tm_min + EARLY >= FIRST * 60 else 0
    made = sum(time.strftime("%Y-%m-%d", now_india(e)) == day for e in editions)
    return want > made, min(3, max(0, want - made)), hours


# When each audience watches Shorts, as local-time release windows. Posts go out shortly before the peak,
# so a video is already being tested when the audience arrives. Clock changes (US and UK summer time) follow zoneinfo.
#   North and East India, Hindi and Bengali: morning commute, lunch, after work, prime time and late night (IST).
#   English: South India (IST), the UK (around lunch and early evening), the US East Coast (lunch, after work) and
#   a global window when the UK evening, the US morning and the Indian night overlap.
WINDOWS = {
    "hi": [("Asia/Kolkata", w) for w in [(7, 0, 8, 30), (9, 30, 10, 30), (12, 0, 13, 30), (15, 0, 16, 0), (17, 30, 19, 0), (20, 0, 21, 30), (22, 0, 23, 0)]],
    "en": [("Asia/Kolkata", w) for w in [(8, 0, 9, 0), (13, 0, 14, 0), (19, 0, 20, 30)]]
        + [("Europe/London", w) for w in [(11, 0, 12, 30), (17, 0, 18, 30)]]
        + [("America/New_York", w) for w in [(11, 0, 12, 0), (16, 0, 18, 0)]]
        + [("UTC", (14, 0, 15, 30))],
}
WINDOWS["bn"] = WINDOWS["hi"]
# English Shorts whose subject matters most to one part of the world (manager.py says which).
AUDIENCE = {
    "us": [("America/New_York", w) for w in [(7, 0, 8, 30), (11, 30, 13, 0), (16, 30, 20, 0)]],
    "uk": [("Europe/London", w) for w in [(7, 0, 8, 30), (12, 0, 13, 0), (16, 30, 20, 0)]],
    "europe": [("Europe/Berlin", w) for w in [(7, 0, 8, 30), (12, 0, 13, 30), (17, 0, 20, 0)]],
    "india": [("Asia/Kolkata", w) for w in [(8, 0, 9, 0), (13, 0, 14, 0), (18, 30, 21, 30)]],
    "asia": [("Asia/Singapore", w) for w in [(7, 30, 9, 0), (12, 0, 13, 30), (18, 0, 21, 0)]],
    "global": [("UTC", w) for w in [(13, 0, 16, 30), (18, 0, 21, 0)]],       # the UK and Europe after lunch or in the evening, the US awake, India's night
}


def release(lang, after=None, taken=(), rng=None):
    """A release time (Unix seconds) for a short in this language: a random minute inside one of the next free
    peak windows for its audience. A window already holding a short in the same language is skipped."""
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    rng = rng or random.Random()
    start = datetime.fromtimestamp((time.time() if after is None else after) + 20 * 60, timezone.utc)
    spans = []
    for zone, (h1, m1, h2, m2) in WINDOWS.get(lang, WINDOWS["en"]):
        z = ZoneInfo(zone)
        local = start.astimezone(z)
        for d in range(3):
            day = (local + timedelta(days=d)).date()
            a = datetime(day.year, day.month, day.day, h1, m1, tzinfo=z).timestamp()
            b = datetime(day.year, day.month, day.day, h2, m2, tzinfo=z).timestamp()
            a = max(a, start.timestamp())
            if b - a >= 10 * 60 and not any(a - 1800 <= t <= b + 1800 for t in taken):
                spans.append((a, b))
    spans.sort()
    a, b = rng.choice(spans[:3])       # one of the next three free windows, so the rhythm never repeats
    return int(rng.uniform(a, b))


PER_DAY, APART, AHEAD = 5, 2.25 * 3600, 16 * 3600      # five strong Shorts a day, spread out, and never planned far ahead: news must stay new


def next_release(lang, taken=(), after=None, gap=APART, per_day=PER_DAY, rng=None, soon=False, audience=None):
    """The next free YouTube time for a language: a random minute inside its audience's next peak window, at least
    two and a quarter hours from every other upload, and at most five a day. Every story still goes in the app.
    audience is the part of the world an English short matters to most. soon is for news: the first free time, except at night in India for Hindi and Bengali. None when the next hours are full."""
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    rng = rng or random.Random()
    now = time.time() if after is None else after
    if soon and lang == "en" and audience in AUDIENCE:        # news waits for its audience to be awake, but no longer than ten hours
        at = next_release(lang, taken, now, gap, per_day, rng, audience=audience)
        if at and at < now + 10 * 3600:
            return at
    first, last, spans = now + 25 * 60, now + AHEAD, []
    if soon:
        awake = lambda x: lang == "en" or now_india(x).tm_hour >= 6
        spans = [(x, x + 1800) for x in range(int(first), int(last), 1800) if awake(x)]
    for zone, (h1, m1, h2, m2) in [] if soon else (lang == "en" and AUDIENCE.get(audience)) or WINDOWS.get(lang, WINDOWS["en"]):
        z = ZoneInfo(zone)
        today = datetime.fromtimestamp(now, timezone.utc).astimezone(z).date()
        for d in range(3):
            day = today + timedelta(days=d)
            a = max(first, datetime(day.year, day.month, day.day, h1, m1, tzinfo=z).timestamp())
            b = min(last, datetime(day.year, day.month, day.day, h2, m2, tzinfo=z).timestamp())
            if b - a >= 300:
                spans.append((a, b))
    india = lambda x: time.strftime("%Y-%m-%d", now_india(x))
    for a, b in sorted(spans):
        free = [x for x in range(int(a), int(b), 60) if all(abs(x - k) >= gap for k in taken) and sum(india(k) == india(x) for k in taken) < per_day]
        if free:
            return rng.choice(free)


if __name__ == "__main__":
    import json
    from urllib.request import urlopen
    feed = f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', 'bibek-cse/NewsInShorts')}/gh-pages/feed.json"
    try:
        with urlopen(feed, timeout=30) as r:
            editions = json.load(r).get("editions", [])
    except (OSError, ValueError) as exc:
        print("Could not read the live feed:", type(exc).__name__)
        editions = []
    go, count, hours = due(editions, salt=os.environ.get("SLOT_SALT", ""))
    print(f"Today's posting hours (India time): {', '.join(f'{h}:00' for h in hours)}. Make now: {count if go else 0}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"go={'true' if go else 'false'}\n")
    sys.exit(0)

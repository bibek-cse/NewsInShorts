"""Today's posting plan: 3 to 7 stories at irregular times, different every day.

The timer wakes the workflow every hour; this decides whether this hour is one of today's slots.
Runs on its own (python3 newsinshorts/slots.py), so the hourly check needs no installs."""
import hashlib, os, random, sys, time

FIRST, LAST, GAP = 7, 22, 2          # India time: posts fall between 7 am and 10 pm, at least 2 hours apart


def plan(day, salt=""):
    """(hours, minute delays) for one India-time date, like '2026-12-21'."""
    rng = random.Random(hashlib.sha256(f"{salt}|{day}".encode()).digest())
    count = rng.randint(3, 7)
    while True:
        hours = sorted(rng.sample(range(FIRST, LAST + 1), count))
        if all(b - a >= GAP for a, b in zip(hours, hours[1:])):
            break
    return hours, [rng.randint(0, 40) for _ in hours]


def now_india(t=None):
    return time.gmtime((time.time() if t is None else t) + 19800)


def decide(t=None, salt=""):
    """Whether to post now, and how many minutes to wait first so posts do not land on the same minute."""
    n = now_india(t)
    hours, waits = plan(time.strftime("%Y-%m-%d", n), salt)
    return (n.tm_hour in hours), (waits[hours.index(n.tm_hour)] if n.tm_hour in hours else 0), hours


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


if __name__ == "__main__":
    go, wait, hours = decide(salt=os.environ.get("SLOT_SALT", ""))
    print(f"Today's posting hours (India time): {', '.join(f'{h}:00' for h in hours)}. Post now: {go}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"go={'true' if go else 'false'}\nwait={wait}\n")
    sys.exit(0)

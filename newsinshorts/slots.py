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


if __name__ == "__main__":
    go, wait, hours = decide(salt=os.environ.get("SLOT_SALT", ""))
    print(f"Today's posting hours (India time): {', '.join(f'{h}:00' for h in hours)}. Post now: {go}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"go={'true' if go else 'false'}\nwait={wait}\n")
    sys.exit(0)

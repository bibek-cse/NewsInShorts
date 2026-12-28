"""What viewers watched, learned from the first-day views of the channel's own Shorts.

With a few dozen videos most differences are luck. So each topic starts at zero and moves only as far as its evidence
allows, old results fade, and a topic that was hardly tried gets a small bonus. Before any of it counts, the learner has
to predict the channel's own videos, each one judged without its own result (works). Until then every score is 0.

A video is compared with others in its language and lane, so lessons, which are found for months, never lose their place
to news; growth.py alone sets the daily mix. The result is a nudge between -1 and 1: it orders stories that already
passed every source and fact check, and a story everybody reports still goes first."""
import math
import time

from .growth import lane

LEAST = 30                          # results before the learner may try
PRIOR = 4                           # a topic needs about four videos before half of its difference counts
HALF = 21 * 86400                   # a result counts half after three weeks
PLAIN = {"world", "trending", "repos", "ai"}      # on every story of a section, so they say nothing about the topic


def tags(topics, domain):
    return [t for t in dict.fromkeys(topics or []) if t not in PLAIN] or [domain]


def results(feed, now):
    """[(story, language, lane, doublings of views, weight, topics)] for videos with a first-day count."""
    out = []
    for s in feed.get("shorts", []):
        day = (s.get("ytSamples") or {}).get("1")
        if day and "views" in day:
            age = max(0, now - (s.get("ytAt") or s.get("added") or now))
            out.append((s.get("pair") or s.get("id"), s.get("lang", "en"), lane(s), math.log2(1 + day["views"]), .5 ** (age / HALF), tags(s.get("topics"), s.get("domain"))))
    return out


def shrunk(rows, toward):
    return (toward * PRIOR + sum(r[3] * r[4] for r in rows)) / (PRIOR + sum(r[4] for r in rows))


def usual(rows):
    """What a video in this language and lane normally gets."""
    every = sum(r[3] * r[4] for r in rows) / sum(r[4] for r in rows)
    langs = {x: shrunk([r for r in rows if r[1] == x], every) for x in {r[1] for r in rows}}
    lanes = {k: shrunk([r for r in rows if r[1:3] == k], langs[k[0]]) for k in {r[1:3] for r in rows}}
    return lambda lang, where: lanes.get((lang, where), langs.get(lang, every))


def effects(rows):
    """{topic: (effect, evidence)}. The effect is in doublings of views."""
    if not rows:
        return {}
    level, total = usual(rows), {}
    for _, lang, where, v, w, names in rows:
        for t in names:
            a, n = total.get(t, (0, 0))
            total[t] = a + w * (v - level(lang, where)), n + w
    return {t: (a / (n + PRIOR), n) for t, (a, n) in total.items()}


def works(rows):
    """True when topics learned from the other stories rank the videos better than luck would (about one chance in ten)."""
    if len(rows) < LEAST:
        return False
    from scipy.stats import spearmanr
    guess, real = [], []
    for r in rows:
        rest = [x for x in rows if x[0] != r[0]]
        if rest:
            guess.append(sum(effects(rest).get(t, (0, 0))[0] for t in r[5]) / len(r[5]))
            real.append(r[3] - usual(rest)(r[1], r[2]))
    if len(set(guess)) < 2 or len(set(real)) < 2:
        return False
    return spearmanr(guess, real)[0] > 1.28 / math.sqrt(len(guess) - 1)


def learn(feed, now=None):
    """What the queue may use: the effects once they are proven, else nothing."""
    rows = results(feed, now or time.time())
    return effects(rows) if works(rows) else {}


def score(known, topics, domain):
    """-1 to 1 for a story. 0 while nothing is known about the channel."""
    if not known:
        return 0.0
    names = tags(topics, domain)
    seen = [known.get(t, (0, 0)) for t in names]
    new = .3 / math.sqrt(1 + min(n for _, n in seen))
    return max(-1.0, min(1.0, .5 * sum(e for e, _ in seen) / len(seen) + new))


def report(feed, now=None, least=3):
    """One line for the run's summary."""
    rows = results(feed, now or time.time())
    if not rows:
        return ""
    if not works(rows):
        return f"Learning from viewers: {len(rows)} first-day results. Topics do not predict views yet, so they do not change the order."
    sure = sorted(((e, t) for t, (e, n) in effects(rows).items() if n >= least and abs(e) >= .2), reverse=True)
    up, down = [t for e, t in sure if e > 0][:3], [t for e, t in sure[::-1] if e < 0][:3]
    return "Learning from viewers is on." + (f" More watched: {', '.join(up)}." if up else "") + (f" Less: {', '.join(down)}." if down else "")

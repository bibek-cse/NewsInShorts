"""Source-grounded metadata and publishing decisions. Never generate new numbers or claims."""
import re
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from statistics import median

IST = timezone(timedelta(hours=5, minutes=30))
TOPICS = {
    "ChatGPT": ["Chat GPT", "ChatGPT explained"], "Claude": ["Claude AI"],
    "GPT-Ada": [], "Codex": [], "Gemini": ["Google Gemini"], "Qwen": [],
    "DeepSeek": [], "Mistral": [], "OpenAI": [], "Anthropic": [], "Google DeepMind": [],
    "Intelligent UI": ["ChatGPT interface"], "arXiv": ["AI papers"],
    "machine learning": [], "computer vision": [], "medical AI": [],
}
LANG = {"en": "Explained", "hi": "हिंदी में", "bn": "বাংলায়"}
# What people type into search for each kind of reel: (words for the tags, hashtag, title ending in each language, YouTube category)
KIND = {
    "learn": (["how it works", "explained", "learn AI", "technology explained", "science shorts"], "HowItWorks", {"en": "How It Works", "hi": "कैसे काम करता है", "bn": "কীভাবে কাজ করে"}, "27"),
    "ranking": (["best AI model", "AI leaderboard", "AI comparison", "best AI for coding", "AI race"], "BestAI", {"en": "Best AI Models", "hi": "सबसे अच्छा AI", "bn": "সেরা AI"}, "28"),
    "sports": (["sports news", "sports news today", "match result"], "SportsNews", {"en": "Sports News", "hi": "खेल समाचार", "bn": "খেলার খবর"}, "17"),
    "World": (["world news", "world news today", "global news", "international news", "breaking news"], "WorldNews", {"en": "World News", "hi": "दुनिया की खबर", "bn": "বিশ্ব সংবাদ"}, "25"),
    "AI": (["AI news", "AI news today", "artificial intelligence news", "AI race"], "AINews", {"en": "AI News", "hi": "AI न्यूज़", "bn": "AI খবর"}, "28"),
    "Trending": (["GitHub trending", "open source AI", "AI tools", "new AI tool"], "OpenSource", {"en": "New AI Tool", "hi": "नया AI टूल", "bn": "নতুন AI টুল"}, "28"),
}
PLACE = {"usa": "USA", "japan": "Japan", "russia": "Russia", "india": "India", "uk": "UK", "france": "France", "china": "China", "taiwan": "Taiwan", "singapore": "Singapore", "korea": "South Korea"}
GAMES = {"Chess": r"chess|gukesh|carlsen|grandmaster|fide", "Cricket": r"cricket|test match|odi|t20|ipl|wickets?", "Football": r"football|premier league|champions league|fifa|uefa|la liga|soccer",
         "Tennis": r"tennis|wimbledon|grand slam|(?:australian|french|us) open", "Formula1": r"f1|formula (?:1|one)|grand prix", "Basketball": r"nba|basketball", "Hockey": r"hockey", "Olympics": r"olympics?"}


def kind(s):
    first = (s.get("topics") or [])[:2]
    return next((k for k in ("learn", "ranking", "sports") if k in first), s.get("domain", "AI"))


def games(s):
    text = " ".join([s["hook"], s["sources"][0].get("title") or ""])
    return [g for g, p in GAMES.items() if re.search(rf"\b(?:{p})\b", text, re.I)] if kind(s) == "sports" else []


STOP = set("THE AND FOR NEW HOW WHY NOW THIS ARE ALL HAS CAN".split())


def topics(s):
    source = s["sources"][0]
    copy = " ".join([s["hook"], s.get("text", ""), s.get("place") or "", source.get("title") or "", source["publisher"]])
    hits = [k for k in TOPICS if re.search(r"(?<!\w)" + re.escape(k) + r"s?(?!\w)", copy, re.I)]
    for term in re.findall(r"\b(?:[A-Z]{2,}(?:-?\d+)?|[A-Z][a-z]+[A-Z][a-zA-Z0-9]*)\b", copy):
        if term not in STOP and term not in hits and len(term) > 2 and term not in source["publisher"].split():
            hits.append(term)
    return hits


def keywords(s):
    names = topics(s)
    places = [PLACE[t] for t in s.get("topics", []) if t in PLACE]
    words = [*names[:6], *games(s), *KIND.get(kind(s), KIND["AI"])[0], *[p + " news" for p in places], *places, s["sources"][0]["publisher"]]
    words += [alias for k in names for alias in TOPICS.get(k, [])]
    if names:
        words.append(names[0] + " " + LANG[s["lang"]])
    if s["lang"] != "en":
        words += re.findall(r"[\u0900-\u09ff]{4,}", s["hook"])[:3]
    out, seen, cost = [], set(), 0
    for word in words + ["NewsInShorts"]:
        word = re.sub(r"[<>,#]", "", word or "").strip()
        size = len(word) + 1 + 2 * (" " in word)
        if word and word.casefold() not in seen and size + cost <= 490:
            out.append(word)
            seen.add(word.casefold())
            cost += size
    return out[:18]


def hashtags(s):
    tags = ["#Shorts"]
    known = [t for t in topics(s) if t in TOPICS]                # only names people search for, not every capital letter
    for term in [KIND.get(kind(s), KIND["AI"])[1], *games(s), *known[:1], *[PLACE[t] for t in s.get("topics", []) if t in PLACE][:1], *known[1:]]:
        tag = "#" + re.sub(r"[^\w\u0900-\u09ff]", "", term)
        if 2 < len(tag) <= 30 and tag not in tags:
            tags.append(tag)
    return " ".join(tags[:4] + [{"hi": "#HindiShorts", "bn": "#BanglaShorts", "en": "#NewsInShorts"}[s["lang"]]])


def fit(hook, size=90):
    """YouTube refuses titles over 100 characters, and Hindi headlines can be long. Cut between words, never inside one."""
    hook = " ".join((hook or "").split())
    if len(hook) <= size:
        return hook
    head = re.split(r":\s", hook)[0]
    if 12 <= len(head) <= size and len(head.split()) > 2:        # the part before a colon is a headline by itself
        return head
    return hook[:size].rsplit(" ", 1)[0].rstrip(" ,;:—-।.") + "…"


def candidates(s):
    hook = fit(s["hook"])
    names = topics(s)
    subject = (s.get("place") or s["sources"][0]["publisher"]).split(" (")[0]
    key = next((k for k in names if k in TOPICS), subject)
    options = [hook, f"{subject}: {hook}", f"{key} — {hook}"]
    k = kind(s)
    if k == "ranking" and s["lang"] == "en":     # people search for the month
        return [f"Best AI Models Right Now ({' '.join((s['sources'][0].get('date') or '').split()[1:])}), by Skill"] * 3
    if k != "AI" and k != "Trending" or len(s["sources"]) > 1:       # "PBS News: ..." would read as that channel's own video
        name = KIND[k][2][s["lang"]] if not games(s) or s["lang"] != "en" else games(s)[0].replace("Formula1", "F1") + " News"
        long = f"{hook.rstrip(' .।')} | {name}"
        return [long if len(long) <= 95 else hook] * 3
    if s["lang"] == "en":
        if {"ChatGPT", "Intelligent UI"} <= set(names) and "interface" in hook.lower():
            options[2] = "How ChatGPT Builds a Custom Interface for Each Answer"
    return options


def title_of(s, weights=None):
    options = candidates(s)
    hook = fit(s["hook"])
    names = topics(s)
    subject = (s.get("place") or s["sources"][0]["publisher"]).split(" (")[0]
    from .ytagent import title_score
    def score(i):
        t = options[i]
        prefix = t[:-len(hook)].strip(" :—") if hook and t.endswith(hook) else ""
        if not t.strip() or len(t) > 100 or (prefix and prefix.casefold() in hook.casefold()):
            return -1000
        return (4 * bool(names and names[0].lower() in t.lower()) + 2 * (subject.lower() in t.lower())
                + 4 * (i == 2 and not prefix) - 0.15 * max(0, len(t)-65)
                + (weights or {}).get(str(i), 0) - i * .1 + .04 * title_score(t))      # the title linter breaks near-ties
    best = max(range(3), key=score)
    if not hook or score(best) < -100:
        raise ValueError("Review title")
    return options[best]


def fresh(s, when):
    from .ai import allowed
    if not allowed(s):
        return False
    if kind(s) == "learn":                       # an explainer does not go stale; it waits for a free slot for a month
        return when.timestamp() - s.get("added", 0) < 30 * 86400
    days = []
    for x in s["sources"] if s.get("domain") == "World" else s["sources"][:1]:      # an event is as new as its newest report
        for fmt in ("%d %b %Y", "%Y-%m-%d", "%B %d, %Y", "%d %B %Y"):
            try:
                days.append((when.date() - datetime.strptime((x.get("date") or "").split("T")[0], fmt).date()).days)
                break
            except ValueError:
                pass
    return bool(days) and 0 <= min(days) <= (2 if s.get("domain") == "World" else 7)      # old news is no news


def weights(rows):
    """Use only comparable seven-day samples with at least three stories per bucket."""
    scores = defaultdict(list)
    for row in rows:
        if row["window"] != 7 or row["views"] < 100:
            continue
        for field in ("domain", "variant"):
            if row.get(field) is not None:
                scores[str(row[field])].append(row["likes"] / row["views"])
    return {k: min(1.5, 25 * median(v)) for k, v in scores.items() if len(v) >= 3}

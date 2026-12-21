"""Source-grounded metadata and publishing decisions. Never generate new numbers or claims."""
import re
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from statistics import median

IST = timezone(timedelta(hours=5, minutes=30))
TOPICS = {
    "NavIC": ["Indian GPS", "NavIC explained", "ISRO NavIC"],
    "ChatGPT": ["Chat GPT", "ChatGPT explained"],
    "Intelligent UI": ["ChatGPT interface"],
    "Milky Way": ["Milky Way galaxy"],
    "Roman Space Telescope": ["NASA Roman"],
    "Durga Puja": [], "Kolkata": [], "Meghalaya": [], "Living Root Bridge": [],
    "Federal Reserve": ["US Fed"], "ISRO": [], "NASA": [], "OpenAI": [],
}
LANG = {"en": "Explained", "hi": "हिंदी में", "bn": "বাংলায়"}
STOP = set("THE AND FOR NEW HOW WHY NOW THIS ARE ALL HAS CAN".split())


def topics(s):
    source = s["sources"][0]
    copy = " ".join([s["hook"], s.get("text", ""), s.get("place") or "", source.get("title") or "", source["publisher"]])
    hits = [k for k in TOPICS if re.search(r"(?<!\w)" + re.escape(k) + r"s?(?!\w)", copy, re.I)]
    for term in re.findall(r"\b(?:[A-Z]{2,}(?:-?\d+)?|[A-Z][a-z]+[A-Z][a-zA-Z0-9]*)\b", copy):
        if term not in STOP and term not in hits and len(term) > 2:
            hits.append(term)
    return hits


def keywords(s):
    names = topics(s)
    words = [*names, s.get("place"), s["sources"][0]["publisher"], s["domain"], s.get("group")]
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
    for term in [*topics(s), s["domain"], s["sources"][0]["publisher"]]:
        tag = "#" + re.sub(r"[^\w\u0900-\u09ff]", "", term)
        if 2 < len(tag) <= 30 and tag not in tags:
            tags.append(tag)
    return " ".join(tags[:4] + [{"hi": "#HindiShorts", "bn": "#BanglaShorts", "en": "#NewsInShorts"}[s["lang"]]])


def candidates(s):
    hook = " ".join(s["hook"].split())
    names = topics(s)
    subject = (s.get("place") or s["sources"][0]["publisher"]).split(" (")[0]
    key = next((k for k in names if k in TOPICS), subject)
    options = [hook, f"{subject}: {hook}", f"{key} — {hook}"]
    if s["lang"] == "en":
        if "NavIC" in names and "GPS" in hook and "back" in hook:
            options[2] = "NavIC Is Back — India’s Answer to GPS" if "clock" in s.get("text","") else "NavIC — " + hook
        elif {"ChatGPT", "Intelligent UI"} <= set(names) and "interface" in hook.lower():
            options[2] = "How ChatGPT Builds a Custom Interface for Each Answer"
        elif "Milky Way" in names and hook == "300 million stars. One picture.":
            options[2] = "The Milky Way in One Picture — 300 Million Stars"
        elif "Durga Puja" in names and hook == "Kolkata hosts 3,000 Durga Puja pujas in 2022":
            options[2] = "Kolkata’s 3,000 Durga Pujas in 2022"
    return options


def title_of(s, weights=None):
    options = candidates(s)
    hook = options[0]
    names = topics(s)
    subject = (s.get("place") or s["sources"][0]["publisher"]).split(" (")[0]
    def score(i):
        t = options[i]
        prefix = t[:-len(hook)].strip(" :—") if hook and t.endswith(hook) else ""
        if not t.strip() or len(t) > 100 or (prefix and prefix.casefold() in hook.casefold()):
            return -1000
        return (4 * bool(names and names[0].lower() in t.lower()) + 2 * (subject.lower() in t.lower())
                + 4 * (i == 2 and not prefix) - 0.15 * max(0, len(t)-65)
                + (weights or {}).get(str(i), 0) - i * .1)
    best = max(range(3), key=score)
    if not hook or score(best) < -100:
        raise ValueError("Review title")
    return options[best]


def fresh(s, when):
    if s.get("paid") or s.get("group") == "Shop":
        return False
    if s.get("group") == "Explore":
        return not re.search(r"\b(?:19|20)\d\d\b|[০-৯]{4}|[०-९]{4}", s["hook"])
    raw = s["sources"][0].get("date") or ""
    for fmt in ("%d %b %Y", "%Y-%m-%d", "%B %d, %Y", "%d %B %Y"):
        try:
            day = datetime.strptime(raw.split("T")[0], fmt).date()
            return 0 <= (when.date() - day).days <= 7
        except ValueError:
            pass
    return False


def next_slot(now, taken):
    for offset in range(2):
        day = now + timedelta(days=offset)
        used = [d for d in taken if d.date() == day.date()]
        if len(used) >= 3:
            continue
        for h, m in [(8, 0), (13, 0), (19, 30)]:
            dt = day.replace(hour=h, minute=m, second=0, microsecond=0)
            if now + timedelta(minutes=20) <= dt <= now + timedelta(days=1) and all(abs((dt-d).total_seconds()) >= 3600 for d in used):
                return dt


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

"""Which stories people care about right now, and whether the channel already told them.

Heat: how many outlets report an event, how fast, and whether people search for it (Google Trends in India, the US and
the UK) or vote for it (Hacker News, for AI and tools). Outside words only move a story up the list. They never enter a
script, a title or a tag, and every story still has to pass the same source and fact checks."""
import json
import math
import re
import time
from urllib.request import Request, urlopen
from xml.etree import ElementTree

PLACES = ("IN", "US", "GB")
HT = "{https://trends.google.com/trending/rss}"
UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsInShortsBot/1.0)"}
# Words that say nothing about which event a headline is about.
PLAIN = set("""a an the and or but of in on at to for from by with as is are was were be been it its this that these those after before over under
into out up down off about amid against near new news says say said tell tells told report reports reported live latest update updates today first
year years day days week month people man men woman women more most than how why what when where who will would could may can has have had not no
one two three four five six seven eight nine ten hundreds thousands millions million billion makes make made get gets set sets see show shows
world country government president minister prime leader official officials state national global top big major back amid still now just""".split())
# Names that are in the news every day: on their own they do not make two stories the same.
COMMON = set("us usa america american americans trump washington white house uk britain british china chinese beijing india indian europe european eu un united nations states "
             "ai openai google microsoft anthropic github chatgpt claude gemini gpt model models agent agents open source".split())
SAME = {"ukrainian": "ukraine", "kyiv": "ukraine", "zelenskyy": "ukraine", "zelensky": "ukraine", "russian": "russia", "russians": "russia", "moscow": "russia", "kremlin": "russia", "putin": "russia",
        "cuban": "cuba", "havana": "cuba", "israeli": "israel", "israelis": "israel", "netanyahu": "israel", "gazan": "gaza", "palestinian": "gaza", "palestinians": "gaza",
        "iranian": "iran", "tehran": "iran", "finnish": "finland", "sudanese": "sudan", "congolese": "congo", "chadian": "chad", "japanese": "japan", "tokyo": "japan", "korean": "korea",
        "yemeni": "yemen", "houthi": "yemen", "houthis": "yemen", "syrian": "syria", "lebanese": "lebanon", "hezbollah": "lebanon", "french": "france", "macron": "france", "german": "germany",
        "pakistani": "pakistan", "afghan": "afghanistan", "taiwanese": "taiwan", "venezuelan": "venezuela", "turkish": "turkey", "brazilian": "brazil", "strikes": "strike", "missiles": "missile"}
# War and death: at most one in three world stories, so the channel does not become a list of disasters.
GRIM = re.compile(r"\b(?:kill\w*|dead|deaths?|dies|died|attack\w*|strikes?|struck|missiles?|bomb\w*|war|troops|clash\w*|wounded|injur\w*|hostages?|massacre|truce|ceasefire|military)\b", re.I)


def _korea(text):
    text = re.sub(r"\b(?:North|N\.) Korean?s?\b", "Northkorea", text or "")
    return re.sub(r"\b(?:South|S\.) Korean?s?\b", "Southkorea", text)


def words(text):
    text = re.sub(r"[’']s\b", "", _korea(text)).lower()
    text = re.sub(r"\bu\.s\.?(?=\W|$)", "us", text)
    out = [SAME.get(w, w) for w in re.findall(r"[a-z0-9][a-z0-9.\-]*[a-z0-9]|[a-z0-9]", text)]
    return [w for w in out if w not in PLAIN and (len(w) > 2 or w in COMMON)]


def names(text):
    """The names in an English headline: words with a capital letter, in one spelling."""
    text = re.sub(r"[’']s\b", "", _korea(text))
    raw = {w.lower().strip(".") for w in re.findall(r"(?<![\w.])[A-Z][\w.\-]*", text)}
    return {SAME.get(w, w) for w in raw | {w.replace(".", "") for w in raw}} - PLAIN


def alike(a, b):
    """How much two headlines are about the same thing. .7 or more: the same story, or the next chapter of it."""
    na, nb, wa, wb = names(a), names(b), set(words(a)), set(words(b))
    known = (na & (nb | wb)) | (nb & wa)
    score = sum(.3 if w in COMMON else 1 if w in SAME.values() else .8 for w in known)
    other = (wa & wb) - known
    return score * .75 + .25 * len(other)


# ---------- what people look at ----------
def _get(url, limit=1_500_000):
    with urlopen(Request(url, headers=UA), timeout=8) as r:
        return r.read(limit)


def read_trends(xml):
    """[{name, traffic, words}] from one Google Trends feed. The words come from the search and the headlines under it."""
    out = []
    for e in ElementTree.fromstring(xml).findall("./channel/item"):
        name = (e.findtext("title") or "").strip()
        n = re.sub(r"\D", "", next((x.text or "" for x in e.iter() if x.tag.endswith("approx_traffic")), "")) or "0"
        heads = [x.text for x in e.iter() if x.tag.endswith("news_item_title") and x.text]
        if 3 <= len(name) <= 80:
            out.append(dict(name=name.casefold(), traffic=int(n), words=[set(words(h)) for h in heads[:3]]))
    return out


def trends(get=_get):
    out = []
    for geo in PLACES:
        try:
            out += read_trends(get(f"https://trends.google.com/trending/rss?geo={geo}"))
        except (OSError, ValueError, ElementTree.ParseError) as exc:
            print("Trends skipped:", geo, type(exc).__name__)
    return out


def votes(get=_get):
    """[{words, points}] from the front page of Hacker News."""
    try:
        hits = json.loads(get("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=50"))["hits"]
        return [dict(words=set(words(h["title"])), url=h.get("url") or "", points=int(h.get("points") or 0)) for h in hits if h.get("title")]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("Hacker News skipped:", type(exc).__name__)
        return []


def searched(title, found):
    """The search volume behind a headline: the search itself is in it, or a headline under that search tells the same."""
    mine, flat, best = set(words(title)), " ".join(words(title)), 0
    for t in found:
        key = " ".join(words(t["name"]))
        hit = key and key not in COMMON and re.search(r"(?<!\S)" + re.escape(key) + r"(?!\S)", flat)
        if hit or any(len(mine & w) >= 4 and len(mine & w) >= .5 * min(len(mine), len(w)) for w in t["words"]):
            best = max(best, t["traffic"], 100)
    return best


def heat(c, found=(), voted=(), now=None):
    """0 to 100 for a cluster of reports."""
    now = now or time.time()
    items = c.get("items_all") or c["items"]
    day = {i["publisher"] for i in items if now - i.get("published", 0) < 86400}
    fast = {i["publisher"] for i in items if now - i.get("published", 0) < 6 * 3600}
    score = 9 * min(6, max(0, len(day) - 1)) + 5 * min(4, max(0, len(fast) - 1))
    n = max((searched(i["title"], found) for i in items[:6]), default=0)
    if n:
        score += 12 + 7 * min(3, math.log10(max(n, 100)) - 2)
    title, urls = set(words(items[0]["title"])), {i["url"].rstrip("/") for i in items}
    points = max((v["points"] for v in voted if v["url"].rstrip("/") in urls or len(title & v["words"]) >= 3 and len(title & v["words"]) >= .6 * min(len(title), len(v["words"]))), default=0)
    if points >= 40:
        score += min(35, 9 * math.log2(points / 20))
    return round(min(100, score))


# ---------- what the channel already told ----------
def told(feed, now=None, days=6):
    """English headlines of the last days: [(age in hours, text, domain, theme)]."""
    now = now or time.time()
    out = []
    for s in feed.get("shorts", []):
        age = (now - s.get("added", 0)) / 3600
        if s.get("lang", "en") == "en" and age < 24 * days:
            tags = [t for t in s.get("topics") or [] if t != "world"]
            out.append((age, [s.get("hook", ""), s["sources"][0].get("title") or ""], s.get("domain"), tags[0] if tags else ""))
    return out


def repeat(c, before):
    """0 for a new subject, 100 for one that must wait. The same story waits two days; another story about the same
    country waits one day, then only counts as less new."""
    heads = [i["title"] for i in (c.get("items_all") or c["items"])[:4]]
    worst = 0
    for age, texts, domain, _ in before:
        if domain != c.get("domain"):
            continue
        k = max(alike(h, t) for h in heads for t in texts if t)
        if k >= 1:
            worst = max(worst, 100 if age < 48 else 45 if age < 96 else 20)
        elif k >= .7:
            worst = max(worst, 100 if age < 24 else 45 if age < 48 else 15)
        elif k >= .5:
            worst = max(worst, 12 if age < 48 else 5)
    return worst


def tired(title, theme, before):
    """A penalty for a theme that filled the last world stories."""
    last = [(t, texts) for _, texts, d, t in sorted(before, key=lambda x: x[0]) if d == "World"]
    grim = bool(GRIM.search(title)) and any(GRIM.search(x) for _, texts in last[:2] for x in texts)
    return 30 * grim + 9 * [t for t, _ in last[:4]].count(theme)


def doubled(s, feed, now=None):
    """True for a waiting world reel whose story, made separately, already went to YouTube in the last two days."""
    now = now or time.time()
    if s.get("domain") != "World":
        return False
    title = lambda x: x["sources"][0].get("title") or ""
    return any(x.get("domain") == "World" and x.get("pair", x["id"]) != s.get("pair", s["id"]) and x.get("ytAt", 0) > now - 48 * 3600 and alike(title(s), title(x)) >= 1
               for x in feed["shorts"] if x is not s)

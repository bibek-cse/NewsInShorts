"""Source registry, safe fetching, discovery and story clustering."""
import os
import calendar, html, re, time
from functools import lru_cache
from urllib.parse import urljoin, urlsplit
import yaml
from . import ROOT, ai, db

UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsInShortsBot/1.0; news summaries with attribution)"}


@lru_cache(1)
def registry():
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))


@lru_cache(1)
def weekly():
    """The settings of the weekly video: presenter, fact checkers, lessons and questions."""
    return yaml.safe_load((ROOT / "config" / "weekly.yaml").read_text(encoding="utf-8"))


def all_sources():
    return [dict(s, domain=d) for d, ss in registry()["domains"].items() for s in ss] + [dict(s, domain="Check", agency=True, learn=True) for s in weekly()["checks"]]


def polled():
    """Sources with a feed. The others are reference pages for the explainers."""
    return [s for s in all_sources() if not s.get("learn")]


def publishers():
    """Every outlet we follow and its hosts. The app shows only stories from these."""
    out = {}
    for s in all_sources():
        if s["domain"] == "Check":                  # these belong to the weekly video only
            continue
        rows = out.setdefault(s["name"], [])
        rows += [h for h in s["hosts"] if h not in rows]
    return out


def group_of(domain):
    return domain if domain in ai.SECTIONS else None


def agency(url):
    """A news outlet rather than an official body: its stories need a second outlet."""
    src = source_for(url)
    return bool(src and src.get("agency"))


# GitHub: new repositories that look like tools, models or agents. Licences, lists and jokes are not stories.
NOT_A_TOOL = re.compile(r"\b(?:licen[cs]e|awesome\w*|curated (?:list|collection|factory)|trading bots?|casino|betting|uncensored|nsfw|jailbreak\w*|crack\w*|pirac\w*|cheat\w*|airdrop|crypto ?wallet|meme ?coin|homework|tutorial list)\b", re.I)


def github_url(s):
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 14 * 86400))
    return f"https://api.github.com/search/repositories?q=created:%3E{since}+stars:%3E{int(s.get('min_stars', 300))}&sort=stars&order=desc&per_page=40"


def source_url(s):
    return github_url(s) if s.get("api") == "github" else s.get("feed") or s["listing"]


def owners(url):
    """Every registered source this URL belongs to. BBC News, for one, is followed for world news and for technology."""
    try:
        p = urlsplit(url)
        host, port = (p.hostname or "").lower(), p.port
    except ValueError:
        return []
    if p.scheme != "https" or p.username or port not in (None, 443):
        return []
    return [s for s in all_sources() if any(host == h or host.endswith("." + h) for h in s["hosts"])]


def source_for(url, domain=None):
    """The registered source that owns this URL, or None. This is the SSRF guard."""
    return next((s for s in owners(url) if domain in (None, s["domain"])), None)


def fetch(url, limit=8_000_000):
    import httpx
    with httpx.Client(headers=UA, timeout=30) as c:
        for _ in range(5):
            if not source_for(url):
                raise ValueError(f"Not an official source in sources.yaml: {url}")
            # The search API allows 10 anonymous calls a minute per address, which shared runners use up.
            # The workflow token goes only to api.github.com, checked again after every redirect.
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            auth = {"Authorization": "Bearer " + token} if token and urlsplit(url).hostname == "api.github.com" else {}
            with c.stream("GET", url, headers=auth) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                r.raise_for_status()
                body = b""
                for part in r.iter_bytes():
                    body += part
                    if len(body) > limit:
                        break
                return url, body
    raise ValueError("Too many redirects")


def fetch_again(url):
    """fetch(), with a second try after a timeout or a busy server."""
    import httpx
    for attempt in range(2):
        try:
            return fetch(url)
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            code = getattr(getattr(exc, "response", None), "status_code", 599)
            if attempt or code < 500 and code != 429:
                raise
            time.sleep(4)


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def loose_date(s):
    """Some feeds (RBI) leave out the time zone, which the strict parser rejects."""
    from email.utils import parsedate_tz
    t = parsedate_tz(s or "")
    return t[:9] if t else None


def read_source(s, body, base):
    """Accept new arXiv submissions and dated posts from the publisher we fetched."""
    out = []
    if s.get("api") == "github":
        import json
        for repo in json.loads(body).get("items", [])[:40]:
            about = clean(repo.get("description") or "")
            if repo.get("fork") or repo.get("archived") or len(about.split()) < 5 or NOT_A_TOOL.search(about + " " + repo["full_name"]):
                continue
            ts = time.strptime(repo["created_at"][:19], "%Y-%m-%dT%H:%M:%S")
            out.append(dict(url=repo["html_url"], title=f"{repo['name']}: {about}"[:200],
                            summary=(about + " Topics: " + ", ".join(repo.get("topics") or []))[:600], published=calendar.timegm(ts)))
    elif s.get("feed"):
        import feedparser
        doc = feedparser.parse(body)
        for e in doc.entries[:120 if s["name"] == "arXiv" else 40]:
            ts = e.get("published_parsed") or e.get("updated_parsed") or loose_date(e.get("published") or e.get("updated"))
            url = e.get("link", "").split("#")[0]
            title = clean(e.get("title"))
            summary = clean(e.get("summary"))
            if s["name"] == "arXiv":
                if not re.fullmatch(r"https://arxiv\.org/abs/\d{4}\.\d{4,5}(?:v1)?", url):
                    continue
                announcement = e.get("arxiv_announce_type") or ""
                if announcement not in ("new", "cross") or not ts:
                    continue
                summary = re.sub(r"^arXiv:.*?Abstract:\s*", "", summary, flags=re.I)
            if s["name"] == "Hugging Face" and not re.fullmatch(r"https://huggingface\.co/blog/[\w-]+", url):
                continue  # individual accounts can publish community posts
            if url and ts:
                out.append(dict(url=url, title=title, summary=summary[:600], published=calendar.timegm(ts)))
    else:
        # Anthropic also puts model releases at the site root. Anchor on the
        # dated article card, never use the navbar or the complete link text.
        from lxml import html as LH
        doc = LH.fromstring(body.decode("utf-8", errors="replace"))
        for el in doc.xpath("//main//a[@href][.//h2 or .//h3 or .//h4 or parent::h3 or parent::h2]")[:45]:
            cards = el.xpath("ancestor::article[1] | parent::div[./header/time]")
            if not cards:
                continue
            article = cards[-1]
            stamp = article.xpath(".//time")
            if not stamp:
                continue
            raw = stamp[0].get("datetime") or clean(stamp[0].text_content())
            for fmt in ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d"):
                try:
                    timestamp = calendar.timegm(time.strptime(raw.split("T")[0], fmt))
                    break
                except ValueError:
                    continue
            else:
                continue
            title = clean((el.xpath(".//h2|.//h3|.//h4") or [el])[0].text_content())
            out.append(dict(url=urljoin(base, el.get("href")).split("#")[0], title=title,
                            summary=clean(" ".join(el.xpath(".//p//text()")))[:600], published=timestamp))
    now, seen, result = time.time(), set(), []
    for i in out:
        key = ai.canonical(i["url"])
        if s["name"] not in {o["name"] for o in owners(i["url"])} or key in seen:
            continue
        if not ai.relevant(i["title"], i["summary"], s["domain"]) or sensitive(i["title"] + " " + i["summary"], s["domain"] == "World" and ai.sport(i["title"], i["summary"])):
            continue
        seen.add(key)
        result.append(dict(i, domain=s["domain"], publisher=s["name"], seen=now))
    return result


def discover(log=print):
    days, new, report = registry().get("max_age_days", 5), [], []
    for s in polled():
        try:
            base, body = fetch(source_url(s))
            items = read_source(s, body, base)
            age = s.get("max_age_days", days)
            fresh = [i for i in items if i["published"] and time.time() - age * 86400 < i["published"] < time.time() + 300]
            new.extend(fresh)
            report.append(dict(source=s["name"], domain=s["domain"], ok=True, items=len(items), fresh=len(fresh)))
        except Exception as e:
            report.append(dict(source=s["name"], domain=s["domain"], ok=False, error=f"{type(e).__name__}: {e}"[:160]))
        log(report[-1])
    return db.add_items(new), report


def cluster(items, threshold=0.3):
    """Group reports of the same event. Average-link, so one shared word cannot chain stories together."""
    if not items:
        return []
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    docs = [f"{i['title']} {i['title']} {i['summary']}" for i in items]
    X = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w[\w\-]+\b").fit_transform(docs)
    S = (X @ X.T).toarray()
    ts = np.array([i["published"] for i in items])
    S[np.abs(ts[:, None] - ts[None]) > 4 * 86400] = 0
    if len(items) == 1:
        groups = [[0]]
    else:
        from sklearn.cluster import AgglomerativeClustering
        d = np.clip(1 - S, 0, None); np.fill_diagonal(d, 0)
        marks = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average", distance_threshold=1 - threshold).fit_predict(d)
        groups = [list(np.flatnonzero(marks == m)) for m in dict.fromkeys(marks)]
    out = []
    for g in groups:
        m = sorted((items[i] for i in g), key=lambda i: -i["published"])
        pubs = {i["publisher"] for i in m}
        age = (time.time() - m[0]["published"]) / 86400
        text = " ".join(i["title"] + " " + i["summary"] for i in m)
        score = 40 * max(0, 1 - age / 5) + 25 * min(2, len(pubs) - 1) + 10 * bool(re.search(r"\d", text)) \
            + 15 * bool(re.search(r"\b(first|new|record|largest|launch\w*|discover\w*|reveal\w*|restor\w*|approv\w*|success\w*)\b", text, re.I))
        score -= 30 * bool(re.search(r"\b(vacanc|tender|recruit|auction|meeting|webinar|newsletter|solicitation|apod|appoint|performance data|volume|data report)", text, re.I))
        out.append(dict(domain=m[0]["domain"], title=m[0]["title"], items=m[:4], items_all=m, publishers=sorted(pubs), score=round(max(0, min(100, score)))))
    return sorted(out, key=lambda c: -c["score"])


# Never automated: crimes against private people, and anything where a mistake could hurt someone.
SENSITIVE = r"\b(rap(e|ed|ist)|sexual\w*|molest\w*|suicide|self-harm|murder\w*|stabb\w*|minor (girl|boy)|teen(ager)?s?|pocso|accused|arrest\w*|alleg\w*|(?<!foreign )(?<!external )(?<!world )(?<!public )affairs?|divorce|true crime|\d+[- ]year[- ]old)\b|दुष्कर्म|रेप|बलात्कार|आत्महत्या|खुदकुशी|हत्या|चाकू|गिरफ्तार|आरोपी|नाबालिग|तलाक|(बच्ची|बच्चे|बच्चा|मासूम|छात्रा?).{0,60}(मौत|शव)|(मौत|शव).{0,60}(बच्ची|बच्चे|बच्चा|मासूम|छात्रा?)"


def sensitive(text, sport=False):
    """Sports pages give every player's age, so an age alone does not stop a sports story."""
    return re.search(SENSITIVE, re.sub(r"\b\d+[- ]year[- ]old\b|\bteen(?:ager)?s?\b", "", text, flags=re.I) if sport else text, re.I)


def topics(per_domain=8, skip=()):
    """Ranked story clusters for each section. Reserve space for both research and announcements.

    A cluster made only of news outlets needs at least two different outlets, so no event rests on one
    outlet's report. This holds for world news, sport and the technology press."""
    used = {ai.canonical(u) for u in db.used_urls() | set(skip)}
    buckets = {}
    now = time.time()
    days = registry().get("max_age_days", 5)
    for row in db.recent(14):
        if row["domain"] != "Trending" and row["published"] < now - days * 86400:
            continue
        if row["published"] > now + 300 or not ai.allowed(row) or ai.canonical(row["url"]) in used:
            continue
        found = ai.topics(row["title"], row["summary"], row["url"], row["domain"])
        tag = "sports" if "sports" in found else found[0]
        bucket = buckets.setdefault((row["domain"], row["publisher"], tag), [])
        if len(bucket) < 8:
            bucket.append(row)
    out = {}
    for domain in ai.SECTIONS:
        rows = [item for (d, *_), items in buckets.items() if d == domain for item in items]
        # Bound the quadratic similarity matrix even on heavy arXiv days.
        if domain == "AI":                       # papers and lab posts stand alone; press reports are grouped by event
            press = [i for i in rows if agency(i["url"])]
            ranked = cluster(press, threshold=.27) + cluster([i for i in rows if not agency(i["url"])], threshold=.45)
        else:
            ranked = cluster(rows, threshold=.3 if domain == "World" else .45)
        if domain != "Trending":
            ranked = [c for c in ranked if any(not agency(i["url"]) for i in c["items"])
                      or len({i["publisher"] for i in c["items"]}) >= 2]
        out[domain] = sorted(ranked, key=lambda c: -c["score"])[:per_domain]
    return out

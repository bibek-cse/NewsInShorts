"""Source registry, safe fetching, discovery and story clustering."""
import calendar, html, re, time
from functools import lru_cache
from urllib.parse import urljoin, urlsplit
import yaml
from . import ROOT, db

UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsInShortsBot/1.0; news summaries with attribution)"}


@lru_cache(1)
def registry():
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))


def all_sources():
    return [dict(s, domain=d) for d, ss in registry()["domains"].items() for s in ss]


def hindi_sources():
    """Hindi news channels. Only the scanner uses them; the long videos are written in English first."""
    return [dict(s, lang="hi", outlet=True) for s in registry().get("hindi", [])]


def group_of(domain):
    return next((g for g, ds in registry()["groups"].items() if domain in ds), "Tech")


def source_for(url):
    """The registered source that owns this URL, or None. This is the SSRF guard."""
    try:
        p = urlsplit(url)
        host, port = (p.hostname or "").lower(), p.port
    except ValueError:
        return None
    if p.scheme != "https" or p.username or port not in (None, 443):
        return None
    for s in all_sources() + hindi_sources() + [dict(r, domain="Places") for r in registry().get("reference", [])]:
        if any(host == h or host.endswith("." + h) for h in s["hosts"]):
            return s
    from .shop import maker_of
    if m := maker_of(host):
        return m
    if any(host == x or host.endswith("." + x) for x in registry().get("official_suffixes", [])):
        return dict(name=host.removeprefix("www."), domain="World", hosts=[host])
    return None


def fetch(url, limit=8_000_000):
    import httpx
    with httpx.Client(headers=UA, timeout=30) as c:
        for _ in range(5):
            if not source_for(url):
                raise ValueError(f"Not an official source in sources.yaml: {url}")
            with c.stream("GET", url) as r:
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


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def loose_date(s):
    """Some feeds (RBI) leave out the time zone, which the strict parser rejects."""
    from email.utils import parsedate_tz
    t = parsedate_tz(s or "")
    return t[:9] if t else None


def read_source(s, body, base):
    """Parse a feed or a listing page into items. Listing pages carry no dates, so `published` is None."""
    out = []
    if s.get("feed"):
        import feedparser
        for e in feedparser.parse(body).entries[:40]:
            ts = e.get("published_parsed") or e.get("updated_parsed") or loose_date(e.get("published") or e.get("updated"))
            if e.get("link") and ts:
                out.append(dict(url=e.link, title=clean(e.get("title")), summary=clean(e.get("summary"))[:600], published=calendar.timegm(ts)))
    else:
        from lxml import html as LH
        seen = set()
        for a in LH.fromstring(body).iterlinks():
            el, attr, link, _ = a
            if el.tag != "a" or attr != "href":
                continue
            u = urljoin(base, link).split("#")[0]
            t = clean(el.text_content()) or clean(el.get("title"))
            if u not in seen and re.search(s["pattern"], u) and len(t) > 15:
                seen.add(u)
                out.append(dict(url=u, title=t[:200], summary="", published=None))
            if len(out) >= 25:
                break
    now = time.time()
    return [dict(i, domain=s["domain"], publisher=s["name"], seen=now) for i in out if source_for(i["url"])]


def discover(log=print):
    days, new, report = registry().get("max_age_days", 5), [], []
    known = db.known_urls()
    for s in all_sources():
        try:
            base, body = fetch(s.get("feed") or s["listing"])
            items = read_source(s, body, base)
            for i in items:
                if i["published"] is None and i["url"] not in known:
                    i["published"] = page_date(i["url"])          # read the date off the page itself
            fresh = [i for i in items if i["published"] and time.time() - days * 86400 < i["published"] < time.time() + 86400]
            new += [dict(i, published=i["published"] or 0) for i in items]     # 0 = undated: remembered, never offered
            report.append(dict(source=s["name"], domain=s["domain"], ok=True, items=len(items), fresh=len(fresh)))
        except Exception as e:
            report.append(dict(source=s["name"], domain=s["domain"], ok=False, error=f"{type(e).__name__}: {e}"[:160]))
        log(report[-1])
    return db.add_items(new), report


def page_date(url):
    import trafilatura
    try:
        _, body = fetch(url)
        m = trafilatura.extract_metadata(body)
        return calendar.timegm(time.strptime(m.date, "%Y-%m-%d")) if m and m.date else None
    except Exception:
        return None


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
    groups = [[i] for i in range(len(items))]
    while len(groups) > 1:
        best = max(((S[np.ix_(a, b)].mean(), x, y) for x, a in enumerate(groups) for y, b in enumerate(groups) if x < y), default=(0, 0, 0))
        if best[0] < threshold:
            break
        groups[best[1]] += groups.pop(best[2])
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


def news_stories(skip=()):
    """The same event in at least two news channels, newest and most widely reported first."""
    days = 3
    pool = [i for i in db.recent(days) if group_of(i["domain"]) == "News" or i["domain"] == "World"][:500]
    out = []
    for c in cluster(pool, 0.2):
        items = c["items_all"]
        outlets = {i["publisher"] for i in items if (source_for(i["url"]) or {}).get("outlet")}
        text = " ".join(i["title"] for i in items)
        if len(outlets) < 2 or any(i["url"] in skip for i in items) or re.search(SENSITIVE, text, re.I):
            continue
        out.append(dict(c, outlets=sorted(outlets), items=items, score=c["score"] + 12 * len(outlets)))
    return sorted(out, key=lambda c: -c["score"])


# Never automated: crimes against private people, and anything where a mistake could hurt someone.
SENSITIVE = r"\b(rap(e|ed|ist)|sexual\w*|molest\w*|suicide|self-harm|murder\w*|stabb\w*|minor (girl|boy)|teen(ager)?s?|pocso|accused|arrest\w*|alleg\w*|affair|divorce|true crime|\d+[- ]year[- ]old)\b|दुष्कर्म|रेप|बलात्कार|आत्महत्या|खुदकुशी|हत्या|चाकू|गिरफ्तार|आरोपी|नाबालिग|तलाक|(बच्ची|बच्चे|बच्चा|मासूम|छात्रा?).{0,60}(मौत|शव)|(मौत|शव).{0,60}(बच्ची|बच्चे|बच्चा|मासूम|छात्रा?)"


def topics(per_domain=8, skip=()):
    used, seen = db.used_urls() | set(skip), {}
    for c in cluster([i for i in db.recent(registry().get("max_age_days", 5)) if not (source_for(i["url"]) or {}).get("outlet")][:400]):
        if not any(i["url"] in used for i in c["items"]) and len(seen.setdefault(c["domain"], [])) < per_domain:
            seen[c["domain"]].append(c)
    return seen

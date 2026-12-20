"""News group: find the official page behind a story that several channels report."""
import re
from urllib.parse import urljoin, urlsplit
from .sources import fetch, source_for


def is_official(url):
    s = source_for(url)
    return bool(s) and not s.get("outlet") and s["name"] not in ("Wikipedia",)


def similar(a, b):
    from sklearn.feature_extraction.text import TfidfVectorizer
    X = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit_transform([a, b])
    return float((X[0] @ X[1].T).toarray()[0, 0])


def gather(cluster, read, log=print):
    """Official page first, then up to two channels. `read` turns a URL into an article. 
    If no official page matches, returns the channels alone, to be cross-checked against each other."""
    outlets, official, links, names = [], None, [], set()
    for i in cluster["items"]:
        s = source_for(i["url"]) or {}
        if not s.get("outlet"):
            links.insert(0, i["url"])
        elif len(outlets) < 3 and s["name"] not in names:
            try:
                a = read(i["url"])
                names.add(s["name"])
                outlets.append(dict(a, outlet=True))
                _, body = fetch(i["url"])
                links += [urljoin(i["url"], h.decode("utf-8", "ignore")) for h in re.findall(rb'href="([^"]{12,400})"', body)]
            except Exception as e:
                log(f"could not read {i['url']}: {e}")
    if len(outlets) < 2:
        return None
    story = " ".join(a["text"] for a in outlets)
    tried = 0
    for u in dict.fromkeys(links):
        if tried >= 6:
            break
        if not is_official(u) or len(urlsplit(u).path.strip("/")) < 12 or re.search(r"\.(jpg|png|pdf|mp4|css|js|svg|ico)$", u, re.I):
            continue
        tried += 1
        try:
            a = read(u)
        except Exception:
            continue
        if similar(a["text"], story) >= .22:
            official = dict(a, outlet=False)
            break
    return [official] + outlets[:2] if official else outlets

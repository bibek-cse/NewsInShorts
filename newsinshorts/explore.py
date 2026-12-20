"""Explore group: facts from UNESCO or Wikipedia, photographs from Wikimedia Commons with an open licence."""
import html, re, time
import yaml
from . import ROOT
from .sources import UA

OPEN = re.compile(r"^(cc0|public domain|pd\b|cc[ -]by([ -]sa)?([ -]\d(\.\d)?)?( [a-z]{2,3})?$)", re.I)     # no NC, no ND
SKIP = re.compile(r"\b(map|logo|diagram|plan|chart|flag|stamp|coin|poster|locator|seal|icon|drawing|sketch|1[789]\d\d)\b", re.I)


def subjects():
    return yaml.safe_load((ROOT / "config" / "explore.yaml").read_text(encoding="utf-8"))


def queue(seen):
    """A different theme each time, then a steady walk through the list."""
    left = [s for s in subjects() if s["page"] not in seen]
    themes = ["Places", "Food", "Nature", "Culture"]
    turn = int(time.time() // 28800)
    order = {d: (i - turn) % 4 for i, d in enumerate(themes)}
    return sorted(left, key=lambda s: order.get(s["domain"], 9))


def strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def choose_photos(pages, n):
    out, authors = [], {}
    for p in sorted(pages, key=lambda p: p.get("index", 99)):
        i = (p.get("imageinfo") or [{}])[0]
        m = i.get("extmetadata", {})
        lic = strip(m.get("LicenseShortName", {}).get("value"))
        who = strip(m.get("Artist", {}).get("value"))[:40] or "unknown author"
        if i.get("mime") != "image/jpeg" or min(i.get("width", 0), i.get("height", 0)) < 1200 or not OPEN.match(lic) or SKIP.search(p["title"]):
            continue
        if not .5 <= i["width"] / i["height"] <= 1.9 or authors.get(who, 0) >= 3 or strip(m.get("Restrictions", {}).get("value")):
            continue
        authors[who] = authors.get(who, 0) + 1
        out.append(dict(url=i.get("thumburl") or i["url"], page=i["descriptionurl"], licence=lic, author=who, title=p["title"].removeprefix("File:").rsplit(".", 1)[0],
                        credit=f"Photo: {who}, {lic}"))
        if len(out) == n:
            break
    return out


def photos(query, folder, n=9, least=5):
    """Download licensed photographs. Returns [] if fewer than `least` suitable ones exist."""
    import cv2, httpx, numpy as np
    folder.mkdir(parents=True, exist_ok=True)
    with httpx.Client(headers=UA, timeout=60, follow_redirects=True) as c:
        r = c.get("https://commons.wikimedia.org/w/api.php", params=dict(action="query", format="json", generator="search", gsrnamespace=6, gsrlimit=50,
                  gsrsearch=f"{query} filetype:bitmap fileres:>1200", prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1920))
        r.raise_for_status()
        out = []
        for k, p in enumerate(choose_photos(list(r.json().get("query", {}).get("pages", {}).values()), n + 4)):
            time.sleep(1)
            g = c.get(p["url"])
            a = cv2.imdecode(np.frombuffer(g.content, np.uint8), cv2.IMREAD_COLOR) if g.status_code == 200 else None
            if a is None or cv2.cvtColor(cv2.resize(a, (64, 64)), cv2.COLOR_BGR2HSV)[..., 1].mean() < 12:      # broken or nearly colourless
                continue
            f = folder / f"photo_{k}.jpg"
            cv2.imwrite(str(f), a, [1, 94])
            out.append(dict(p, file=f.name, w=a.shape[1], h=a.shape[0]))
            if len(out) == n:
                break
    return out if len(out) >= least else []

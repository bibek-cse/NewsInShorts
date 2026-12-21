"""The scanner: look at every approved site, and publish all new posts in one batch for the app to turn into shorts.

No language model runs here. Each post becomes its headline, a few exact lines from the page, a picture of that page and
the position of each line on it. The app on the phone picks the lines and plays the short."""
import hashlib, json, re, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import sources
from .publish import ROUTINE

KEEP, HOURS, OFFICIAL_HOURS, PER_SOURCE, BATCH = 60, 36, 96, 3, 24      # official sites post less often, so their posts stay longer
GOV = re.compile(r"\.(gov|mil|gov\.\w\w|europa\.eu|nic\.in)$|^(www\.)?(isro\.gov\.in|rbi\.org\.in|esa\.int)$")


def key(url):
    return "w-" + hashlib.sha1(url.encode()).hexdigest()[:10]


def look(s):
    """New items of one source, or the reason it could not be read."""
    try:
        base, body = sources.fetch(s.get("feed") or s["listing"])
        return s, sources.read_source(s, body, base), None
    except Exception as e:
        return s, [], f"{type(e).__name__}: {e}".splitlines()[0][:140]


def wanted(i, s):
    t = i["title"] + " " + i["summary"]
    from .script import english
    return len(i["title"].split()) >= 4 and (s.get("lang") == "hi" or english(i["title"])) and not re.search(sources.SENSITIVE, t, re.I) and (s.get("outlet") or not re.search(ROUTINE, i["title"], re.I))


def pick(found, known, now, batch=BATCH, per=PER_SOURCE):
    """The newest post of every source first, then the second newest, so one busy site cannot fill the batch."""
    rows, titles = [], set()
    for s, items, _ in found:
        new = [i for i in items if key(i["url"]) not in known and i["published"] and now - (HOURS if s.get("outlet") else OFFICIAL_HOURS) * 3600 < i["published"] < now + 3600 and wanted(i, s)]
        rows += [(n, s.get("outlet", False), -i["published"], s, i) for n, i in enumerate(sorted(new, key=lambda i: -i["published"])[:per])]
    out = []
    for _, _, _, s, i in sorted(rows, key=lambda r: r[:3]):
        t = re.sub(r"\W+", " ", i["title"].lower()).strip()
        if t not in titles:
            titles.add(t); out.append((s, i))
    return out[:batch]


def teaser(s, i):
    """A news channel's own feed text, two short lines at most. Its article is never copied."""
    t = re.sub(r"\s*(Read more|Continue reading|…|\.\.\.).*$", "", i["summary"]).strip()
    out = [x.strip() for x in re.split(r"(?<=[.!?।])\s+", t) if 4 <= len(x.split()) <= 38]
    return [x for x in out[:2] if x.lower().rstrip(".") != i["title"].lower().rstrip(".")]


def says_more(line, title):
    """False for a line that only repeats the headline, or is a piece of a menu."""
    plain = lambda x: set(re.findall(r"\w{3,}", x.lower()))
    return bool(re.match(r"[\"“‘'(]?[A-Z0-9£$€₹]", line)) and len(plain(line) & plain(title)) < .75 * len(plain(line))


def page_lines(url):
    from urllib.parse import urlsplit
    from . import pipeline, script
    a = pipeline.read_article(url)
    host = urlsplit(a["url"]).hostname
    return [x for x in script.lines_of(a["text"]) if 7 <= len(x.split()) <= 32 and says_more(x, a["title"])][:12 if GOV.search(host) else 6]


def shoot(cam, s, i, lines, folder):
    """One picture of the page from its headline down to the last line, and where each line sits on it (in page pixels)."""
    import cv2
    from .capture import FIND, VW
    from .script import norm
    cam.open(i["url"])
    h1 = cam.page.evaluate("() => { const h = [...document.querySelectorAll('h1')].find(h => h.getClientRects().length && h.innerText.trim().length > 8); if (!h) return null; const r = h.getBoundingClientRect(); return [r.top + scrollY, r.bottom + scrollY]; }")
    if not h1 or h1[1] - h1[0] > 700:
        return None
    top, bottom, rows = max(0, h1[0] - 40), h1[1] + 40, []
    for t in [] if s.get("outlet") else lines:
        r = cam.page.evaluate(FIND, norm(t).strip('"'))
        if r and r["lines"] and r["lines"][-1][1] - top < 2400 and r["lines"][0][1] > top:
            rows.append((t, r["lines"])); bottom = max(bottom, r["lines"][-1][1] + r["lines"][-1][3] + 120)
    if not s.get("outlet") and len(rows) < 2:
        return None
    f = folder / f"{key(i['url'])}.png"
    cam.page.screenshot(path=str(f), full_page=True, animations="disabled", clip=dict(x=0, y=top, width=VW, height=bottom - top))
    a = cv2.imread(str(f)); f.unlink()
    if a is None or a.std() < 4:                                  # a blank page
        return None
    k = 860 / a.shape[1]
    cv2.imwrite(str(f.with_suffix(".webp")), cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_WEBP_QUALITY, 58])
    box = lambda bs: [[round(x), round(y - top), round(w), round(h)] for x, y, w, h in bs]
    return dict(img=f.with_suffix(".webp").name, w=VW, h=round(bottom - top), head=round(h1[1] - top), lines=[dict(t=t, b=box(b)) for t, b in rows] if not s.get("outlet") else [dict(t=t) for t in lines])


def scan(site, minutes=12, camera=None, found=None, read=page_lines, log=print):
    site = Path(site); site.mkdir(parents=True, exist_ok=True)
    f, now, stop = site / "wire.json", time.time(), time.time() + 60 * minutes
    wire = json.loads(f.read_text(encoding="utf-8")) if f.exists() else dict(items=[], known=[])
    known = set(wire["known"])
    if found is None:
        with ThreadPoolExecutor(8) as pool:
            found = list(pool.map(look, sources.all_sources() + sources.hindi_sources()))
            undated = [i for _, items, _ in found for i in items if i["published"] is None and key(i["url"]) not in known]
            for i, d in zip(undated, pool.map(lambda i: sources.page_date(i["url"]), undated)):
                i["published"] = d and min(d + 43200, now)          # the page gives only the day
                if not d:
                    wire["known"].append(key(i["url"]))
    for s, items, why in found:
        log(f"{s['name']}: {why or str(len(items)) + ' posts'}")
    todo, made = pick(found, known, now), []
    log(f"{len(todo)} new posts in this batch")
    if todo:
        if camera is None:
            from .capture import Camera as camera
        with camera(site) as cam:
            for s, i in todo:
                if time.time() > stop:
                    log("Time is up; the rest comes in the next scan"); break
                wire["known"].append(key(i["url"]))
                try:
                    lines = teaser(s, i) if s.get("outlet") else read(i["url"])
                    shot = shoot(cam, s, i, lines, site)
                except Exception as e:
                    log(f"Skipped {s['name']}: {i['title'][:70]} ({type(e).__name__}: {str(e).splitlines()[0][:100] if str(e) else ''})"); continue
                if not shot:
                    log(f"Skipped {s['name']}: {i['title'][:70]} (headline or lines not found on the page)"); continue
                if s.get("images") and not s.get("outlet"):
                    try:
                        photos = cam.images(key(i["url"])+"_scene", s["name"], limit=1)
                        if photos:
                            photo = photos[0]
                            shot.update(background=photo["file"], background_credit=photo["credit"],
                                        background_url=photo["src"])
                    except Exception as exc:
                        log(f"Optional article photo unavailable ({type(exc).__name__})")
                made.append(dict(id=key(i["url"]), lang=s.get("lang", "en"), title=i["title"], url=i["url"], publisher=s["name"], outlet=bool(s.get("outlet")),
                                 domain=s["domain"], group=sources.group_of(s["domain"]), published=int(i["published"]), added=int(now), **shot))
                log(f"New: {s['name']}: {i['title'][:80]} ({len(shot['lines'])} lines)")
    removed = set()
    from . import ROOT
    if (r := ROOT / "config" / "removed.txt").exists():
        removed = {l.split("#")[0].strip() for l in r.read_text().splitlines()}
    items = [x for x in sorted(made + wire["items"], key=lambda x: (-x["added"], -x["published"])) if x["id"] not in removed]
    for x in items:
        if not x["outlet"]:
            x["lines"] = [l for l in x["lines"] if says_more(l["t"], x["title"])]
    items = [x for x in items if x["outlet"] or x["lines"]]
    items = [x for n, x in enumerate(items) if not x["outlet"] or sum(y["outlet"] for y in items[:n]) < KEEP // 2]      # channels never take more than half
    wire = dict(updated=int(now), items=items[:KEEP], known=wire["known"][-4000:])
    from .footage import enrich_wire
    enrich_wire(wire["items"], stop)
    live = {x["img"] for x in wire["items"]}
    live.update(x.get("background") for x in wire["items"])
    for p in site.glob("w-*_scene_*.jpg"):
        if p.name not in live:
            p.unlink()
    for p in site.glob("*.webp"):
        if p.name not in live:
            p.unlink()
    (site / "evidence.json").unlink(missing_ok=True)
    f.write_text(json.dumps(wire, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"{len(made)} new posts online, {len(wire['items'])} in total")
    return len(made)

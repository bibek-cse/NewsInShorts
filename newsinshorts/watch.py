"""The scanner: look at every approved site, and publish all new posts in one batch for the app to turn into shorts.

No language model runs here. Each post becomes its headline, a few exact lines from the page, a picture of that page and
the position of each line on it. The app on the phone picks the lines and plays the short."""
import hashlib, json, os, re, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import ai, sources, viral
from .publish import ROUTINE

KEEP, OFFICIAL_HOURS, PER_SOURCE, BATCH = 50, 120, 3, 15      # official sites post less often, so their posts stay longer
def key(url):
    return "w-" + hashlib.sha1(ai.canonical(url).encode()).hexdigest()[:10]


def look(s):
    """New items of one source, or the reason it could not be read."""
    try:
        base, body = sources.fetch(sources.source_url(s))
        return s, sources.read_source(s, body, base), None
    except Exception as e:
        return s, [], f"{type(e).__name__}: {e}".splitlines()[0][:140]


def wanted(i, s):
    t = i["title"] + " " + i["summary"]
    from .script import english
    # Quick reads quote the page itself, so they come from official bodies, labs and repositories, never news outlets.
    return (s.get("domain") in ai.SECTIONS and not s.get("outlet") and not s.get("agency") and english(i["title"])
            and ai.relevant(i["title"], i["summary"], s["domain"]) and not re.search(sources.SENSITIVE, t, re.I)
            and not re.search(ROUTINE, i["title"], re.I))


def pick(found, known, now, batch=BATCH, per=PER_SOURCE):
    """The newest post of every source first, then the second newest, so one busy site cannot fill the batch."""
    rows, titles, urls, count = [], set(), set(), {}
    for s, items, _ in found:
        new = [i for i in items if key(i["url"]) not in known and i["published"] and now - OFFICIAL_HOURS * 3600 < i["published"] < now + 300 and wanted(i, s)]
        rows += [(n, s.get("outlet", False), -i["published"], s, i) for n, i in enumerate(sorted(new, key=lambda i: -i["published"])[:per])]
    out = []
    for _, _, _, s, i in sorted(rows, key=lambda r: r[:3]):
        t = re.sub(r"\W+", " ", i["title"].lower()).strip()
        key_url = ai.canonical(i["url"])
        # Several feeds may cross-list the same paper.
        if t not in titles and key_url not in urls and count.get(s["name"], 0) < per:
            titles.add(t)
            urls.add(key_url)
            count[s["name"]] = count.get(s["name"], 0) + 1
            out.append((s, i))
    return out[:batch]


def teaser(s, i):
    """A news channel's own feed text, two short lines at most. Its article is never copied."""
    t = re.sub(r"\s*(Read more|Continue reading|…|\.\.\.).*$", "", i["summary"]).strip()
    out = [x.strip() for x in re.split(r"(?<=[.!?।])\s+", t) if 4 <= len(x.split()) <= 38]
    return [x for x in out[:2] if x.lower().rstrip(".") != i["title"].lower().rstrip(".")]


def says_more(line, title):
    """False for a line that only repeats the headline, or is a piece of a menu."""
    if re.search(r"(?:Google Research|Research Scientist|Product Manager|Google DeepMind)$", line):
        return False
    plain = lambda x: set(re.findall(r"\w{3,}", x.lower()))
    return bool(re.match(r"[\"“‘'(]?[A-Z0-9£$€₹]", line)) and len(plain(line) & plain(title)) < .75 * len(plain(line))


def unique_lines(lines, title):
    kept, words = [], []
    for line in lines:
        if not says_more(line["t"], title):
            continue
        tokens = set(re.findall(r"\w{3,}", line["t"].lower()))
        if any(len(tokens & prior) >= .75 * min(len(tokens), len(prior)) for prior in words):
            continue
        kept.append(line)
        words.append(tokens)
    return kept


def page_lines(url):
    from . import pipeline, script
    a = pipeline.read_article(url)
    return [x for x in script.lines_of(a["text"]) if 7 <= len(x.split()) <= 32 and says_more(x, a["title"])][:8]


def shoot(cam, s, i, lines, folder):
    """One picture of the page from its headline down to the last line, and where each line sits on it (in page pixels)."""
    import cv2
    from .capture import FIND, VW
    from .script import norm
    cam.open(i["url"])
    h1 = cam.page.evaluate("() => { const h = document.querySelector('h1.title') || [...document.querySelectorAll('h1')].find(h => h.getClientRects().length && h.innerText.trim().length > 8); if (!h) return null; const r = h.getBoundingClientRect(); return [r.top + scrollY, r.bottom + scrollY]; }")
    if not h1 or h1[1] - h1[0] > 700:
        return None
    top, bottom, rows = max(0, h1[0] - 40), h1[1] + 40, []
    for t in lines:
        r = cam.page.evaluate(FIND, norm(t).strip('"'))
        if r and r["lines"] and r["lines"][-1][1] - top < 2400 and r["lines"][0][1] > top:
            rows.append((t, r["lines"])); bottom = max(bottom, r["lines"][-1][1] + r["lines"][-1][3] + 120)
    if len(rows) < 2:
        return None
    f = folder / f"{key(i['url'])}.png"
    cam.page.screenshot(path=str(f), full_page=True, animations="disabled", clip=dict(x=0, y=top, width=VW, height=bottom - top))
    a = cv2.imread(str(f)); f.unlink()
    if a is None or a.std() < 4:                                  # a blank page
        return None
    k = 860 / a.shape[1]
    cv2.imwrite(str(f.with_suffix(".webp")), cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_WEBP_QUALITY, 58])
    box = lambda bs: [[round(x), round(y - top), round(w), round(h)] for x, y, w, h in bs]
    return dict(img=f.with_suffix(".webp").name, w=VW, h=round(bottom - top), head=round(h1[1] - top), lines=[dict(t=t, b=box(b)) for t, b in rows])


def events(found, now, hours, extra=None):
    """(section, cluster) for what the outlets of Global News and of AI News reported in the last hours."""
    out = []
    for domain in ("World", "AI"):
        items = [i for s, rows, _ in found if s.get("agency") and s.get("domain", "World") == domain for i in rows
                 if i["published"] and now - hours * 3600 < i["published"] < now + 300 and not re.search(ROUTINE, i["title"], re.I) and not (extra and extra(i))]
        out += [(domain, c) for c in sources.cluster(items)]
    return out


def breaking(found, past, now, outlets=3, hours=8, per_day=4, gap=2):
    """An event that at least three outlets reported in the last few hours and that has not been called before.
    past holds earlier calls: {"at": time, "urls": [...]}. The caller starts an extra edition for it."""
    if sum(now - p["at"] < 86400 for p in past) >= per_day or any(now - p["at"] < gap * 3600 for p in past):
        return None
    called = {u for p in past for u in p["urls"]}
    best = None
    for domain, c in events(found, now, hours):
        n = len({i["publisher"] for i in c["items_all"]})
        urls = [ai.canonical(i["url"]) for i in c["items_all"]]
        again = any(now - p["at"] < 86400 and viral.alike(c["title"], p.get("title", "")) >= .7 for p in past)      # the next chapter of today's call
        if n >= outlets and not again and not called & set(urls) and (best is None or n > best["outlets"]):
            best = dict(at=int(now), title=c["title"], outlets=n, urls=urls, group=domain)
    return best


def headlines(found, now, hours=24, most=20):
    """Events that two or more outlets reported today, with links only. The feeds for AI agents list them."""
    out = []
    for domain, c in events(found, now, hours, lambda i: sources.sensitive(i["title"], ai.sport(i["title"], i.get("summary", "")))):
        by = {i["publisher"]: i for i in sorted(c["items_all"], key=lambda i: i["published"])}      # the newest from each outlet
        if len(by) >= 2:
            first = max(by.values(), key=lambda i: i["published"])
            out.append(dict(title=first["title"], published=int(first["published"]), domain=domain,
                            links=[dict(publisher=p, title=i["title"], url="https://" + ai.canonical(i["url"])) for p, i in by.items()]))
    return sorted(out, key=lambda x: (-len(x["links"]), -x["published"]))[:most]


def scan(site, minutes=12, camera=None, found=None, read=page_lines, log=print):
    site = Path(site); site.mkdir(parents=True, exist_ok=True)
    f, now, stop = site / "wire.json", time.time(), time.time() + 60 * minutes
    wire = json.loads(f.read_text(encoding="utf-8")) if f.exists() else dict(items=[], known=[])
    known = set(wire["known"]) | {key(x["url"]) for x in wire["items"]}
    if found is None:
        with ThreadPoolExecutor(8) as pool:
            found = list(pool.map(look, sources.polled()))
    for s, items, why in found:
        log(f"{s['name']}: {why or str(len(items)) + ' posts'}")
    past = [p for p in wire.get("breaking", []) if now - p["at"] < 3 * 86400]
    if hot := breaking(found, past, now):
        past.append(hot)
        log(f"Breaking: {hot['title']} ({hot['outlets']} outlets)")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as out:
                out.write(f"breaking=true\ngroup={hot['group']}\n")
    todo, made = pick(found, known, now), []
    log(f"{len(todo)} new posts in this batch")
    if todo:
        if camera is None:
            from .capture import Camera as camera
        with camera(site) as cam:
            for s, i in todo:
                if time.time() > stop:
                    log("Time is up; the rest comes in the next scan"); break
                try:
                    lines = read(i["url"])
                    shot = shoot(cam, s, i, lines, site)
                except Exception as e:
                    log(f"Skipped {s['name']}: {i['title'][:70]} ({type(e).__name__}: {str(e).splitlines()[0][:100] if str(e) else ''})"); continue
                if not shot:
                    log(f"Skipped {s['name']}: {i['title'][:70]} (headline or lines not found on the page)"); continue
                wire["known"].append(key(i["url"]))
                made.append(dict(id=key(i["url"]), topics=ai.topics(i["title"], i["summary"], i["url"], s["domain"]), lang=s.get("lang", "en"), title=i["title"], url=i["url"], publisher=s["name"], outlet=bool(s.get("outlet")),
                                 domain=s["domain"], group=sources.group_of(s["domain"]), published=int(i["published"]), added=int(now), **shot))
                log(f"New: {s['name']}: {i['title'][:80]} ({len(shot['lines'])} lines)")
    removed = set()
    from . import ROOT
    if (r := ROOT / "config" / "removed.txt").exists():
        removed = {l.split("#")[0].strip() for l in r.read_text().splitlines()}
    items = [x for x in sorted(made + wire["items"], key=lambda x: (-x["added"], -x["published"])) if x["id"] not in removed and ai.allowed(x) and now - x["published"] < 7 * 86400]
    for x in items:
        x["title"] = re.split(r"(?<=[a-z])(?=We[’']ve )", x["title"], 1)[0]
        x["group"] = x["domain"]
        x["lines"] = unique_lines(x["lines"], x["title"])
        x["topics"] = ai.topics(x["title"], " ".join(l["t"] for l in x["lines"]), x["url"], x["domain"])
    items = [x for x in items if x["lines"]]
    wire = dict(updated=int(now), items=items[:KEEP], known=wire["known"][-4000:], breaking=past, world=headlines(found, now))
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

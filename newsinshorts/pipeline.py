"""One short, end to end: read pages > write > fact check > capture > narrate and render > review queue."""
import json, os, re, time, traceback, uuid
from . import DATA, db, script, sources, voice


def folder(sid):
    if not re.fullmatch(r"[a-z0-9\-]{6,60}", sid):
        raise ValueError("Bad id")
    return DATA / "shorts" / sid


def load(sid):
    return json.loads((folder(sid) / "story.json").read_text(encoding="utf-8"))


def store(sid, story):
    f = folder(sid) / "story.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def create(urls, title=None, domain=None, lang="en", voice_id=None):
    urls = list(dict.fromkeys(urls))[:3]
    owners = [sources.source_for(u) for u in urls]
    if not urls or not all(owners):
        raise ValueError("Every link must belong to an official source listed in config/sources.yaml")
    voice_id = voice_id or ("hf_alpha" if lang == "hi" else os.environ.get("NIS_VOICE", "af_heart"))
    if voice_id not in voice.VOICES:
        raise ValueError("Unknown voice")
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "short").lower()).strip("-")[:40].strip("-") or "short"
    sid = f"{slug}-{uuid.uuid4().hex[:6]}"
    folder(sid).mkdir(parents=True)
    (folder(sid) / "request.json").write_text(json.dumps(dict(urls=urls, lang=lang, voice=voice_id, domain=domain or owners[0]["domain"])))
    db.new_short(sid, domain or owners[0]["domain"], title or urls[0], urls)
    return sid


def read_article(url):
    import trafilatura
    final, body = sources.fetch(url)
    text = trafilatura.extract(body, include_comments=False, include_tables=False, favor_precision=False) or ""
    m = trafilatura.extract_metadata(body)
    if len(text.split()) < 40:
        raise ValueError(f"Could not read enough text from {url}")
    d = ""
    if m and m.date:
        t = time.strptime(m.date, "%Y-%m-%d")
        d = f"{t.tm_mday} {time.strftime('%b %Y', t)}"
    with db.db() as c:
        row = c.execute("SELECT title, published FROM items WHERE url=?", (url,)).fetchone()
    if not d and row:
        t = time.gmtime(row["published"])
        d = f"{t.tm_mday} {time.strftime('%b %Y', t)}"
    if not d:
        raise ValueError(f"No publication date found for {url}")
    return dict(publisher=sources.source_for(final)["name"], title=(row and row["title"]) or (m and m.title) or final, url=final, date=d, text=text)


def shoot(sid, story, setup=None):
    """Attach a real capture to every beat."""
    from .capture import Camera
    root = folder(sid) / "shots"
    root.mkdir(exist_ok=True)
    pics, heads = [], {}
    with Camera(root, setup) as cam:
        for si, s in enumerate(story["sources"]):
            mine = [(i, b) for i, b in enumerate(story["beats"]) if b["evidence"]["source"] == si]
            if not mine and si:
                continue
            cam.open(s["url"])
            heads[si] = cam.headline(f"head_{si}")
            if sources.source_for(s["url"]).get("images"):
                pics += [dict(p, source=si) for p in cam.images(f"img_{si}", s["publisher"])]
            for i, b in mine:
                b["_q"] = cam.quote(f"quote_{i}", b["evidence"]["quote"])
        cam.save_log()
    bg = f"shots/{pics[0]['file']}" if pics else None
    for i, b in enumerate(story["beats"]):
        q, si = b.pop("_q", None), b["evidence"]["source"]
        page = dict(type="page", max_h=860, file=f"shots/{q[0] if q else heads[si]}", highlights=q[1] if q else [], tilt=1 if i % 2 else -1)
        if bg:
            page["bg"] = bg
        b["shot"] = page
    n = len(story["beats"])
    moves = [([.5, .5, 1.22], [.5, .5, 1.02]), ([.45, .5, 1.0], [.55, .5, 1.16]), ([.5, .42, 1.05], [.5, .55, 1.2])]
    for k, p in enumerate(pics[:3]):                 # pictures carry the hook, the close, and one middle beat
        i = [0, n - 1, n // 2][k]
        if p["w"] / p["h"] > 1.25 and k:             # wide picture: show all of it
            story["beats"][i]["shot"] = dict(type="page", file=f"shots/{p['file']}", width=1080, y=740, bg=f"shots/{p['file']}", credit=p["credit"])
        else:
            a, z = moves[k]
            story["beats"][i]["shot"] = {"type": "image", "file": f"shots/{p['file']}", "from": a, "to": z, "credit": p["credit"]}
    if not pics:
        story["beats"][0]["shot"] = dict(type="page", file=f"shots/{heads[story['beats'][0]['evidence']['source']]}", y=480, max_h=470, highlights=[])
    return story


def meta(story):
    """Title, description and tags for the upload, with every source linked."""
    src = "\n".join(f"{s['publisher']} ({s['date']}): {s['title']}\n{s['url']}" for s in story["sources"])
    cred = sorted({b["shot"]["credit"] for b in story["beats"] if b.get("shot", {}).get("credit")})
    return dict(title=story["hook"][:95], tags=[story["domain"], "news", "shorts"] + [s["publisher"] for s in story["sources"]],
                description="\n".join(b["text"] for b in story["beats"][1:]) + f"\n\nSources\n{src}\n" + ("\n" + "\n".join(cred) if cred else "")
                + "\n\nNarration uses a synthetic voice. Page captures are unaltered apart from the yellow highlight.\n#shorts")


def problems(sid, story=None):
    story = story or load(sid)
    texts = json.loads((folder(sid) / "texts.json").read_text(encoding="utf-8"))
    out = [dict(beat=i, message=m) for i, m in script.check(story, texts)]
    if story.get("needs_rewrite"):
        out.append(dict(beat=0, message="draft made without a language model: rewrite the sentences in your own words"))
    return out


def run(sid, from_stage="read", ask=None, setup=None):
    d = folder(sid)
    step = lambda s, p: db.update(sid, status="working", stage=s, progress=p, error=None)
    try:
        if from_stage == "read":
            rq = json.loads((d / "request.json").read_text())
            step("Reading official pages", .05)
            arts = [read_article(u) for u in rq["urls"]]
            (d / "texts.json").write_text(json.dumps([a["text"] for a in arts], ensure_ascii=False), encoding="utf-8")
            step("Writing and fact checking", .15)
            if ask or os.environ.get("LLM_BASE_URL"):
                st = script.write(arts, rq["lang"], ask or script.llm)
            else:
                st = script.outline(arts)
            hook = dict(text=st["hook"], evidence=st["beats"][0]["evidence"])
            story = dict(id=sid, domain=rq["domain"], title=arts[0]["title"], lang=rq["lang"], voice=rq["voice"], speed=1.05, hook=st["hook"],
                         hook_lines=st["hook_lines"], beats=[hook] + st["beats"], sources=[{k: a[k] for k in ("publisher", "title", "url", "date")} for a in arts])
            if st.get("needs_rewrite"):
                story["needs_rewrite"] = True
            store(sid, story)
            step("Photographing sources", .3)
            store(sid, shoot(sid, story, setup))
        from .render import render
        step("Rendering", .45)
        last = [0]

        def prog(p):
            if time.time() - last[0] > 2:
                last[0] = time.time()
                db.update(sid, progress=.45 + .54 * p)
        render(d / "story.json", d / "video.mp4", prog)
        story = load(sid)
        (d / "meta.json").write_text(json.dumps(meta(story), indent=1, ensure_ascii=False), encoding="utf-8")
        db.update(sid, status="review", stage="Ready for review", progress=1, title=story["hook"])
    except Exception as e:
        traceback.print_exc()
        db.update(sid, status="failed", error=f"{type(e).__name__}: {e}"[:400])


def daily(limit=3, log=print):
    """Autonomous draft run: best new story from each domain in turn. Never publishes."""
    n, _ = sources.discover(log)
    log(f"{n} new items")
    ranked = sorted((c for cs in sources.topics(2).values() for c in cs[:1]), key=lambda c: -c["score"])
    for c in ranked[:limit]:
        pubs, urls = set(), []
        for i in c["items"]:                 # one page per publisher
            if i["publisher"] not in pubs:
                pubs.add(i["publisher"]); urls.append(i["url"])
        sid = create(urls, c["title"], c["domain"])
        run(sid)
        log(f"{sid}: {db.shorts(sid)[0]['status']}")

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


def create(urls, title=None, domain=None, lang="en", voice_id=None, kind="tech", **extra):
    urls = list(dict.fromkeys(urls))[:4]
    owners = [sources.source_for(u) for u in urls]
    if not urls or not all(owners):
        raise ValueError("Every link must belong to an official source listed in config/sources.yaml")
    voice_id = voice_id or ("hi-IN-SwaraNeural" if lang == "hi" else os.environ.get("NIS_VOICE", "en-IN-NeerjaNeural"))
    if voice_id not in voice.VOICES:
        raise ValueError("Unknown voice")
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "short").lower()).strip("-")[:40].strip("-") or "short"
    sid = f"{slug}-{uuid.uuid4().hex[:6]}"
    folder(sid).mkdir(parents=True)
    (folder(sid) / "request.json").write_text(json.dumps(dict(urls=urls, lang=lang, voice=voice_id, domain=domain or owners[0]["domain"], kind=kind, **extra)))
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
    owner = sources.source_for(final)
    reference = any(owner["name"] == r["name"] for r in sources.registry().get("reference", []))
    if reference or owner.get("maker"):                            # encyclopaedia and heritage pages are not dated news
        d, text = "", re.sub(r"\[(\d+|[a-z]|note \d+|citation needed)\]", "", text)
    elif not d:
        raise ValueError(f"No publication date found for {url}")
    return dict(publisher=owner["name"], outlet=bool(owner.get("outlet")), title=(row and row["title"]) or (m and m.title) or final, url=final, date=d, text=text)


def shoot(sid, story, setup=None):
    """Attach a real capture to every beat."""
    from .capture import Camera
    root = folder(sid) / "shots"
    root.mkdir(exist_ok=True)
    pics, heads, fulls = [], {}, {}
    with Camera(root, setup) as cam:
        for si, s in enumerate(story["sources"]):
            mine = [(i, b) for i, b in enumerate(story["beats"]) if b["evidence"]["source"] == si]
            if not mine and si and not s.get("outlet"):
                continue
            cam.open(s["url"])
            heads[si] = cam.headline(f"head_{si}")
            fulls[si] = cam.full(f"full_{si}")
            if sources.source_for(s["url"]).get("images"):
                pics += [dict(p, source=si) for p in cam.images(f"img_{si}", s["publisher"])]
            if s.get("outlet"):
                continue
            for i, b in mine:
                b["_q"] = cam.quote(f"quote_{i}", b["evidence"]["quote"])
        cam.save_log()
    for i, b in enumerate(story["beats"]):
        q, si = b.pop("_q", None), b["evidence"]["source"]
        page = dict(type="page", max_h=860, file=f"shots/{q[0] if q else heads[si]}", highlights=q[1] if q else [], tilt=1 if i % 2 else -1)
        if fulls.get(si):
            page["full"] = f"shots/{fulls[si]}"
        same_source = [p for p in pics if p["source"] == si]
        if same_source:
            photo = same_source[i % len(same_source)]
            page.update(bg=f"shots/{photo['file']}", bg_credit=photo["credit"])
        b["shot"] = page
    if story.get("template") == "news":
        cards = [dict(file=f"shots/{heads[i]}", name=s["publisher"]) for i, s in enumerate(story["sources"]) if s.get("outlet") and i in heads]
        for i, b in enumerate(story["beats"]):
            if i == 0 and len(cards) > 1:
                b["shot"] = dict(type="wall", cards=cards[:2], y=270)
            elif story["sources"][b["evidence"]["source"]].get("outlet"):
                b["shot"] = dict(type="wall", cards=cards, y=330) if i == 1 and len(cards) > 1 else \
                    dict(type="wall", cards=[c for c in cards if c["name"] in {story["sources"][x["source"]]["publisher"] for x in (b["evidence"], b["evidence"].get("also")) if x}], y=330 + 30 * (i % 2))     # a channel's headline only, never its article
        return story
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
        s0 = story["beats"][0]["evidence"]["source"]
        story["beats"][0]["shot"] = dict(type="page", file=f"shots/{heads[s0]}", y=480, max_h=470, highlights=[], **({"full": f"shots/{fulls[s0]}"} if fulls.get(s0) else {}))
    return story


def explore_shots(sid, story, setup=None, finder=None):
    """Licensed photographs on every beat, and one look at the page itself behind the middle fact."""
    from . import explore
    rq = json.loads((folder(sid) / "request.json").read_text())
    root = folder(sid) / "shots"
    pics = (finder or explore.photos)(rq["photos"], root)
    if len(pics) < 5:
        raise ValueError("Fewer than 5 openly licensed photographs were found")
    beats = story["beats"]
    proof = None
    try:
        from .capture import Camera
        with Camera(root, setup) as cam:
            at = None
            for i in [k for k in (3, 2, 4, 1) if k < len(beats) - 1]:
                u = story["sources"][beats[i]["evidence"]["source"]]["url"]
                if u != at:
                    cam.open(u)
                    at = u
                q = cam.quote(f"quote_{i}", beats[i]["evidence"]["quote"])
                if q:
                    proof = (i, q); break
            cam.save_log()
    except Exception as e:
        print("page capture skipped:", e)
    slots = [i for i in range(len(beats)) if not proof or i != proof[0]]
    share = {i: [] for i in slots}
    for k, p in enumerate(pics[:2 * len(slots)]):
        share[slots[k % len(slots)]].append(p)
    for k, i in enumerate(slots):
        shots = []
        for j, p in enumerate(share[i] or [pics[k % len(pics)]]):
            wide = p["w"] / p["h"] > 1.1
            a, z = [([.5, .5, 1.02], [.5, .48, 1.16]), ([.36, .5, 1.08], [.64, .5, 1.08]), ([.5, .55, 1.2], [.5, .45, 1.03]), ([.62, .5, 1.1], [.4, .5, 1.1])][(k + j) % 4]
            if not wide:
                a, z = [.5, a[1], a[2]], [.5, z[1], z[2]]
            shots.append({"type": "image", "file": f"shots/{p['file']}", "from": a, "to": z, "credit": p["credit"]})
        beats[i]["shot"] = dict(type="montage", shots=shots)
    if proof:
        i, q = proof
        beats[i]["shot"] = dict(type="page", max_h=860, file=f"shots/{q[0]}", highlights=q[1], bg=f"shots/{pics[i % len(pics)]['file']}")
    story["photos"] = [dict(credit=p["credit"], url=p["page"], title=p["title"]) for p in pics]
    return story


def shop_shots(sid, story, product, setup=None, finder=None):
    """Counted specs, the maker's own words, then the price tags."""
    from . import explore
    from .capture import Camera
    root = folder(sid) / "shots"
    root.mkdir(exist_ok=True)
    pics = []
    if product.get("photo_file"):
        import shutil
        from . import ROOT
        shutil.copy(ROOT / product["photo_file"], root / "photo_own.jpg")
        pics = [dict(file="photo_own.jpg", credit=product.get("photo_credit", ""), page="", title=product["name"])]
    elif product.get("photos"):
        try:
            pics = (finder or explore.photos)(product["photos"], root, 2, 1)
        except Exception as e:
            print("photos skipped:", e)
    beats = story["beats"]
    with Camera(root, setup) as cam:
        cam.open(story["sources"][0]["url"])
        head = cam.headline("head_0")
        whole = cam.full("full_0")
        quotes = {i: cam.quote(f"quote_{i}", b["evidence"]["quote"]) for i, b in enumerate(beats) if b.get("big")}
        cam.save_log()
    bg = {"bg": f"shots/{pics[0]['file']}"} if pics else ({"full": f"shots/{whole}"} if whole else {})
    for i, b in enumerate(beats):
        if i == 0 and pics:
            b["shot"] = {"type": "image", "file": f"shots/{pics[0]['file']}", "from": [.5, .5, 1.02], "to": [.5, .5, 1.16], "credit": pics[0]["credit"]}
        elif i == 0:
            b["shot"] = dict(type="page", file=f"shots/{head}", y=480, max_h=470, highlights=[], **bg)
        elif b.get("price"):
            b["shot"] = dict(type="price", stores=story["stores"])
        elif i == 2 and quotes.get(i):
            b["shot"] = dict(type="page", max_h=860, file=f"shots/{quotes[i][0]}", highlights=quotes[i][1], **bg)
        else:
            b["shot"] = dict(type="spec", big=b["big"], unit=b["unit"], unit_hi=b["unit_hi"], tilt=1 if i % 2 else -1)
    story["photos"] = [dict(credit=p["credit"], url=p["page"], title=p["title"]) for p in pics if p.get("page")]
    return story


def hindi(sid, ask=None):
    """Make the Hindi version of a finished short. Returns its story, or None with a note."""
    from . import hindi as H
    from .render import render
    d = folder(sid)
    try:
        if not (ask or os.environ.get("LLM_BASE_URL")) and not all(b.get("text_hi") for b in load(sid)["beats"]):
            raise ValueError("No language model is set")
        st = H.edition(load(sid), ask or script.llm, script.translate if not ask and os.environ.get("LLM_TRANSLATOR") else None)
    except (ValueError, KeyError, TypeError) as e:
        return None, f"Hindi skipped: {e}"
    script.rest()
    for b in st["beats"]:
        if b["shot"]["type"] == "spec" and b["shot"].get("unit_hi"):
            b["shot"]["unit"] = b["shot"]["unit_hi"]
    (d / "story-hi.json").write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    render(d / "story-hi.json", d / "video-hi.mp4")
    return st, None


def meta(story):
    """Title, description and tags for the upload, with every source linked."""
    src = "\n".join(f"{s['publisher']}{' (' + s['date'] + ')' if s['date'] else ''}: {s['title']}\n{s['url']}" for s in story["sources"])
    cred = sorted({b["shot"]["credit"] for b in story["beats"] if b.get("shot", {}).get("credit")} | {f"{p['credit']} {p['url']}" for p in story.get("photos", [])})
    cred = sorted(set(cred) | {b["shot"]["bg_credit"] for b in story["beats"] if b.get("shot", {}).get("bg_credit")})
    return dict(title=story["hook"][:95], tags=[story["domain"], "news", "shorts"] + [s["publisher"] for s in story["sources"]],
                description="\n".join(b["text"] for b in story["beats"][1:]) + f"\n\nSources\n{src}\n" + ("\n" + "\n".join(cred) if cred else "")
                + "\n\nOriginal explainers. Sources on screen. Subscribe to News In Shorts https://www.youtube.com/@ainewsinshorts\nVoice by " + ("Emma" if story.get("lang", "en") == "en" else "Diya") + " · Synthetic narration. Crops, highlights and handwritten notes guide you through the source pages.\n#shorts")


def problems(sid, story=None):
    story = story or load(sid)
    texts = json.loads((folder(sid) / "texts.json").read_text(encoding="utf-8"))
    out = [dict(beat=i, message=m) for i, m in script.check(story, texts)]
    if story.get("needs_rewrite"):
        out.append(dict(beat=0, message="draft made without a language model: rewrite the sentences in your own words"))
    return out


def run(sid, from_stage="read", ask=None, setup=None, arts=None, finder=None):
    d = folder(sid)
    step = lambda s, p: db.update(sid, status="working", stage=s, progress=p, error=None)
    try:
        if from_stage == "read":
            rq = json.loads((d / "request.json").read_text())
            step("Reading official pages", .05)
            kind = rq.get("kind", "tech")
            arts = arts or [read_article(u) for u in rq["urls"]]
            (d / "texts.json").write_text(json.dumps([a["text"] for a in arts], ensure_ascii=False), encoding="utf-8")
            step("Writing and fact checking", .15)
            if kind == "shop":
                from . import shop
                product = next(p for p in shop.products() if p["name"] == rq["place"])
                story = shop.story(product, arts[0], sid, rq["voice"])
                if bad := script.check(story, [a["text"] for a in arts], shop=True):
                    raise ValueError("A product fact is not on the maker's page: " + "; ".join(m for _, m in bad))
                store(sid, story)
                step("Photographing sources", .3)
                store(sid, shop_shots(sid, story, product, setup, finder))
                st = None
            elif ask or os.environ.get("LLM_BASE_URL"):
                st = script.write(arts, rq["lang"], ask or script.llm, kind, rq.get("place"))
                script.rest()
            else:
                st = script.outline(arts)
            if st:
                hook = dict(text=st["hook"], evidence=st["beats"][0]["evidence"])
                story = dict(id=sid, domain=rq["domain"], title=arts[0]["title"], lang=rq["lang"], voice=rq["voice"], speed=1.05, hook=st["hook"],
                             hook_lines=st["hook_lines"], beats=[hook] + st["beats"], sources=[{k: a[k] for k in ("publisher", "title", "url", "date", "outlet") if k in a} for a in arts], template="news" if kind == "cross" else kind)
                if kind == "cross":
                    story["cross"] = True
                if rq.get("place"):
                    story["place"] = rq["place"]
                for x in st.get("differences") or []:
                    a, b = arts[x["news"]["source"]]["publisher"], arts[x["official"]["source"]]["publisher"]
                    na, nb = (" and ".join(sorted(script.numbers(x[k]["quote"]))) for k in ("news", "official"))
                    story["beats"].insert(-1, dict(text=f"One detail differs. {a} gives {na}, while {b} gives {nb}.", evidence=x["official"], compare=x))
                if st.get("needs_rewrite"):
                    story["needs_rewrite"] = True
                store(sid, story)
                step("Photographing sources", .3)
                store(sid, explore_shots(sid, story, setup, finder) if kind == "explore" else shoot(sid, story, setup))
        from .render import render
        from .footage import prepare
        story = load(sid)
        prepare(story, d)
        store(sid, story)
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

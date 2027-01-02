"""One short, end to end: read pages > write > fact check > capture > narrate and render > review queue."""
import calendar, json, os, re, time, traceback, uuid
from . import DATA, ai, db, reader, script, sources, voice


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


KINDS = {"AI": {"ai", "cross", "learn", "ranking"}, "World": {"world", "cross"}, "Trending": {"trending"}}


def kind_for(domain, urls):
    """A story from news outlets only needs two different outlets, in Global News and in AI News."""
    if domain != "Trending" and all(sources.agency(u) for u in urls):
        return "cross"
    return {"AI": "ai", "World": "world", "Trending": "trending"}[domain]


def create(urls, title=None, domain=None, lang="en", voice_id=None, kind=None, **extra):
    urls = list(dict.fromkeys(urls))[:4]
    domain = domain or (sources.source_for(urls[0]) or {}).get("domain") if urls else None
    if not urls or not all(sources.owners(u) for u in urls):
        raise ValueError("Every link must belong to an official source listed in config/sources.yaml")
    owners = [sources.source_for(u, domain) for u in urls]
    if domain not in KINDS or not all(owners):
        raise ValueError("Every link must belong to one section: AI, World or Trending")
    kind = kind or kind_for(domain, urls)
    if kind not in KINDS[domain]:
        raise ValueError(f"{kind} is not a format for {domain}")
    if kind == "cross" and len({o["name"] for o in owners}) < 2:
        raise ValueError("A story from news outlets needs two different outlets")
    voice_id = voice_id or (lang == "en" and os.environ.get("NIS_VOICE")) or voice.DIYA[lang]
    if voice_id not in voice.VOICES:
        raise ValueError("Unknown voice")
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "short").lower()).strip("-")[:40].strip("-") or "short"
    sid = f"{slug}-{uuid.uuid4().hex[:6]}"
    folder(sid).mkdir(parents=True)
    (folder(sid) / "request.json").write_text(json.dumps(dict(urls=urls, lang=lang, voice=voice_id, domain=domain, kind=kind, title=title, **extra)))
    db.new_short(sid, domain, title or urls[0], urls)
    return sid


def read_article(url, domain=None):
    import trafilatura
    final, body = sources.fetch_again(url)
    text = trafilatura.extract(body, include_comments=False, include_tables=False, favor_precision=False) or ""
    m = trafilatura.extract_metadata(body)
    if sources.source_for(final)["name"] == "arXiv":
        # Only the abstract is evidence. Exclude navigation, recommendations,
        # authors' emails and other papers linked below the submission.
        from lxml import html
        doc = html.fromstring(body.decode("utf-8", errors="replace"))
        abstract = doc.xpath('//blockquote[contains(@class, "abstract")]')
        if not abstract:
            raise ValueError("Missing arXiv abstract")
        text = " ".join(abstract[0].text_content().split()).removeprefix("Abstract:").strip()
    if sources.source_for(final)["name"] == "GitHub":
        # The README is the evidence, not the file list, the sidebar or other people's repositories.
        from lxml import html
        doc = html.fromstring(body.decode("utf-8", errors="replace"))
        readme = doc.xpath('//article[contains(@class, "markdown-body")]')
        if not readme:                         # the page did not render it: ask the API for the same README
            import httpx
            repo = "/".join(final.split("/")[3:5])
            api = httpx.get(f"https://api.github.com/repos/{repo}/readme", timeout=30,
                            headers=dict(sources.UA, Accept="application/vnd.github.html+json"))
            api.raise_for_status()
            readme = html.fromstring(api.text).xpath('//article | //div[contains(@class, "markdown-body")]') or [html.fromstring(api.text)]
        for junk in readme[0].xpath('.//pre | .//code | .//table | .//svg'):
            junk.drop_tree()
        text = "\n".join(" ".join(p.text_content().split()) for p in readme[0].xpath('.//p | .//li | .//h1 | .//h2 | .//h3'))
    if len(text.split()) < 40:
        raise ValueError(f"Could not read enough text from {url}")
    d = ""
    with db.db() as c:
        row = c.execute("SELECT title, published FROM items WHERE url=?", (url,)).fetchone()
    if m and m.date:
        t = time.strptime(m.date, "%Y-%m-%d")
        d = f"{t.tm_mday} {time.strftime('%b %Y', t)}"
        # Some outlets' pages only yield the month, which reads as its first day. The outlet's own feed knows the day.
        if t.tm_mday == 1 and row and abs(calendar.timegm(t) - row["published"]) > 2 * 86400:
            d = ""
    if not d and row:
        t = time.gmtime(row["published"])
        d = f"{t.tm_mday} {time.strftime('%b %Y', t)}"
    owner = sources.source_for(final, domain) or sources.source_for(final)
    if not d and owner["name"] == "GitHub":
        d = time.strftime("%-d %b %Y", time.gmtime())      # the README as read today
    if not d:
        raise ValueError(f"No publication date found for {url}")
    title = (row and row["title"]) or (m and m.title) or ""
    fits = not ai.SOFT.search(title) if owner.get("agency") else ai.relevant(title, text, owner["domain"])      # press stories were matched by event already
    if not fits or sources.sensitive(title + (" " + text[:600] if owner["domain"] != "World" and not owner.get("agency") else ""), owner["domain"] == "World" and ai.sport(title, text)):      # diplomats accuse each other in most World stories
        raise ValueError(f"The article did not pass the {owner['domain']} relevance check")
    return dict(publisher=owner["name"], outlet=False, title=title, url=final, date=d, text=text)


def read_all(urls, kind, domain=None):
    """Every page of the story. A World story survives one outlet being down, as long as two others were read."""
    if kind != "cross":
        return [read_article(u, domain) for u in urls]
    out, why = [], []
    for u in urls:
        try:
            out.append(read_article(u, domain))
        except Exception as exc:
            why.append(f"{sources.source_for(u)['name']}: {type(exc).__name__} {str(exc)[:80]}")
            print("Outlet skipped,", why[-1])
    if len({a["publisher"] for a in out}) < 2:
        raise ValueError("Fewer than two outlets could be read (" + "; ".join(why) + ")")
    return out[:3]


def shoot(sid, story, setup=None):
    """Attach a real capture to every beat."""
    from .capture import Camera
    root = folder(sid) / "shots"
    root.mkdir(exist_ok=True)
    for old in root.parent.glob("publisher-*.json"):
        old.unlink()
    pics, heads, fulls, posts = [], {}, {}, []
    for beat in story["beats"]:
        beat.pop("captures", None)
    with Camera(root, setup) as cam:
        for si, s in enumerate(story["sources"]):
            news = bool(s.get("outlet") or story.get("domain") == "World" or (sources.source_for(s["url"]) or {}).get("agency"))          # these pages show other articles too
            mine = [(i, b) for i, b in enumerate(story["beats"]) if b["evidence"]["source"] == si]
            secondary = [(i, b) for i, b in enumerate(story["beats"])
                         if (b["evidence"].get("also") or {}).get("source") == si]
            if not mine and not secondary and si and not s.get("outlet"):
                if len(posts) < 2 and story.get("template") == "cross":        # the second outlet's post is still shown
                    try:
                        cam.open(s["url"])
                        shot = cam.headline(f"head_{si}", s.get("title", ""), news)
                        if getattr(cam, "found", True):
                            posts.append(dict(source=si, file=f"shots/{shot}"))
                    except Exception as exc:
                        print("Second post not captured:", type(exc).__name__)
                continue
            try:
                cam.open(s["url"])
            except Exception as exc:
                if mine:
                    raise
                print("Secondary page unavailable:", type(exc).__name__)
                continue
            heads[si] = cam.headline(f"head_{si}", s.get("title", ""), news)
            card = cam.post(f"post_{si}", s["url"]) if hasattr(cam, "post") else None
            if card or getattr(cam, "found", True):
                posts.append(dict(source=si, file=f"shots/{card or heads[si]}", **({"picture": True} if card else {})))
            fulls[si] = cam.full(f"full_{si}")
            if sources.source_for(s["url"]).get("images"):
                pics += [dict(p, source=si) for p in cam.images(f"img_{si}", s["publisher"])]
            # News sites often contain unrelated stories. Require the matching headline.
            if news and not getattr(cam, "found", False):
                continue
            if mine and getattr(cam, "found", False) and hasattr(cam, "page"):
                try:
                    from .source_video import capture_video
                    capture_video(cam, s, root.parent, si)
                except Exception as exc:
                    print("Video metadata skipped:", type(exc).__name__)
            for key, lines in (("primary", mine), ("also", secondary)):
                for i, beat in lines:
                    ev = beat["evidence"] if key == "primary" else beat["evidence"]["also"]
                    if not ev.get("quote") or (not i and key == "also"):
                        continue
                    try:
                        q = cam.quote(f"quote_{i}" if key == "primary" else f"also_{i}", ev["quote"])
                    except Exception as exc:
                        print("Passage unavailable:", si, i, type(exc).__name__)
                        continue
                    if q and q[1]:
                        beat.setdefault("captures", {})[key] = dict(file=f"shots/{q[0]}", highlights=q[1], source=si)
                    if key == "primary":
                        beat["_q"] = q
        cam.save_log()
    story["posts"] = posts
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


def hindi(sid, ask=None):
    """Make the Hindi version of a finished short. Returns its story, or None with a note."""
    from . import hindi as H
    from .render import render
    d = folder(sid)
    try:
        if not (ask or os.environ.get("LLM_BASE_URL")) and not all(b.get("text_hi") for b in load(sid)["beats"]):
            raise ValueError("No language model is set")
        original = load(sid)
        st = H.edition(original, ask or script.llm, script.translate if not ask and os.environ.get("LLM_TRANSLATOR") else None)
    except (ValueError, KeyError, TypeError) as e:
        return None, f"Hindi skipped: {e}"
    script.rest()
    # The reference format pairs a Hindi presenter with English caption strips.
    for b, en in zip(st["beats"], original["beats"]):
        b["caption_en"] = en["text"]
    (d / "story-hi.json").write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    render(d / "story-hi.json", d / "video-hi.mp4")
    return json.loads((d / "story-hi.json").read_text(encoding="utf-8")), None      # with the name of who read it


def meta(story):
    """Title, description and tags for the upload, with every source linked."""
    src = "\n".join(f"{s['publisher']}{' (' + s['date'] + ')' if s['date'] else ''}: {s['title']}\n{s['url']}" for s in story["sources"])
    cred = sorted({b["shot"]["credit"] for b in story["beats"] if b.get("shot", {}).get("credit")} | {f"{p['credit']} {p['url']}" for p in story.get("photos", [])})
    cred = sorted(set(cred) | {b["shot"]["bg_credit"] for b in story["beats"] if b.get("shot", {}).get("bg_credit")})
    return dict(title=story["hook"][:95], tags=[story["domain"], "news", "shorts"] + [s["publisher"] for s in story["sources"]],
                description="\n".join(b["text"] for b in story["beats"][1:]) + f"\n\nSources\n{src}\n" + ("\n" + "\n".join(cred) if cred else "")
                + ("\n\narXiv preprint. Results reported by the authors." if story.get("preprint") else "") + "\n\nOriginal explainers. Sources on screen. Subscribe to News In Shorts https://www.youtube.com/@ainewsinshorts\nVoice by " + (story.get("narrator") or voice.narrator(story.get("lang", "en"))) + ("" if reader.owner(story) else " · Synthetic narration") + ". Source excerpts appear alongside illustrative graphics.\n#shorts")


def problems(sid, story=None):
    story = story or load(sid)
    texts = json.loads((folder(sid) / "texts.json").read_text(encoding="utf-8"))
    out = [dict(beat=i, message=m) for i, m in script.check(story, texts)]
    if story.get("domain") not in KINDS:
        out.append(dict(beat=0, message="Only AI, World and Trending stories can be published"))
    if story.get("needs_rewrite"):
        out.append(dict(beat=0, message="draft made without a language model: rewrite the sentences in your own words"))
    return out


def ranking(sid, voice_id):
    """The model ranking: data in, story out, with its tables drawn. The rest is the ordinary render."""
    from . import learn
    found = learn.rankings()
    story, texts = learn.ranking_story(found, sid, voice_id)
    d = folder(sid)
    (d / "texts.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    (d / "shots").mkdir(exist_ok=True)
    for k, b in story["boards"].items():
        learn.draw_board(b, d / "shots" / f"board_{k}.png")
    store(sid, story)
    return story


def run(sid, from_stage="read", ask=None, setup=None, arts=None, finder=None):
    d = folder(sid)
    step = lambda s, p: db.update(sid, status="working", stage=s, progress=p, error=None)
    try:
        if from_stage == "read" and json.loads((d / "request.json").read_text()).get("kind") == "ranking":
            step("Reading the open ranking", .1)
            ranking(sid, json.loads((d / "request.json").read_text())["voice"])
            script.rest()
        elif from_stage == "read":
            rq = json.loads((d / "request.json").read_text())
            step("Reading official pages", .05)
            kind = rq.get("kind") or kind_for(rq["domain"], rq["urls"])
            from . import learn
            arts = arts or (learn.read(rq["lesson"]) if kind == "learn" else read_all(rq["urls"], kind, rq["domain"]))
            (d / "texts.json").write_text(json.dumps([a["text"] for a in arts], ensure_ascii=False), encoding="utf-8")
            step("Writing and fact checking", .15)
            if rq["domain"] not in KINDS or kind not in KINDS[rq["domain"]]:
                raise ValueError("Archived formats are read only")
            from . import broll
            if ask or os.environ.get("LLM_BASE_URL"):
                st = script.write(arts, rq["lang"], ask or script.llm, kind, rq.get("place"), title=rq.get("title"))
                shots = dict(title=arts[0]["title"], domain=rq["domain"], hook=st["hook"], sources=[{k: a[k] for k in ("title", "url")} for a in arts], beats=[dict(text=st["hook"])] + [dict(text=b["text"]) for b in st["beats"]])
                broll.scenes(shots, ask or script.llm)       # which library scenes run behind each line
                script.rest()
            else:
                st = script.outline(arts)
            if st:
                hook = dict(text=st["hook"], evidence=st["beats"][0]["evidence"])
                story = dict(id=sid, domain=rq["domain"], title=arts[0]["title"], lang=rq["lang"], voice=rq["voice"], speed=1.0, hook=st["hook"],
                             hook_lines=st["hook_lines"], beats=[hook] + st["beats"], sources=[{k: a[k] for k in ("publisher", "title", "url", "date", "outlet") if k in a} for a in arts], template=kind)
                story["topics"] = ["learn", learn.find(rq["lesson"])["series"]] if kind == "learn" else ai.topics(arts[0]["title"], arts[0]["text"], arts[0]["url"], rq["domain"])
                story["preprint"] = arts[0]["publisher"] == "arXiv"
                if not ai.allowed(story | {"text": " ".join(b["text"] for b in story["beats"])}):
                    raise ValueError(f"Story did not pass the {rq['domain']} topic check")
                if st.get("needs_rewrite"):
                    story["needs_rewrite"] = True
                if ask or os.environ.get("LLM_BASE_URL"):
                    for b, x in zip(story["beats"], shots["beats"]):
                        if x.get("scenes"):
                            b["scenes"] = x["scenes"]
                store(sid, story)
                step("Photographing sources", .3)
                store(sid, shoot(sid, story, setup))
        from .render import render, story_seed
        from . import broll
        story = load(sid)
        step("Finding footage", .38)
        broll.prepare(story, d)                  # full-screen topic footage for every line
        from . import music
        story["anime"] = False  # Keep news footage photographic, including translations.
        story["music"] = music.choose(story, story_seed(story))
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

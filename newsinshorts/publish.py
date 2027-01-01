"""The automatic edition: find new stories, make shorts, add them to the public site.

Only shorts that pass every fact check are added. `feed.json` in the site folder is the only state,
so this runs the same on a laptop or on a fresh GitHub Actions machine."""
from PIL import Image
import json, os, re, shutil, subprocess, time
from functools import lru_cache
from pathlib import Path
from . import ROOT, ai, audience, db, pipeline, script, sources, viral
from .repace import PACE

KEEP = 100                    # newest shorts kept online (about 350 MB; GitHub Pages allows 1 GB)
TEMPLATE = ROOT / "web" / "site"
STYLE = "documentary"         # only reels in the current style go to YouTube by themselves


def web_copy(src, dst):
    """Phone-size copy: 720x1280, small enough to start quickly on mobile data."""
    tmp = dst.with_suffix(".part.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", "scale=720:1280:flags=lanczos", "-c:v", "libx264", "-preset", "slow",
                    "-crf", "27", "-maxrate", "2200k", "-bufsize", "4400k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "112k", "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(dst)


def add(site, story, video, poster, feed, when=None):
    import cv2
    if not ai.allowed(story | {"text": " ".join(b["text"] for b in story["beats"])}):
        raise ValueError("Only sourced Global and AI stories can be published")
    sid = story["id"]
    (site / "media").mkdir(parents=True, exist_ok=True)
    web_copy(video, site / "media" / f"{sid}.mp4")
    duration = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "csv=p=0", str(site / "media" / f"{sid}.mp4")]))
    cv2.imwrite(str(site / "media" / f"{sid}.jpg"), cv2.resize(cv2.imread(str(poster)), (540, 960), interpolation=cv2.INTER_AREA), [1, 80])
    from . import post
    photo = next(iter(sorted(Path(video).parent.glob("broll*.jpg"))), None)
    mirror = {"youtube": "queued", "ytAuto": True} if os.environ.get("YT_VISIBILITY") in ("private", "public", "unlisted") else {}
    # The app and the story pages show a reel as soon as it is made. Public YouTube uploads follow the same release.
    feed["shorts"].insert(0, dict(**mirror, id=sid, duration=round(duration), pace=PACE, place=story.get("place"), style=STYLE, anime=bool(story.get("anime")), **({"narrator": story["narrator"]} if story.get("narrator", "Diya") != "Diya" else {}), group=story["domain"], domain=story["domain"], topics=story.get("topics", []), preprint=story.get("preprint", False), format="explainer", photos=story.get("photos", []), music=story.get("music"), hook=story["hook"], text=" ".join(b["text"] for b in story["beats"][1:]), lang=story["lang"], pair=story.get("pair", sid), stores=story.get("stores", []), paid=story.get("paid", False), season=story.get("season"),
                                  added=int(when or time.time()), sources=[{k: s[k] for k in ("publisher", "title", "url", "date", "outlet") if k in s} for s in story["sources"]],
                                  proof=[dict(source=b["evidence"]["source"], quote=b["evidence"]["quote"], **({"differs": b["compare"]["news"]} if b.get("compare") else {})) for b in story["beats"][1:]]))
    try:
        post.make(site, feed["shorts"][0], cv2.imread(str(photo)) if photo else None)
    except (OSError, ValueError, KeyError, cv2.error) as exc:
        print("No picture post:", type(exc).__name__, str(exc)[:100])


def load(site):
    f = site / "feed.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else dict(shorts=[], seen=[])


def refresh_slides(site, item):
    """Update flattened archive slides once, keeping the original audio and timing."""
    if not item.get("refresh_slides") or not re.fullmatch(r"[a-zA-Z0-9_-]+", item["id"]):
        return
    src = site / "media" / (item["id"] + ".mp4")
    tmp = src.with_suffix(".part.mp4")
    try:
        length = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "csv=p=0", str(src)], timeout=15))
        from PIL import ImageFont
        from .render import logo_layer
        from .voice import narrator
        tw = ImageFont.truetype(str(ROOT / "assets/fonts/Gloock.ttf"), 27).getlength(credit := "Voice by " + (item.get("narrator") or narrator(item.get("lang", "en"))))
        badge = src.with_suffix(".logo.png")
        Image.fromarray(logo_layer(31)).save(badge)
        graph = ("[0:v]split[back][front];[back]scale=864:1536,crop=720:1280,"
                 "gblur=sigma=1.8,eq=brightness=-0.14[bg];"
                 "[front]scale=660:1174,setsar=1[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
                 "drawtext=fontfile=assets/fonts/Gloock.ttf:fontcolor=white:box=1:"
                 "boxcolor=black@0.67:boxborderw=8:x=(w-tw)/2:y=1010:fontsize=27:"
                 f"text='{credit}':enable='gte(t,{length-3.4})'[t];"
                 f"[t][1:v]overlay={round((720 - tw) / 2 - 45)}:1005:enable='gte(t,{length-3.4})'[v]")      # the logo beside the voice credit
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src.resolve()), "-i", str(badge.resolve()),
                        "-filter_complex", graph, "-map", "[v]", "-map", "0:a", "-c:a", "copy",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-pix_fmt",
                        "yuv420p", "-movflags", "+faststart", str(tmp.resolve())],
                       cwd=ROOT, check=True, timeout=240)
        tmp.replace(src)
        item.pop("refresh_slides")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("Retaining original slideshow", src.name, type(exc).__name__)
    finally:
        tmp.unlink(missing_ok=True)
        src.with_suffix(".logo.png").unlink(missing_ok=True)


def save(site, feed):
    removed = set()
    f = ROOT / "config" / "removed.txt"
    if f.exists():
        removed = {l.split("#")[0].strip() for l in f.read_text().splitlines()} - {""}
    feed["shorts"] = [s for s in sorted(feed["shorts"], key=lambda s: -s["added"]) if s["id"] not in removed and ai.allowed(s)][:KEEP]
    for item in feed["shorts"]:
        item["group"] = item["domain"]
        if not item.get("topics"):
            ref = item["sources"][0]
            item["topics"] = ai.topics(ref["title"], item.get("text", ""), ref["url"], item["domain"])
    feed["seen"] = [url for url in feed["seen"][-1500:] if sources.source_for(url)]
    feed["updated"] = int(time.time())
    shutil.copytree(TEMPLATE, site, dirs_exist_ok=True)
    (site / "fonts").mkdir(exist_ok=True)
    for n in ("Anton.ttf", "InterDisplay-Medium.otf", "InterDisplay-SemiBold.otf"):
        shutil.copy(ROOT / "assets" / "fonts" / n, site / "fonts" / n)
    (site / ".nojekyll").touch()
    from . import post
    for item in feed["shorts"]:
        refresh_slides(site, item)
        item["hook"], item["text"] = script.unquote(item["hook"]), " ".join(script.unquote(x) for x in re.split(r"(?<=[.!?।]) ", item["text"]))
        item["added"] = min(item["added"], int(time.time()))          # nothing waits: older feeds held reels back until a peak hour
        if item.get("post") != post.VERSION or not (site / "media" / (item["id"] + "-post.jpg")).is_file():
            item.pop("post", None)
            if (site / "media" / (item["id"] + ".mp4")).is_file() and os.environ.get("NIS_POSTS", "1") == "1":
                try:
                    post.make(site, item)
                except Exception as exc:                                # a missing picture must not stop an edition
                    print("No picture post:", type(exc).__name__, str(exc)[:100])
    feed["publishers"] = sources.publishers()                         # the app accepts exactly these
    live = {s["id"] for s in feed["shorts"]}
    for m in (site / "media").glob("*"):
        if m.stem.removesuffix("-post") not in live:
            m.unlink()
    (site / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


ROUTINE = r"invit\w+ (?:public )?comment|request\w* for (?:comment|information|proposal)|comment period|consultation|newsletter|vacanc|webinar|alumn|known exploited|enforcement action|annual report|\bAPOD\b|meeting for the state|action plan|snapshot|bulletin|rapport|informe|flash update|situation (?:report|update)|sitrep|call for (?:papers|proposals|abstracts)"      # true, but nobody stops scrolling for it


def ai_queue(feed, domain="AI", signals=None):
    """The most followed stories first, never one the channel just told, and with changing subjects and sources."""
    history = [s for s in feed["shorts"] if s.get("lang") == "en" and ai.allowed(s) and s["domain"] == domain]
    recent = [s["sources"][0]["publisher"] for s in history[:4]]
    fields = [(s.get("topics") or ["", ""])[min(1, len(s.get("topics") or [""]) - 1)] for s in history[:3]]
    pool = sources.topics(100, feed["seen"]).get(domain, [])
    floor = {"AI": 10, "World": 6, "Trending": 0}[domain]
    choices = [c for c in pool if c["score"] >= floor and not re.search(ROUTINE, c["title"], re.I)]
    found, voted = signals or outside()
    before, known = viral.told(feed), audience.learn(feed)
    for c in choices:
        c["heat"], c["repeat"] = viral.heat(c, found, voted), viral.repeat(c, before)
    choices = [c for c in choices if c["repeat"] < 100]         # told in the last two days
    def rank(c):
        item = c["items"][0]
        tags = ai.topics(item["title"], item["summary"], item["url"], domain)
        topic = tags[min(1, len(tags) - 1)]
        lab = item["publisher"]
        outlets = len({i["publisher"] for i in c["items"]})
        if domain == "World":       # what people follow right now; official bodies and the followed countries count a little more
            preferred = 10 * any(not sources.agency(i["url"]) for i in c["items"]) + 6 * bool(set(tags) & FOLLOWED) - viral.tired(item["title"], topic, before)
            if "sports" in tags:       # about every third global story is sport, and one that several outlets cover
                preferred += (10 if "sports" not in fields else -24) - (14 if outlets < 2 else 0)
        else:                       # an event the press agrees on, a lab's own post, then a paper
            preferred = 8 if outlets > 1 else 20 if lab in {"Anthropic", "OpenAI"} else 14 if lab == "arXiv" else 0
            preferred += 8 * bool({"race", "chips", "around"} & set(tags))
        return .6 * c["score"] + 1.1 * c["heat"] + 10 * audience.score(known, tags, domain) - c["repeat"] + preferred - 19 * recent.count(lab) * (domain == "AI") - 11 * fields.count(topic)
    return sorted(choices, key=rank, reverse=True)


@lru_cache(1)
def outside():
    """What people search for and vote for now, read once per edition."""
    found, voted = viral.trends(), viral.votes()
    print(f"Signals: {len(found)} searches, {len(voted)} front-page stories")
    return found, voted


HOT = 60                            # heat of a story that goes first
FOLLOWED = {"usa", "japan", "russia", "india", "uk", "france"}


def with_lessons(feed, news):
    """AI News alternates news and "How it works". An event several outlets report right now goes first, and the model ranking when it is due."""
    from . import learn
    told = [s for s in feed["shorts"] if s.get("lang") == "en" and s["domain"] == "AI"]
    hot = [c for c in news if len({i["publisher"] for i in c["items"]}) >= 3 and time.time() - max(i["published"] for i in c["items"]) < 10 * 3600][:1]
    from .manager import order
    news, lessons = order([c for c in news if c not in hot], feed), learn.queue(feed)
    first = lessons if not told or told[0].get("topics", [""])[0] != "learn" else news
    second = news if first is lessons else lessons
    out = list(hot)
    if learn.ranking_due(feed, found := learn.rankings()) and len(found) >= 3:
        out.append(dict(domain="AI", kind="ranking", title="Which AI model leads right now", score=60, publishers=["Arena"], leaders={k: v[2][0]["name"] for k, v in found.items()},
                        items=[dict(url=learn.PAGE, title="Which AI model leads right now", summary="", publisher="Arena", domain="AI", published=time.time())]))
    for k in range(max(len(first), len(second))):
        out += first[k:k + 1] + second[k:k + 1]
    return out


def section_queue(feed, groups=None):
    """Interleave Global News, AI News and a trending repository, then round again."""
    wanted = [g for g in ("World", "AI", "Trending") if not groups or g in groups]
    queues = {g: ai_queue(feed, g) for g in wanted}
    if "AI" in queues:
        queues["AI"] = with_lessons(feed, queues["AI"])
    from . import manager
    for g in ("World", "Trending"):                       # AI already alternates lessons and news; its news is ordered in with_lessons
        if g in queues:
            queues[g] = manager.order(queues[g], feed)
    history = [s["domain"] for s in feed["shorts"] if s.get("lang") == "en"][:6]
    # The section seen least lately goes first: world news and AI (lessons and news in turn) share most of the day.
    order = sorted(wanted, key=lambda g: history.count(g) * {"World": .8, "AI": .9, "Trending": 1.9}[g])
    out = []
    # What everybody is talking about right now does not wait for its turn.
    hot = max(((c["heat"], g, n) for g, q in queues.items() for n, c in enumerate(q) if c.get("heat", 0) >= HOT), default=None)
    if hot:
        out.append(dict(queues[hot[1]].pop(hot[2]), domain=hot[1]))
    while any(queues.values()):
        for g in order:
            if queues[g]:
                out.append(dict(queues[g].pop(0), domain=g))
    return out


def urls_for(c):
    """One page per explainer, except stories from news outlets, which need two different outlets."""
    first = c["items"][0]
    if c["domain"] == "Trending" or c.get("kind") or not sources.agency(first["url"]):
        return [first["url"]]
    official = [i for i in c["items"] if not sources.agency(i["url"])]
    if official:
        return [official[0]["url"]]
    out, seen = [], set()
    for i in c.get("items_all") or c["items"]:
        if i["publisher"] not in seen:
            seen.add(i["publisher"]); out.append(i["url"])
    return out[:4]                              # a spare or two, in case an outlet cannot be read


def versions(sid, notes):
    """The English short, and the Hindi one when its translation passes."""
    d = pipeline.folder(sid)
    out = [(pipeline.load(sid), d / "video.mp4", d / "video.jpg")]
    if os.environ.get("NIS_HINDI", "1") == "1":
        try:
            st, why = pipeline.hindi(sid)
        except Exception as exc:
            st, why = None, "Hindi skipped: " + str(exc)[:120]
        if st:
            out.append((st, d / "video-hi.mp4", d / "video-hi.jpg"))
        else:
            notes.append(f"{out[0][0]['hook']} {why}")
    if os.environ.get("NIS_BANGLA", "1") == "1" and os.environ.get("LLM_BASE_URL"):
        from . import bangla, render
        try:
            bn = bangla.edition(out[0][0], script.llm, script.translate if os.environ.get("LLM_TRANSLATOR") else None)
            script.rest()
            path = d / "story-bn.json"
            path.write_text(json.dumps(bn, ensure_ascii=False), encoding="utf-8")
            render.render(path, d / "video-bn.mp4")
            out.append((bn, d / "video-bn.mp4", d / "video-bn.jpg"))
        except Exception as exc:
            notes.append(f"Bangla skipped for {sid}: {type(exc).__name__} {str(exc)[:120]}")
    return out


def hold(vs, held):
    for st, video, poster in vs:
        d = held / st["id"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "story.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        shutil.copy(video, d / "video.mp4")
        shutil.copy(poster, d / "video.jpg")


def approve(site, held):
    """Publish shorts that were held back, after a person has watched them."""
    site, feed = Path(site), load(Path(site))
    for d in sorted(p.parent for p in Path(held).rglob("story.json")):
        st = json.loads((d / "story.json").read_text(encoding="utf-8"))
        if st["id"] not in {x["id"] for x in feed["shorts"]}:
            add(site, st, d / "video.mp4", d / "video.jpg", feed)
            print("Published", st["id"])
    save(site, feed)


def put_online(site, log=print):
    """Publish what is ready now. If that fails, the last step of the workflow tries again."""
    if os.environ.get("NIS_PUSH"):
        try:
            r = subprocess.run(["bash", os.environ["NIS_PUSH"], str(site)], capture_output=True, text=True, timeout=600)
            log((r.stdout or r.stderr).strip()[-300:])
        except (OSError, subprocess.TimeoutExpired) as e:
            log(f"Could not put the site online yet ({type(e).__name__})")


def run(site, limit=3, log=print, groups=None):
    site = Path(site)
    from .mirror import live_publisher
    send = live_publisher(site, log)
    feed, notes, made, stop = load(site), [], 0, time.time() + 60 * float(os.environ.get("NIS_MINUTES", 80))
    _, report = sources.discover(log)
    notes += [f"Source not readable: {r['source']} ({r['error'].splitlines()[0]})" for r in report if not r["ok"]] + \
             [f"No stories found on: {r['source']}" for r in report if r["ok"] and not r["items"]]
    if groups and not set(groups) <= set(ai.SECTIONS):
        raise ValueError("Groups are AI, World and Trending")
    if os.environ.get("NIS_SCHEDULED") == "1":          # another edition may have run since the timer looked
        from . import slots
        go, limit, _ = slots.due(feed.get("editions", []), salt=os.environ.get("SLOT_SALT", ""))
        if not go:
            log("Today's reels up to this hour are already made")
            return 0
    for s in feed["shorts"]:                             # reels in an older style stay on the site only
        if s.get("youtube") == "queued" and s.get("style") != STYLE:
            s["ytAuto"] = False
    queue = section_queue(feed, groups)
    attempts = 0
    while queue and made < limit and attempts < max(5, limit * 3) and time.time() < stop:
        c = queue.pop(0)
        if not c.get("kind") and viral.repeat(c, viral.told(feed)) >= 100:      # a story made a minute ago covers it
            continue
        attempts += 1
        item = c["items"][0]
        # One primary source per explainer so a similar paper cannot supply
        # a result, metric or comparison about a different model.
        try:
            sid = pipeline.create(urls_for(c), item["title"], c["domain"], voice_id=os.getenv("NIS_VOICE"), kind=c.get("kind"), **({"lesson": c["lesson"]} if c.get("lesson") else {}))
            pipeline.run(sid)
            row = db.shorts(sid)[0]
            if row["status"] != "review":
                raise ValueError(row["error"] or row["status"])
            if bad := pipeline.problems(sid):
                raise ValueError(", ".join(p["message"] for p in bad))
            # Release the verified original before spending minutes rendering translations.
            if send:
                d = pipeline.folder(sid)
                vs = [(pipeline.load(sid), d / "video.mp4", d / "video.jpg")]
            else:
                vs = versions(sid, notes)
            for v in reversed(vs):
                add(site, *v, feed)
            for s in feed["shorts"][:len(vs)]:
                s["heat"] = c.get("heat", 0)
            if c.get("kind") == "learn":
                feed.setdefault("learned", {})[c["lesson"]] = int(time.time())
            elif c.get("kind") == "ranking":
                feed["ranking"] = dict(at=int(time.time()), leaders=c["leaders"])
            else:
                feed["seen"] += [i["url"] for i in (c.get("items_all") or [item])] if len(urls_for(c)) > 1 or c["domain"] == "World" else [item["url"]]
            feed["editions"] = [t for t in feed.get("editions", []) if t > time.time() - 3 * 86400] + [int(time.time())]
        except Exception as exc:
            notes.append(f"Skipped {item['title'][:80]} ({type(exc).__name__}: {str(exc)[:160]})")
            log(notes[-1])
            continue
        save(site, feed)
        if send:
            send(feed, {sid})
            put_online(site, log)
            translations = versions(sid, notes)[1:]
            for v in reversed(translations):
                try:
                    add(site, *v, feed)
                    feed["shorts"][0]["heat"] = c.get("heat", 0)
                except Exception as exc:
                    log("Translation skipped: " + type(exc).__name__)
            if translations:
                save(site, feed)
                ids = {v[0]["id"] for v in translations}
                from .growth import languages
                if "en" not in languages():
                    send(feed, ids)
                put_online(site, log)
        else:
            put_online(site, log)
        made += 1
        notes.append(f"Added {ai.LABEL[c['domain']]} short: {row['title']}")
        log(notes[-1])
    save(site, feed)
    out = f"## {made} new shorts\n\n" + "\n".join("- " + x.replace("\n", " ") for x in notes) + "\n"
    log(out)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(out)
    return made


def remake(site, only=None, log=print):
    """Make published shorts again with the current voice, pacing and music. Each keeps its id, place and date;
    one that no longer passes every check keeps its old video."""
    site = Path(site)
    feed, notes, done = load(site), [], 0
    firsts = [s for s in feed["shorts"] if ai.allowed(s) and s["lang"] == "en" and (not only or s["id"] in only)]
    for s in firsts:
        old = s["id"]
        try:
            sid = pipeline.create([x["url"] for x in s["sources"]], s["hook"], s["domain"])
            pipeline.run(sid)
            row = db.shorts(sid)[0]
            if row["status"] != "review" or pipeline.problems(sid):
                raise ValueError(row["error"] or "Review required")
            vs = versions(sid, notes)
            for st, video, poster in vs:
                new = old if st["lang"] == "en" else f"{old}-{st['lang']}"
                st = dict(st, id=new, pair=old)
                before = next((x for x in feed["shorts"] if x["id"] == new), None)
                tmp = dict(shorts=[], seen=[])
                add(site, st, video, poster, tmp, when=(before or s)["added"])
                item = tmp["shorts"][0]
                for field in ("youtube", "ytAuto", "ytSamples", "ytAt", "ytTry"):
                    item.pop(field, None)
                    if before and field in before:
                        item[field] = before[field]
                if item.get("youtube") == "queued":
                    item["ytAuto"] = True              # the new version may go to YouTube
                if before:
                    feed["shorts"][feed["shorts"].index(before)] = item
                else:
                    feed["shorts"].insert(feed["shorts"].index(next(x for x in feed["shorts"] if x["id"] == old)) + 1, item)
                log(f"Made again: {new}")
            made = {st["id"] if st["lang"] == "en" else f"{old}-{st['lang']}" for st, *_ in vs} | {old}
            # a translation that is refused now must not stay in its old form, unless people may already have watched it on YouTube
            stale = {f"{old}-{lang}" for lang in ("hi", "bn")} - made
            feed["shorts"] = [x for x in feed["shorts"] if x["id"] not in stale or x.get("youtube") not in (None, "queued", "held")]
            done += 1
            save(site, feed)
            put_online(site, log)
        except Exception as e:
            notes.append(f"Kept the old video for {old} ({type(e).__name__}: {e})"[:300])
            log(notes[-1])
    save(site, feed)
    out = f"## {done} of {len(firsts)} stories made again\n\n" + "\n".join("- " + x for x in notes) + "\n"
    log(out)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(out)
    return done

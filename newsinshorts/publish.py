"""The automatic edition: find new stories, make shorts, add them to the public site.

Only shorts that pass every fact check are added. `feed.json` in the site folder is the only state,
so this runs the same on a laptop or on a fresh GitHub Actions machine."""
from PIL import Image
import json, os, re, shutil, subprocess, time
from pathlib import Path
from . import ROOT, db, explore, news, pipeline, script, shop, sources

KEEP = 100                    # newest shorts kept online (about 350 MB; GitHub Pages allows 1 GB)
TEMPLATE = ROOT / "web" / "site"


def web_copy(src, dst):
    """Phone-size copy: 720x1280, small enough to start quickly on mobile data."""
    tmp = dst.with_suffix(".part.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", "scale=720:1280:flags=lanczos", "-c:v", "libx264", "-preset", "slow",
                    "-crf", "27", "-maxrate", "2200k", "-bufsize", "4400k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "112k", "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(dst)


def add(site, story, video, poster, feed, when=None):
    import cv2
    sid = story["id"]
    (site / "media").mkdir(parents=True, exist_ok=True)
    web_copy(video, site / "media" / f"{sid}.mp4")
    cv2.imwrite(str(site / "media" / f"{sid}.jpg"), cv2.resize(cv2.imread(str(poster)), (540, 960), interpolation=cv2.INTER_AREA), [1, 80])
    if story.get("template") == "shop":                  # a newer short replaces the old one for the same product
        feed["shorts"] = [s for s in feed["shorts"] if not (s.get("place") == story["place"] and s["lang"] == story["lang"] and s["group"] == "Shop")]
    mirror = {"youtube": "queued", "ytAuto": True} if os.environ.get("YT_VISIBILITY") in ("private", "public", "unlisted") else {}
    if when is None and os.environ.get("NIS_RELEASE_NOW") != "1":     # each language goes out at its own audience's peak
        from . import slots
        taken = [x["added"] for x in feed["shorts"] if x["lang"] == story["lang"] and x["added"] > time.time() - 3600]
        when = slots.release(story["lang"], taken=taken)
    feed["shorts"].insert(0, dict(**mirror, id=sid, place=story.get("place"), group=sources.group_of(story["domain"]) if story.get("template") not in ("explore",) else "Explore", domain=story["domain"], photos=story.get("photos", []), hook=story["hook"], text=" ".join(b["text"] for b in story["beats"][1:]), lang=story["lang"], pair=story.get("pair", sid), stores=story.get("stores", []), paid=story.get("paid", False), season=story.get("season"),
                                  added=int(when or time.time()), sources=[{k: s[k] for k in ("publisher", "title", "url", "date", "outlet") if k in s} for s in story["sources"]],
                                  proof=[dict(source=b["evidence"]["source"], quote=b["evidence"]["quote"], **({"differs": b["compare"]["news"]} if b.get("compare") else {})) for b in story["beats"][1:]]))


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
        tw = ImageFont.truetype(str(ROOT / "assets/fonts/Gloock.ttf"), 27).getlength(credit := "Voice by " + ("Emma" if item.get("lang", "en") == "en" else "Diya"))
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
    feed["shorts"] = [s for s in sorted(feed["shorts"], key=lambda s: -s["added"]) if s["id"] not in removed][:KEEP]
    feed["seen"], feed["updated"] = feed["seen"][-1500:], int(time.time())
    shutil.copytree(TEMPLATE, site, dirs_exist_ok=True)
    (site / "fonts").mkdir(exist_ok=True)
    for n in ("Anton.ttf", "InterDisplay-Medium.otf", "InterDisplay-SemiBold.otf"):
        shutil.copy(ROOT / "assets" / "fonts" / n, site / "fonts" / n)
    (site / ".nojekyll").touch()
    for item in feed["shorts"]:
        refresh_slides(site, item)
    live = {s["id"] for s in feed["shorts"]}
    for m in (site / "media").glob("*"):
        if m.stem not in live:
            m.unlink()
    (site / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


ROUTINE = r"invit\w+ (?:public )?comment|request\w* for (?:comment|information|proposal)|comment period|consultation|newsletter|vacanc|webinar|alumn|known exploited|enforcement action|annual report|\bAPOD\b|meeting for the state|action plan|snapshot|bulletin|rapport|informe|flash update|situation (?:report|update)|sitrep|call for (?:papers|proposals|abstracts)"      # true, but nobody stops scrolling for it


def tech_queue(skip):
    """Best story of each domain first, so one busy agency cannot fill the edition. Then the model picks for a general audience."""
    t = {d: v for d, v in sources.topics(4, skip).items() if sources.group_of(d) != "News" or d in ("Economy", "Health")}
    flat = [c for r in range(4) for c in sorted((v[r] for v in t.values() if len(v) > r), key=lambda c: -c["score"]) if c["score"] >= 15 and not re.search(ROUTINE, c["title"], re.I)]
    return script.choose(flat[:24], 6, script.llm) if flat else []


def versions(sid, notes):
    """The English short, and the Hindi one when its translation passes."""
    d = pipeline.folder(sid)
    out = [(pipeline.load(sid), d / "video.mp4", d / "video.jpg")]
    if os.environ.get("NIS_HINDI", "1") == "1":
        st, why = pipeline.hindi(sid)
        if st:
            out.append((st, d / "video-hi.mp4", d / "video-hi.jpg"))
        else:
            notes.append(f"{out[0][0]['hook']} {why}")
    if os.environ.get("NIS_BANGLA", "1") == "1" and os.environ.get("LLM_BASE_URL"):
        from . import bangla, render
        try:
            bn = bangla.edition(out[0][0], script.llm)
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


ORDER = ["News", "Tech", "Explore", "Shop"]


def by_time(hour):
    """What people want at this hour in India. The first group gets the first short."""
    if 4 <= hour < 11:
        return ["News", "Tech", "Explore", "Shop"]
    if 11 <= hour < 16:
        return ["Tech", "Shop", "News", "Explore"]
    if 16 <= hour < 20:
        return ["News", "Explore", "Tech", "Shop"]
    return ["Explore", "Tech", "News", "Shop"]


def put_online(site, log=print):
    """Publish what is ready now. If that fails, the last step of the workflow tries again."""
    if os.environ.get("NIS_PUSH"):
        try:
            r = subprocess.run(["bash", os.environ["NIS_PUSH"], str(site)], capture_output=True, text=True, timeout=600)
            log((r.stdout or r.stderr).strip()[-300:])
        except (OSError, subprocess.TimeoutExpired) as e:
            log(f"Could not put the site online yet ({type(e).__name__})")


def run(site, limit=3, log=print, groups=None):
    site, held = Path(site), Path(os.environ.get("NIS_HELD", "held"))
    feed, notes, made, stop = load(site), [], 0, time.time() + 60 * float(os.environ.get("NIS_MINUTES", 80))
    _, report = sources.discover(log)
    notes += [f"Source not readable: {r['source']} ({r['error'].splitlines()[0]})" for r in report if not r["ok"]] + \
             [f"No stories found on: {r['source']}" for r in report if r["ok"] and not r["items"]]
    groups = [g for g in by_time(time.gmtime(time.time() + 19800).tm_hour) if not groups or g in groups]
    queues, tries, spare, looked = {}, dict.fromkeys(groups, 0), None, 0
    trust = os.environ.get("NIS_NEWS_AUTO") == "1"
    plan = [groups[i % len(groups)] for i in range(limit)]
    while plan and time.time() < stop:
        g = plan.pop(0)
        if g not in queues:
            queues[g] = dict(Tech=lambda: tech_queue(feed["seen"]), Explore=lambda: explore.queue(feed["seen"]), Shop=lambda: shop.queue(feed["seen"]), News=lambda: sources.news_stories(feed["seen"])[:14])[g]()
        if not queues[g] or tries[g] >= 5:
            notes.append(f"{g}: nothing more passed this time")
            rest = [x for x in groups if x != g and queues.get(x, 1) and tries[x] < 5]
            if rest and "Tech" in rest:                      # fill the gap rather than leave the edition short
                plan.append("Tech")
            continue
        c, tries[g] = queues[g].pop(0), tries[g] + 1
        voice = os.environ.get("NIS_VOICE") or "en-IN-NeerjaNeural"
        name = c.get("title") or c.get("name")
        try:
            if g == "Explore":
                used = [c["page"]] + ([c["more"]] if c.get("more") else [])
                sid = pipeline.create(used, c["name"], c["domain"], voice_id=voice, kind="explore", place=c["name"], photos=c["photos"])
                pipeline.run(sid)
            elif g == "Shop":
                used = [shop.key(c)]
                sid = pipeline.create([c["page"]], c["name"], "Shop", voice_id=voice, kind="shop", place=c["name"])
                pipeline.run(sid)
            elif g == "News":
                used = [i["url"] for i in c["items"]]
                arts = news.gather(c, pipeline.read_article, log)
                cross = bool(arts) and all(a["outlet"] for a in arts)
                if cross and spare is None:
                    spare = (c, arts)                             # keep the best one in case nothing has an official page
                if not arts or cross:
                    looked += 1
                    if not queues[g] and spare:
                        c, arts = spare
                        name, used = c["title"], [i["url"] for i in c["items"]]
                if not arts or (cross and queues[g]):
                    tries[g] -= 1; plan.insert(0, g); continue      # cheap to look, so it does not use up a try
                sid = pipeline.create([a["url"] for a in arts], c["title"], c["domain"], voice_id=voice, kind="cross" if arts[0]["outlet"] else "news")
                pipeline.run(sid, arts=arts)
            else:
                pubs, urls, used = set(), [], [i["url"] for i in c["items"]]
                for i in c["items"]:
                    if i["publisher"] not in pubs:
                        pubs.add(i["publisher"]); urls.append(i["url"])
                sid = pipeline.create(urls, c["title"], c["domain"], voice_id=voice)
                pipeline.run(sid)
        except Exception as e:
            notes.append(f"Skipped: {name} ({type(e).__name__}: {e})"[:300]); plan.insert(0, g); continue
        row = db.shorts(sid)[0]
        bad = pipeline.problems(sid) if row["status"] == "review" and g != "Shop" else None      # shop facts were checked before rendering
        feed["seen"] += used
        if row["status"] != "review" or bad:
            notes.append(f"Skipped: {name} ({row['error'] or '; '.join(p['message'] for p in bad)})")
            log(notes[-1]); plan.insert(0, g); continue
        st = pipeline.load(sid)
        vs = versions(sid, notes)
        x = next((b["compare"] for b in st["beats"] if b.get("compare")), None)
        if x or (st.get("cross") and not trust):             # no official page, or a disagreement: a person decides
            hold(vs, held)
            notes.append(f"**Held for you to check:** {row['title']}. " + (f"Report: \"{x['news']['quote']}\" Official: \"{x['official']['quote']}\"" if x else
                         "No official page yet. Every line is backed by two channels: " + ", ".join(s["publisher"] for s in st["sources"])))
            log(notes[-1]); continue
        for v in vs[::-1]:
            add(site, *v, feed)
        save(site, feed)
        put_online(site, log)
        made += 1
        notes.append(f"Added to {g}: {row['title']}")
        log(notes[-1])
    if looked:
        notes.append(f"News: {looked} widely reported stories had no official page")
    save(site, feed)
    out = f"## {made} new shorts\n\n" + "\n".join("- " + x.replace("\n", " ") for x in notes) + "\n"
    log(out)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(out)
    return made


EXAMPLES = {"navic-is-back": "navic", "300-million-stars": "roman"}      # hand-built shorts kept in examples/


def remake(site, only=None, log=print):
    """Make published shorts again with the current voice, pacing and music. Each keeps its id, place and date;
    one that no longer passes every check keeps its old video."""
    from . import render
    site = Path(site)
    feed, notes, done = load(site), [], 0
    work = Path(os.environ.get("NIS_REMAKE", "remake")); work.mkdir(exist_ok=True)
    firsts = [s for s in feed["shorts"] if s["lang"] == "en" and (not only or s["id"] in only)]
    for s in firsts:
        old = s["id"]
        try:
            if old in EXAMPLES:
                vs = []
                for f in sorted((ROOT / "examples" / EXAMPLES[old]).glob("story*.json")):
                    st = json.loads(f.read_text(encoding="utf-8"))
                    out = work / f"{f.stem}-{old}.mp4"
                    render.render(f, out)
                    vs.append((st, out, out.with_suffix(".jpg")))
            else:
                kind = dict(Tech="tech", Explore="explore", News="news", Shop="shop")[s["group"]]
                extra = dict(place=s["place"], photos=s.get("photos", [])) if kind == "explore" else dict(place=s["place"]) if kind == "shop" else {}
                sid = pipeline.create([x["url"] for x in s["sources"]], s["hook"], s["domain"], voice_id="en-IN-NeerjaNeural", kind=kind, **extra)
                pipeline.run(sid)
                row = db.shorts(sid)[0]
                bad = pipeline.problems(sid) if row["status"] == "review" and kind != "shop" else None
                if row["status"] != "review" or bad:
                    raise ValueError(row["error"] or "; ".join(p["message"] for p in bad))
                vs = versions(sid, notes)
            for st, video, poster in vs:
                new = old if st["lang"] == "en" else f"{old}-{st['lang']}"
                st = dict(st, id=new, pair=old)
                before = next((x for x in feed["shorts"] if x["id"] == new), None)
                tmp = dict(shorts=[], seen=[])
                add(site, st, video, poster, tmp, when=(before or s)["added"])
                item = tmp["shorts"][0]
                for field in ("youtube", "ytAuto", "ytSamples"):
                    item.pop(field, None)
                    if before and field in before:
                        item[field] = before[field]
                if before:
                    feed["shorts"][feed["shorts"].index(before)] = item
                else:
                    feed["shorts"].insert(feed["shorts"].index(next(x for x in feed["shorts"] if x["id"] == old)) + 1, item)
                log(f"Made again: {new}")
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

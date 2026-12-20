"""The automatic edition: find new stories, make shorts, add them to the public site.

Only shorts that pass every fact check are added. `feed.json` in the site folder is the only state,
so this runs the same on a laptop or on a fresh GitHub Actions machine."""
import json, os, shutil, subprocess, time
from pathlib import Path
from . import ROOT, db, explore, news, pipeline, script, sources

KEEP = 60                     # newest shorts kept online (about 400 MB; GitHub Pages allows 1 GB)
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
    feed["shorts"].insert(0, dict(id=sid, group=sources.group_of(story["domain"]) if story.get("template") != "explore" else "Explore", domain=story["domain"], photos=story.get("photos", []), hook=story["hook"], text=" ".join(b["text"] for b in story["beats"][1:]), lang=story["lang"],
                                  added=int(when or time.time()), sources=[{k: s[k] for k in ("publisher", "title", "url", "date", "outlet") if k in s} for s in story["sources"]],
                                  proof=[dict(source=b["evidence"]["source"], quote=b["evidence"]["quote"], **({"differs": b["compare"]["news"]} if b.get("compare") else {})) for b in story["beats"][1:]]))


def load(site):
    f = site / "feed.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else dict(shorts=[], seen=[])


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
    live = {s["id"] for s in feed["shorts"]}
    for m in (site / "media").glob("*"):
        if m.stem not in live:
            m.unlink()
    (site / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def tech_queue(skip):
    """Best story of each domain first, so one busy agency cannot fill the edition. Then the model picks for a general audience."""
    t = {d: v for d, v in sources.topics(4, skip).items() if sources.group_of(d) != "News" or d in ("Economy", "Health")}
    flat = [c for r in range(4) for c in sorted((v[r] for v in t.values() if len(v) > r), key=lambda c: -c["score"]) if c["score"] >= 15]
    return script.choose(flat[:24], 6, script.llm) if flat else []


def hold(sid, held):
    d = held / sid
    d.mkdir(parents=True, exist_ok=True)
    for n in ("story.json", "video.mp4", "video.jpg"):
        shutil.copy(pipeline.folder(sid) / n, d / n)


def approve(site, held):
    """Publish shorts that were held back, after a person has watched them."""
    site, feed = Path(site), load(Path(site))
    for d in sorted(p.parent for p in Path(held).rglob("story.json")):
        st = json.loads((d / "story.json").read_text(encoding="utf-8"))
        if st["id"] not in {x["id"] for x in feed["shorts"]}:
            add(site, st, d / "video.mp4", d / "video.jpg", feed)
            print("Published", st["id"])
    save(site, feed)


ORDER = ["Tech", "Explore", "News"]
VOICE = dict(Tech=["af_heart", "am_michael"], Explore=["bm_george"], News=["am_michael", "af_heart"])


def run(site, limit=3, log=print, groups=None):
    site, held = Path(site), Path(os.environ.get("NIS_HELD", "held"))
    feed, notes, made, stop = load(site), [], 0, time.time() + 60 * float(os.environ.get("NIS_MINUTES", 80))
    _, report = sources.discover(log)
    notes += [f"Source not readable: {r['source']} ({r['error'].splitlines()[0]})" for r in report if not r["ok"]] + \
             [f"No stories found on: {r['source']}" for r in report if r["ok"] and not r["items"]]
    groups = [g for g in ORDER if not groups or g in groups]
    queues, tries, spare, looked = {}, dict.fromkeys(groups, 0), None, 0
    trust = os.environ.get("NIS_NEWS_AUTO") == "1"
    plan = [groups[i % len(groups)] for i in range(limit)]
    while plan and time.time() < stop:
        g = plan.pop(0)
        if g not in queues:
            queues[g] = dict(Tech=lambda: tech_queue(feed["seen"]), Explore=lambda: explore.queue(feed["seen"]), News=lambda: sources.news_stories(feed["seen"])[:14])[g]()
        if not queues[g] or tries[g] >= 5:
            notes.append(f"{g}: nothing more passed this time")
            rest = [x for x in groups if x != g and queues.get(x, 1) and tries[x] < 5]
            if rest and "Tech" in rest:                      # fill the gap rather than leave the edition short
                plan.append("Tech")
            continue
        c, tries[g] = queues[g].pop(0), tries[g] + 1
        voice = os.environ.get("NIS_VOICE") or VOICE[g][len(feed["shorts"]) % len(VOICE[g])]
        name = c.get("title") or c.get("name")
        try:
            if g == "Explore":
                used = [c["page"]] + ([c["more"]] if c.get("more") else [])
                sid = pipeline.create(used, c["name"], c["domain"], voice_id=voice, kind="explore", place=c["name"], photos=c["photos"])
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
        bad = pipeline.problems(sid) if row["status"] == "review" else None
        feed["seen"] += used
        if row["status"] != "review" or bad:
            notes.append(f"Skipped: {name} ({row['error'] or '; '.join(p['message'] for p in bad)})")
            log(notes[-1]); plan.insert(0, g); continue
        st, d = pipeline.load(sid), pipeline.folder(sid)
        x = next((b["compare"] for b in st["beats"] if b.get("compare")), None)
        if x or (st.get("cross") and not trust):             # no official page, or a disagreement: a person decides
            hold(sid, held)
            notes.append(f"**Held for you to check:** {row['title']}. " + (f"Report: \"{x['news']['quote']}\" Official: \"{x['official']['quote']}\"" if x else
                         "No official page yet. Every line is backed by two channels: " + ", ".join(s["publisher"] for s in st["sources"])))
            log(notes[-1]); continue
        add(site, st, d / "video.mp4", d / "video.jpg", feed)
        save(site, feed)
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

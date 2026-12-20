"""The automatic edition: find new stories, make shorts, add them to the public site.

Only shorts that pass every fact check are added. `feed.json` in the site folder is the only state,
so this runs the same on a laptop or on a fresh GitHub Actions machine."""
import json, os, shutil, subprocess, time
from pathlib import Path
from . import ROOT, db, pipeline, script, sources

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
    feed["shorts"].insert(0, dict(id=sid, domain=story["domain"], hook=story["hook"], text=" ".join(b["text"] for b in story["beats"][1:]), lang=story["lang"],
                                  added=int(when or time.time()), sources=[{k: s[k] for k in ("publisher", "title", "url", "date")} for s in story["sources"]],
                                  proof=[dict(source=b["evidence"]["source"], quote=b["evidence"]["quote"]) for b in story["beats"][1:]]))


def load(site):
    f = site / "feed.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else dict(shorts=[], seen=[])


def save(site, feed):
    removed = set()
    f = ROOT / "config" / "removed.txt"
    if f.exists():
        removed = {l.split("#")[0].strip() for l in f.read_text().splitlines()} - {""}
    feed["shorts"] = [s for s in sorted(feed["shorts"], key=lambda s: -s["added"]) if s["id"] not in removed][:KEEP]
    feed["seen"], feed["updated"] = feed["seen"][-800:], int(time.time())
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


def pick(skip):
    """Best story of each domain first, then second best, so one busy agency cannot fill the edition."""
    t = sources.topics(4, skip)
    return [c for r in range(4) for c in sorted((v[r] for v in t.values() if len(v) > r), key=lambda c: -c["score"]) if c["score"] >= 15]


def run(site, limit=3, log=print):
    site = Path(site)
    feed, notes, made, stop = load(site), [], 0, time.time() + 60 * float(os.environ.get("NIS_MINUTES", 60))
    n, report = sources.discover(log)
    notes += [f"Source not readable: {r['source']} ({r['error']})" for r in report if not r["ok"]] + [f"No stories found on: {r['source']}" for r in report if r["ok"] and not r["items"]]
    for tries, c in enumerate(script.choose(pick(feed["seen"])[:24], limit * 3, script.llm)):
        if made >= limit or tries >= limit * 4 or time.time() > stop:
            break
        pubs, urls = set(), []
        for i in c["items"]:
            if i["publisher"] not in pubs:
                pubs.add(i["publisher"]); urls.append(i["url"])
        voices = ["af_heart", "bm_george", "am_michael"]
        sid = pipeline.create(urls, c["title"], c["domain"], voice_id=os.environ.get("NIS_VOICE") or voices[len(feed["shorts"]) % 3])
        pipeline.run(sid)
        row = db.shorts(sid)[0]
        feed["seen"] += [i["url"] for i in c["items"]]
        bad = pipeline.problems(sid) if row["status"] == "review" else None
        if row["status"] != "review" or bad:
            notes.append(f"Skipped: {c['title']} ({row['error'] or '; '.join(p['message'] for p in bad)})")
            log(notes[-1]); continue
        d = pipeline.folder(sid)
        add(site, pipeline.load(sid), d / "video.mp4", d / "video.jpg", feed)
        save(site, feed)
        made += 1
        notes.append(f"Added: {row['title']}")
        log(notes[-1])
    save(site, feed)
    out = f"## {made} new shorts\n\n" + "\n".join("- " + x.replace("\n", " ") for x in notes) + "\n"
    log(out)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(out)
    return made

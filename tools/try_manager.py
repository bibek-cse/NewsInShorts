"""Tries the writer and the channel manager on today's real news, and publishes nothing.
Usage: python tools/try_manager.py gemma4:e4b gemma4:12b   (the managers to compare; the writer is LLM_MODEL)"""
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from urllib.request import urlopen

os.environ.setdefault("NIS_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from newsinshorts import db, manager, performance, pipeline, publish, sources  # noqa: E402
from newsinshorts.discovery import title_of  # noqa: E402

site = Path("trial"); site.mkdir(exist_ok=True)
feed = json.load(urlopen("https://raw.githubusercontent.com/bibek-cse/NewsInShorts/gh-pages/feed.json", timeout=60))
models = sys.argv[1:] or [os.environ.get("LLM_MANAGER", "gemma4:12b")]
say = lambda *a: print("RESULT", *a, flush=True)

sources.discover(print)
os.environ["NIS_MANAGER"] = "0"
queues = {g: publish.ai_queue(feed, g) for g in ("World", "AI", "Trending")}
os.environ["NIS_MANAGER"] = "1"
for m in models:
    os.environ["LLM_MANAGER"] = m
    t = time.time()
    say(f"## Story order, {m}")
    for c in manager.order(queues["World"], feed)[:5]:
        say(f"  heat {c.get('heat', 0):3}  was {queues['World'].index(c) + 1}  {c['title'][:110]}")
    say(f"  {time.time() - t:.0f} s")

made, todo = [], [queues["World"][:4], queues["AI"][:3], queues["Trending"][:2]][: int(os.environ.get("TRY_SECTIONS", 3))]
if os.environ.get("TRY_SPORT"):              # only sport reels: is the background the right sport?
    from newsinshorts import sport
    topics = lambda c: __import__("newsinshorts.ai", fromlist=["topics"]).topics(c["title"], c["items"][0]["summary"], c["items"][0]["url"], "World")
    found = [(sport.setting(dict(title=c["title"], topics=topics(c), domain="World", sources=[dict(url=x["url"], title=x["title"]) for x in c["items"]], beats=[])), c) for c in queues["World"]]
    say("Sport today:", [f"{g}: {c['title'][:50]}" for g, c in found if g])
    again = [(sport.setting(s), dict(title=s["hook"], domain="World", heat=0, urls=[x["url"] for x in s["sources"]])) for s in feed["shorts"] if s["lang"] == "en"]      # published ones, made anew
    first = {g: c for g, c in reversed(found + again) if g}          # the best story of each sport
    todo = [[first[g]] for g in dict.fromkeys(("football pitch", "cricket ground", *first)) if g in first][:2]
for group in todo:
    for c in group:
        try:
            sid = pipeline.create(c.get("urls") or publish.urls_for(c), c["items"][0]["title"] if c.get("items") else c["title"], c["domain"], voice_id=os.getenv("NIS_VOICE"))
            t = time.time()
            pipeline.run(sid)
            row = db.shorts(sid)[0]
            if row["status"] != "review":
                raise ValueError(row["error"])
            st = pipeline.load(sid)
            d = pipeline.folder(sid)
            tmp = dict(shorts=[], seen=[])
            publish.add(site, st, d / "video.mp4", d / "video.jpg", tmp)
            made.append(dict(tmp["shorts"][0], heat=c.get("heat", 0)))
            say(f"## Script, {c['domain']}, {time.time() - t:.0f} s, video {made[-1]['duration']} s")
            say("  HOOK:", st["hook"])
            say("  VOICE:", st["voice"], "  BACKGROUND:", [x["term"] for x in st.get("broll") or []])
            for b in st["beats"][1:]:
                say(f"  [{b.get('part', '-')}] {b['text']}   <<{b['evidence']['quote'][:140]}>>")
            import base64, cv2, numpy as np
            clip, cells = cv2.VideoCapture(str(site / "media" / f"{sid}.mp4")), []
            for at in np.linspace(1.6, made[-1]["duration"] - 2, 8):
                clip.set(cv2.CAP_PROP_POS_MSEC, at * 1000)
                ok, img = clip.read()
                cells.append(cv2.resize(img, (300, 533)) if ok else np.zeros((533, 300, 3), np.uint8))
            code = base64.b64encode(cv2.imencode(".jpg", np.vstack([np.hstack(cells[:4]), np.hstack(cells[4:])]), [1, 62])[1]).decode()
            for k in range(0, len(code), 4000):
                print("SHEET", c["domain"], code[k:k + 4000])
            break
        except Exception as exc:
            traceback.print_exc()
            say("Skipped", c["title"][:80], str(exc)[:300])

old = [] if os.environ.get("TRY_SPORT") else [s for s in feed["shorts"] if s["lang"] == "en" and not s.get("yt")][:4]
for s in made + old:
    say(f"## Title for: {s['hook']}  ({'new' if s in made else 'already on the site'})")
    say("  rules:", title_of(s))
    for m in models:
        os.environ["LLM_MANAGER"] = m
        t, p = time.time(), manager.plan(s, feed)
        say(f"  {m}: {json.dumps(p, ensure_ascii=False)}  {time.time() - t:.0f} s")
        if p and m == models[-1]:
            at = performance.when(dict(s, yt=p), performance.datetime.now(performance.IST), [])
            say("  time:", at and at.strftime("%a %H:%M India"))

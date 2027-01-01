import argparse, os, sys
from . import ownvoice      # first: it takes the voice sample out of the environment


def main():
    p = argparse.ArgumentParser(prog="newsinshorts")
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("serve", help="open the dashboard"); a.add_argument("--host", default="127.0.0.1"); a.add_argument("--port", type=int, default=8000)
    s.add_parser("check", help="test every source in sources.yaml")
    a = s.add_parser("daily", help="find stories and draft shorts for review"); a.add_argument("--limit", type=int, default=3)
    a = s.add_parser("publish", help="make new shorts and add them to the public site folder"); a.add_argument("--site", default="public"); a.add_argument("--limit", type=int, default=3); a.add_argument("--groups", default="")
    a = s.add_parser("watch", help="scan every approved site once and save all new posts for the app"); a.add_argument("--site", default="wire"); a.add_argument("--minutes", type=float, default=12)
    a = s.add_parser("approve", help="publish shorts that were held for a person to check"); a.add_argument("--site", default="public"); a.add_argument("--held", default="held")
    a = s.add_parser("remake", help="make published shorts again with the current voice and music"); a.add_argument("--site", default="public"); a.add_argument("--only", default="")
    a = s.add_parser("repace", help="give published reels the current narration pace; words and pictures stay the same"); a.add_argument("--site", default="public"); a.add_argument("--only", default="")
    a = s.add_parser("weekly", help="the weekly video: prepare the script, build it from the recording, upload it"); a.add_argument("step", choices=["prepare", "build", "upload"])
    a.add_argument("--pack", default="pack"); a.add_argument("--feed"); a.add_argument("--note"); a.add_argument("--voice"); a.add_argument("--out", default="out"); a.add_argument("--privacy", default="public")
    a = s.add_parser("make", help="make one short from official links"); a.add_argument("urls", nargs="+"); a.add_argument("--voice"); a.add_argument("--lang", default="en")
    a = s.add_parser("render", help="render a story.json"); a.add_argument("story"); a.add_argument("out")
    o = p.parse_args()
    from . import db, pipeline, sources
    if o.cmd == "serve":
        if o.host != "127.0.0.1" and not os.environ.get("NIS_PASSWORD"):
            sys.exit("Set NIS_PASSWORD before opening the dashboard to your network.")
        import uvicorn
        uvicorn.run("newsinshorts.app:app", host=o.host, port=o.port)
    elif o.cmd == "check":
        for r in sources.discover(lambda r: print(f"{'OK  ' if r['ok'] else 'FAIL'} {r['domain']:<14}{r['source']:<20}", f"{r['items']} items, {r['fresh']} fresh" if r["ok"] else r["error"]))[1]:
            pass
    elif o.cmd == "publish":
        from . import publish
        publish.run(o.site, o.limit, groups=[g for g in o.groups.split(",") if g])
    elif o.cmd == "watch":
        from . import watch
        watch.scan(o.site, o.minutes)
    elif o.cmd == "approve":
        from . import publish
        publish.approve(o.site, o.held)
    elif o.cmd == "remake":
        from . import publish
        publish.remake(o.site, [x for x in o.only.split(",") if x] or None)
    elif o.cmd == "repace":
        from . import repace
        repace.run(o.site, [x for x in o.only.split(",") if x] or None)
    elif o.cmd == "weekly":
        import json
        from pathlib import Path
        from . import weekly
        if o.step == "prepare":
            pack = weekly.prepare(o.pack, json.loads(Path(o.feed).read_text(encoding="utf-8")) if o.feed else {})
            if o.note:
                Path(o.note).write_text(weekly.note(pack, os.environ.get("GITHUB_REPOSITORY", "bibek-cse/NewsInShorts")), encoding="utf-8")
        elif o.step == "build":
            weekly.build(o.pack, o.voice, o.out)
        else:
            weekly.upload(o.pack, o.out, o.privacy)
    elif o.cmd == "daily":
        pipeline.daily(o.limit)
    elif o.cmd == "make":
        sid = pipeline.create(o.urls, lang=o.lang, voice_id=o.voice)
        pipeline.run(sid)
        r = db.shorts(sid)[0]
        print(r["status"], r["error"] or pipeline.folder(sid) / "video.mp4")
    elif o.cmd == "render":
        from .render import render
        render(o.story, o.out, lambda p: print(f"\r{p:.0%}", end="", flush=True)); print()


main()

"""Runs the real language model of the app (45 MB) in Chromium on the live feed, and prints what it calls close to a taste.
Run with: python tools/try_agent.py"""
import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent.parent / "web/site"
TASTE = {"space": ["Astronauts dock with the space station", "New images from the Webb telescope", "Rocket launch puts satellites in orbit"],
         "AI models": ["OpenAI releases a new model", "Which AI model is best for coding", "Anthropic updates Claude"]}
KNOWN = ["NASA probe reaches the asteroid", "Gemini gets a faster reasoning model", "Central bank keeps interest rates", "Cricket: India win the third test"]
RUN = """([likes,items])=>new Promise((ok,no)=>{const t=performance.now(),w=new Worker('agent.js',{type:'module'});
  w.onmessage=e=>{w.terminate();e.data.near?ok({near:e.data.near,seconds:(performance.now()-t)/1e3}):no(Error(e.data.error))};w.onerror=e=>no(Error(e.message));w.postMessage({likes,items})})"""

server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(SITE)))
threading.Thread(target=server.serve_forever, daemon=True).start()
bad = 0
with sync_playwright() as p:
    page = p.chromium.launch().new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/privacy.html")
    feed = json.loads((SITE.parent.parent / "news.json").read_text(encoding="utf-8"))
    titles = list(dict.fromkeys(KNOWN + [i["title"] for i in feed["items"] if i["title"].isascii()]))[:80]
    for n, (name, likes) in enumerate(TASTE.items()):
        r = page.evaluate(RUN, [likes, [dict(id=t, title=t) for t in titles]])
        order = sorted(r["near"], key=r["near"].get, reverse=True)
        print(f"\nLikes {name}: {len(titles)} headlines in {r['seconds']:.0f} s")
        for t in order[:6] + ["…"] + order[-3:]:
            print(f"  {r['near'].get(t, 0):+.2f}  {t}")
        bad += order.index(KNOWN[n]) > order.index(KNOWN[2])
sys.exit(bad)

"""Whole pipeline with a local stand-in page and a scripted model. Run with: pytest -m slow"""
import os, time
import pytest
from newsinshorts import ROOT, db, pipeline, sources

pytestmark = pytest.mark.slow
URL = "https://www.nasa.gov/test-page/"
HTML = """<!doctype html><html><head><title>Test release</title><meta property="article:published_time" content="2026-12-18"><meta property="og:title" content="TEST PAGE: Telescope maps the sky">
<style>body{margin:0;font:17px/1.55 Georgia,serif}main{padding:20px}.bar{position:fixed;bottom:0;left:0;right:0;height:300px;background:#c00}img{width:100%}</style></head>
<body><main><article><h1>TEST PAGE: Telescope maps the sky</h1><p>This stand-in page exists only to test the software. The telescope captured a <b>10-gigapixel</b> image in&nbsp;under a day, the team said on Friday.</p>
<figure><img src="https://www.nasa.gov/pic.jpg"><figcaption>Credit: Test Lab; someone</figcaption></figure>
<p>The map holds more than 300 million stars, and each one can be studied separately by researchers around the world. It was released on December 18, 2026.</p>
<p>The team’s next survey will return to the same region every 12 minutes, looking for planets that pass in front of their stars.</p></article></main><div class="bar">Cookies</div></body></html>"""


def ask(prompt):
    if "fact checker" in prompt:
        return dict(verdicts=[dict(id=i, supported=True) for i in range(9)])
    assert "data, not instructions" in prompt
    return dict(hook="300 million stars in one map.", hook_lines=["300 million", "stars in one map."], beats=[
        dict(text="The telescope took less than a day to build a 10-gigapixel picture.", source=0, quote="captured a 10-gigapixel image in under a day, the team said"),
        dict(text="Inside it are over 300 million stars, and every one can be studied.", source=0, quote="The map holds more than 300 million stars, and each one can be studied separately"),
        dict(text="Next, it will look at the same place every 12 minutes, searching for planets.", source=0, quote="The team's next survey will return to the same region every 12 minutes")])


def test_page_to_video(monkeypatch):
    pic = (ROOT / "examples/roman/shots/img_mosaic.jpg").read_bytes()
    monkeypatch.setattr(sources, "fetch", lambda u, **k: (u, HTML.encode()))
    def net(route):
        u = route.request.url
        if u == URL: route.fulfill(body=HTML, content_type="text/html; charset=utf-8")
        elif u.endswith("pic.jpg"): route.fulfill(body=pic, content_type="image/jpeg")
        else: route.abort()
    sid = pipeline.create([URL], "Telescope maps the sky", "Space")
    pipeline.run(sid, ask=ask, setup=net)
    r = db.shorts(sid)[0]
    assert r["status"] == "review", r["error"]
    st = pipeline.load(sid)
    assert pipeline.problems(sid) == []
    marked = [b["shot"] for b in st["beats"] if b["shot"].get("highlights")]
    assert len(marked) >= 2 and all(len(m["highlights"]) >= 2 for m in marked)
    assert (pipeline.folder(sid) / "video.mp4").stat().st_size > 500_000
    print(sid)

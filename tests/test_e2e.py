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


def _net(pages):
    def net(route):
        u = route.request.url
        route.fulfill(body=pages[u], content_type="text/html; charset=utf-8") if u in pages else route.abort()
    return net


def test_explore_template(monkeypatch):
    import shutil
    u = "https://en.wikipedia.org/wiki/Hampi"
    page = HTML.replace("TEST PAGE: Telescope maps the sky", "Hampi").replace('<meta property="article:published_time" content="2026-12-18">', "")
    monkeypatch.setattr(sources, "fetch", lambda x, **k: (x, page.encode()))
    def finder(q, folder):
        folder.mkdir(parents=True, exist_ok=True)
        out = []
        for i, f in enumerate(["roman/shots/img_mosaic.jpg", "roman/shots/img_core.jpg", "navic/shots/img_liftoff.jpg", "navic/shots/img_wide.jpg", "navic/shots/img_sat.jpg", "roman/shots/hero_page.jpg"]):
            shutil.copy(ROOT / "examples" / f, folder / f"photo_{i}.jpg")
            out.append(dict(file=f"photo_{i}.jpg", w=900, h=900 if i % 2 else 1400, credit=f"Photo: Test {i}, CC0", page="https://commons.wikimedia.org/x", title="t"))
        return out
    sid = pipeline.create([u], "Hampi", "Places", voice_id="bm_george", kind="explore", place="Hampi", photos="x")
    def guide(p):
        r = ask(p)
        if "beats" in r:
            r["beats"].insert(0, dict(text="Hampi has a 10-gigapixel picture of its own.", source=0, quote="captured a 10-gigapixel image in under a day"))
        return r
    pipeline.run(sid, ask=guide, setup=_net({u: page}), finder=finder)
    r = db.shorts(sid)[0]
    assert r["status"] == "review", r["error"]
    assert {b["shot"]["type"] for b in pipeline.load(sid)["beats"]} == {"montage", "page"}


def test_news_template():
    pages = {"https://www.nasa.gov/test-page/": HTML, "https://www.bbc.com/news/test-one-story": HTML.replace("TEST PAGE: Telescope maps the sky", "TEST: Giant sky map revealed by telescope team"),
             "https://www.dw.com/en/test-two-story": HTML.replace("TEST PAGE: Telescope maps the sky", "TEST: New map shows hundreds of millions of stars")}
    import re
    body = re.sub(r"<[^>]+>", "", HTML[HTML.index("<p>"):HTML.index("</article>")]).replace("&nbsp;", " ")
    arts = [dict(publisher=p, title="TEST", url=u, date="18 Dec 2026", outlet=o, text=t) for (u, p, o, t) in zip(pages, ("NASA", "BBC News", "DW"), (False, True, True), (body, body + " It holds 350 million stars, the team said.", body))]
    def say(prompt):
        if "fact checker" in prompt:
            return ask(prompt)
        r = ask(prompt)
        r["beats"].insert(0, dict(text="BBC News reports a 10-gigapixel map of the sky.", source=1, quote="captured a 10-gigapixel image in under a day, the team said"))
        r["differences"] = [dict(about="stars", news=dict(source=1, quote="It holds 350 million stars, the team said"), official=dict(source=0, quote="The map holds more than 300 million stars"))]
        return r
    sid = pipeline.create(list(pages), "Sky map", "World", voice_id="am_michael", kind="news")
    pipeline.run(sid, ask=say, setup=_net(pages), arts=arts)
    r = db.shorts(sid)[0]
    assert r["status"] == "review", r["error"]
    b = pipeline.load(sid)["beats"]
    assert b[0]["shot"]["type"] == "wall" and any("350" in x["text"] and "300" in x["text"] for x in b if x.get("compare")) and pipeline.problems(sid) == []


def test_shop_template_in_both_languages(monkeypatch):
    import datetime as dt
    from newsinshorts import shop
    p = dict(shop.products()[0], stores=[dict(name="Amazon", url="https://www.amazon.in/", price=12345, checked=dt.date.today().isoformat()), dict(name="Flipkart", url="https://www.flipkart.com/")], photos=None)
    monkeypatch.setattr(shop, "products", lambda: [p])
    page = "<html><head><title>TEST</title></head><body><main><h1>TEST PAGE for a product</h1>" + "".join(f"<p>{x['quote']}, says this stand-in page, which exists only for testing the software and repeats a few words to be long enough.</p>" for x in p["points"]) + "</main></body></html>"
    monkeypatch.setattr(sources, "fetch", lambda u, **k: (u, page.encode()))
    sid = pipeline.create([p["page"]], p["name"], "Shop", kind="shop", place=p["name"])
    pipeline.run(sid, setup=_net({p["page"]: page}))
    r = db.shorts(sid)[0]
    assert r["status"] == "review", r["error"]
    st, why = pipeline.hindi(sid)
    assert st and not why and (pipeline.folder(sid) / "video-hi.mp4").exists()
    assert "₹12,345" in st["beats"][-1]["text"]


def test_scan_makes_a_wire_with_lines_marked_on_the_page(monkeypatch, tmp_path):
    from newsinshorts import capture, watch
    monkeypatch.setattr(sources, "fetch", lambda u, **k: (u, HTML.encode()))
    cam = lambda out: capture.Camera(out, _net({URL: HTML}))
    item = dict(url=URL, title="TEST PAGE: Telescope maps the sky", summary="", published=time.time() - 3600)
    found = [(dict(name="NASA", domain="Space"), [item], None)]
    assert watch.scan(tmp_path, camera=cam, found=found) == 1
    import json
    w = json.loads((tmp_path / "wire.json").read_text())
    x = w["items"][0]
    assert (tmp_path / x["img"]).exists() and len(x["lines"]) >= 3 and all(l["b"] and l["b"][-1][1] < x["h"] for l in x["lines"])
    assert watch.scan(tmp_path, camera=cam, found=found) == 0 and (tmp_path / x["img"]).exists()

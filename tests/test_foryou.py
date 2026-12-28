"""For you: the learner by itself (node), and in the real page (a browser, marked slow)."""
import json
import shutil
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from newsinshorts import ROOT

SITE = ROOT / "web/site"
LEARN = """
import assert from 'node:assert/strict';
import './foryou.js';
import {closeness} from './agent.mjs';
let box = {}; const storage = {getItem: k => box[k] ?? null, setItem: (k, v) => box[k] = v, removeItem: k => delete box[k]};
const s = (id, topic, publisher = 'BBC News') => ({id, pair: id, domain: 'World', topics: ['world', topic], publisher, refs: [{title: 'Title ' + id}]});
const rows = [...Array(12)].map((_, i) => s('n' + i, ['economy', 'climate', 'space'][i % 3])), ids = r => r.map(x => x.id);
let me = createForYou(storage);
assert.deepEqual(ids(me.arrange(rows)).sort(), ids(rows).sort());
assert.equal(me.arrange(rows)[0].id, 'n0');                             // a new reader starts with the editors' first story
me.left(s('fly', 'space'), 0, .3); assert.equal(me.count, 0);           // flew past
for (let i = 0; i < 6; i++) { me.left(s('a' + i, 'space'), 1, 30); me.left(s('b' + i, 'economy'), .05, 2); }
assert(me.score(s('x', 'space')) > me.score(s('x', 'climate')) && me.score(s('x', 'climate')) > me.score(s('x', 'economy')));
const mine = me.arrange(rows);
assert.equal(mine[0].id, 'n0'); assert.equal(mine[1].topics[1], 'space');
assert(mine.slice(0, 6).some(x => x.topics[1] === 'economy'));          // other subjects stay in view
assert.equal(createForYou(storage).score(s('x', 'space')), me.score(s('x', 'space')));       // remembered
me.left(rows[0], 1, 20); assert.equal(me.arrange(rows).at(-1).id, 'n0');                     // watched stories go last
for (let i = 0; i < 40; i++) me.left(s('c' + i, 'economy'), 1, 30);
assert(me.score(s('x', 'economy')) > me.score(s('x', 'space')));        // taste may change
assert.equal(me.likes.length, 12); assert(box['nis.ai.foryou'].length < 20000);
me.near({x: .5}); const with_ai = me.score(s('x', 'space')); me.near({}); assert(with_ai > me.score(s('x', 'space')) + .4);
me.reset(); assert.equal(me.count, 0); box = {'nis.ai.foryou': 'broken'}; assert.equal(createForYou(storage).count, 0);
const n = closeness([[1, 0], [1, 0], [1, 0]], [[1, 0], [.6, .8], [0, 1]]); assert(n[0] > n[1] && n[1] > n[2] && Math.max(...n.map(Math.abs)) <= .6);
"""


def test_learner(tmp_path):
    if not shutil.which("node"):
        pytest.skip("needs node")
    shutil.copy(SITE / "foryou.js", tmp_path / "foryou.js")
    shutil.copy(SITE / "agent.js", tmp_path / "agent.mjs")
    (tmp_path / "t.mjs").write_text(LEARN)
    subprocess.run(["node", str(tmp_path / "t.mjs")], check=True, capture_output=True, text=True)


def test_everything_the_page_needs_works_offline():
    page, worker = (SITE / "index.html").read_text(), (SITE / "sw.js").read_text()
    assert page.index('src="foryou.js"') < page.index('src="app.js"') and "'foryou.js'" in worker


@pytest.mark.slow
def test_in_the_page():
    from playwright.sync_api import expect, sync_playwright
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    now = __import__("time").time()
    topics = ["economy", "climate", "space"]
    feed = dict(shorts=[dict(id=f"s{i}", pair=f"s{i}", lang="en", domain="World", topics=["world", topics[i % 3]], hook=f"{topics[i % 3]} story {i}", text="Text.", added=now - i * 60, duration=30,
                             sources=[dict(publisher="BBC News", title=f"{topics[i % 3]} headline {i}", url=f"https://www.bbc.com/news/{i}")]) for i in range(15)])
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(SITE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    home = f"http://127.0.0.1:{server.server_port}/"
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_context(viewport=dict(width=390, height=844), service_workers="block").new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", lambda r: r.fulfill(json=feed) if r.request.url.endswith("feed.json") else r.continue_() if r.request.url.startswith(home) else r.abort())
        page.goto(home)
        expect(page.locator("#stream article")).to_have_count(15)
        assert page.evaluate("list.map(s=>s.id).join()") == ",".join(f"s{i}" for i in range(15))          # nothing learned yet
        # Finish the space stories, skip the others.
        for n in range(9):
            page.evaluate("()=>{if(current().topics[1]==='space')current().done=true}")
            page.wait_for_timeout(900)
            page.evaluate("n=>{stream.style.scrollBehavior='auto';stream.scrollTop=n*stream.clientHeight}", n + 1)
            page.wait_for_function("n=>active===n", arg=n + 1)
        page.reload()
        expect(page.locator("#stream article")).to_have_count(15)
        order = page.evaluate("list.map(s=>[s.id,s.topics[1]])")
        assert order[0][0] == "s9" and order[1][1] == "space" and {o[0] for o in order[-8:]} <= {f"s{i}" for i in range(9)}
        # The settings: forget, and switch off.
        page.evaluate("actions.browse()")
        expect(page.locator("dialog")).to_contain_text("For you learns here · On")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if __import__("os").environ.get("SHOT"):
            page.locator("dialog [data-action=forget]").scroll_into_view_if_needed(); page.screenshot(path=__import__("os").environ["SHOT"])
        page.locator("dialog [data-action=forget]").click()
        assert page.evaluate("taste.count===0 && localStorage.getItem('nis.ai.foryou')===null")
        expect(page.locator("dialog [data-action=forget]")).to_have_count(0)
        page.locator("dialog [data-action=personal]").click()
        page.reload()
        expect(page.locator("#stream article")).to_have_count(15)
        assert page.evaluate("personal===false && list[0].id==='s0'")
        # A story link still opens that story first.
        page.evaluate("()=>{write('personal',true)}")
        page.goto(home + "?x=1#s7")
        expect(page.locator("#stream article")).to_have_count(15)
        assert page.evaluate("current().id") == "s7"
        assert not errors, errors
        b.close()
    server.shutdown()

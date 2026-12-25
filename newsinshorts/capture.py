"""Photograph the real page at phone width and find the exact on-screen position of each quote."""
import hashlib, ipaddress, json, os, re, socket, time
from functools import lru_cache
from urllib.parse import urlsplit
from .sources import source_for

VW, SCALE = 430, 2.6        # narrow page + dense pixels = readable text in a vertical video

FIND = r"""(quote) => {
  const map = {'\u2019':"'",'\u2018':"'",'\u201c':'"','\u201d':'"','\u2013':'-','\u2014':'-','\u00a0':' ','\u2011':'-'};
  const root = document.querySelector('main, article, [role=main]') || document.body;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), pos = []; let s = '';
  const put = (c, n, i) => { s += c; pos.push([n, i]); };
  let last = null;
  while (w.nextNode()) {
    const n = w.currentNode, p = n.parentElement;
    if (!p || p.closest('sup.reference, .mw-editsection') || /^(SCRIPT|STYLE|NOSCRIPT)$/.test(p.tagName) || !p.getClientRects().length) continue;
    const b = p.closest('p,li,h1,h2,h3,h4,td,div,figcaption,blockquote');
    if (last && b !== last && s && !s.endsWith(' ')) put(' ', n, 0);
    last = b;
    for (let i = 0; i < n.data.length; i++) {
      let c = n.data[i]; if (c === '\u00ad') continue; c = map[c] || c;
      if (/\s/.test(c)) { if (s.endsWith(' ')) continue; c = ' '; }
      for (const d of c.toLowerCase()) put(d, n, i);
    }
  }
  const at = s.indexOf(quote); if (at < 0) return null;
  const r = document.createRange(), a = pos[at], z = pos[at + quote.length - 1];
  r.setStart(a[0], a[1]); r.setEnd(z[0], z[1] + 1);
  const el = a[0].parentElement.closest('p,li,h1,h2,h3,td,figcaption,blockquote') || a[0].parentElement;
  const box = el.getBoundingClientRect(), y = scrollY, lines = [];
  for (const q of r.getClientRects()) {
    if (q.width < 3 || q.height < 6) continue;
    const l = lines.find(l => Math.abs(l[1] + l[3] / 2 - (q.top + y + q.height / 2)) < q.height * .5);
    if (l) { const x1 = Math.max(l[0] + l[2], q.right); l[0] = Math.min(l[0], q.left); l[2] = x1 - l[0]; }
    else lines.push([q.left, q.top + y, q.width, q.height]);
  }
  return {lines, top: box.top + y, bottom: box.bottom + y};
}"""

TIDY = """() => { for (const e of document.querySelectorAll('body *')) {
  const p = getComputedStyle(e).position; if (p === 'fixed' || p === 'sticky') e.style.setProperty(p === 'fixed' ? 'display' : 'position', p === 'fixed' ? 'none' : 'static', 'important'); } }"""

IMAGES = """() => [...(document.querySelector('main, article, [role=main]') || document.body).querySelectorAll('img')]
  .filter(i => i.naturalWidth >= 800 && i.naturalHeight >= 450 && i.getClientRects().length)
  .map(i => ({src: i.currentSrc || i.src, w: i.naturalWidth, h: i.naturalHeight, cap: (i.closest('figure')?.innerText || i.alt || '').slice(0, 400)}))"""


@lru_cache(512)
def public_host(host):
    try:
        return all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(host, 443))
    except OSError:
        return False


def guard(route):
    """Main navigation stays on official hosts; nothing on the page may reach a private address."""
    rq = route.request
    u = urlsplit(rq.url)
    if u.scheme in ("data", "blob"):
        return route.continue_()
    ok = u.scheme == "https" and (source_for(rq.url) if rq.is_navigation_request() and rq.frame.parent_frame is None else True)
    return route.continue_() if ok and public_host(u.hostname) else route.abort()


def same_heading(headings, title):
    """[top, bottom] of the heading that says what the source title says, or None."""
    words = lambda x: {w.removesuffix("s") for w in re.findall(r"\w{3,}", x.lower())}
    want, best = words(title or ""), (.5, None)
    for text, top, bottom, _ in headings:
        have = words(text)
        score = 2 * len(want & have) / max(1, len(want) + len(have))
        if score >= best[0] and (best[1] is None or score > best[0]):
            best = (score, [top, bottom])
    return best[1]


def credit_of(cap, publisher):
    m = re.search(r"credits?:\s*([^;\n]{3,60})", cap, re.I)
    return f"Image: {m.group(1).strip() if m else publisher}"


class Camera:
    def __init__(s, out, setup=None):
        from playwright.sync_api import sync_playwright
        s.out, s.log = out, []
        out.mkdir(parents=True, exist_ok=True)
        s.pw = sync_playwright().start()
        s.browser = s.pw.chromium.launch(executable_path=os.environ.get("NIS_CHROMIUM"))
        s.ctx = s.browser.new_context(viewport={"width": VW, "height": 900}, device_scale_factor=SCALE, service_workers="block",
                                      user_agent="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/140 Mobile Safari/537.36")
        s.ctx.route("**/*", setup or guard)

    def __enter__(s):
        return s

    def __exit__(s, *a):
        s.browser.close(); s.pw.stop()

    def open(s, url):
        if getattr(s, "page", None):
            s.page.close()
        s.page, s.url = s.ctx.new_page(), url
        s.page.goto(url, wait_until="domcontentloaded", timeout=45000)
        try:
            s.page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        for name in ("Reject all", "Reject optional", "Reject", "Decline", "Only necessary", "Necessary only"):
            b = s.page.get_by_role("button", name=name)
            if b.count():
                try:
                    b.first.click(timeout=1500); break
                except Exception:
                    pass
        h = s.page.evaluate("document.documentElement.scrollHeight")      # let lazy parts load
        for y in range(0, min(h, 12000), 800):
            s.page.evaluate(f"scrollTo(0,{y})"); s.page.wait_for_timeout(90)
        s.page.evaluate("scrollTo(0,0)")
        s.page.evaluate(TIDY)
        s.page.wait_for_timeout(500)

    def _shoot(s, name, top, bottom, kind, quote=None):
        f = s.out / f"{name}.png"
        h = s.page.evaluate("document.documentElement.scrollHeight")
        top, bottom = max(0, top), min(h, bottom)
        if bottom - top < 40:
            raise ValueError("nothing to photograph there")
        s.page.screenshot(path=str(f), full_page=True, animations="disabled",
                          clip=dict(x=0, y=top, width=VW, height=bottom - top))
        s._record(f, kind, quote)
        return f.name, top

    def _record(s, f, kind, quote=None, src=None):
        s.log.append(dict(file=f.name, kind=kind, page=s.url, image_url=src, quote=quote,
                          captured=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), sha256=hashlib.sha256(f.read_bytes()).hexdigest()))

    def full(s, name, longest=4500):
        """The whole page, top to bottom, for the background when the story has no photo or footage of its own."""
        import cv2
        f = s.out / f"{name}.png"
        h = min(s.page.evaluate("document.documentElement.scrollHeight"), longest)
        s.page.evaluate("scrollTo(0,0)")
        s.page.screenshot(path=str(f), full_page=True, animations="disabled", clip=dict(x=0, y=0, width=VW, height=h))
        a = cv2.imread(str(f)); f.unlink()
        if a is None:
            return None
        k = min(1, 1000 / a.shape[1])
        j = f.with_suffix(".jpg")
        cv2.imwrite(str(j), cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), [1, 88])
        s._record(j, "page")
        return j.name

    def headline(s, name, title="", strict=False):
        """The headline as the page shows it. News pages load other articles below their own, so the heading must match
        the title of the source. With strict, no match means no card: a wrong headline is worse than none."""
        b = same_heading(s.page.evaluate("""() => [...document.querySelectorAll('h1,h2,h3')].filter(h => h.getClientRects().length && h.innerText.trim().length > 8).slice(0, 200)
            .map(h => { const r = h.getBoundingClientRect(); return [h.innerText, r.top + scrollY, r.bottom + scrollY, h.tagName]; })"""), title)
        if not b and not strict:
            b = s.page.evaluate("() => { const h = document.querySelector('h1.title') || [...document.querySelectorAll('h1')].filter(h => h.getClientRects().length && h.innerText.trim().length > 8).sort((a, b) => b.innerText.length - a.innerText.length)[0]; if (!h) return null; const r = h.getBoundingClientRect(); return [r.top + scrollY, r.bottom + scrollY]; }")
        s.found = bool(b)                        # without a headline the picture is only the top of the page
        top, bottom = b or [0, 220]
        return s._shoot(name, top - 46, max(bottom + 40, top + 170), "headline")[0]

    def post(s, name, url):
        """The original post for the source card. GitHub draws a picture for every repository; other pages give their headline."""
        m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)", url)
        if not m:
            return None
        src = f"https://opengraph.githubassets.com/newsinshorts/{m[1]}/{m[2]}"
        try:
            r = s.ctx.request.get(src, timeout=30000)
            if not r.ok or not public_host(urlsplit(src).hostname):
                return None
            f = s.out / f"{name}.png"
            f.write_bytes(r.body())
            s._record(f, "post", src=src)
            return f.name
        except Exception as exc:
            print("No repository card:", type(exc).__name__)
            return None

    def quote(s, name, q):
        """Capture the paragraph holding the quote. Returns (file, highlight boxes in image pixels) or None."""
        from .script import norm
        r = s.page.evaluate(FIND, norm(q).strip('"'))
        if not r or not r["lines"]:
            return None
        # Lazy images higher up can shift a quote after the initial measurement.
        # Bring the quote into view, then locate it again before clipping.
        s.page.evaluate("y=>scrollTo({top: Math.max(0,y-180), behavior:'instant'})", r["lines"][0][1])
        s.page.wait_for_timeout(180)
        r = s.page.evaluate(FIND, norm(q).strip('"'))
        if not r or not r["lines"]:
            return None
        l0, l1 = r["lines"][0][1], r["lines"][-1][1] + r["lines"][-1][3]
        # Preserve the surrounding page for the backdrop. The foreground uses only
        # the matched lines, with coordinates relative to this original capture.
        height = max(round(VW * 16 / 9), l1 - l0 + 32)
        limit = s.page.evaluate("document.documentElement.scrollHeight")
        top = max(0, min((l0 + l1 - height) / 2, limit - height))
        bottom = top + height
        f, top = s._shoot(name, top, bottom, "quote", q)
        final = s.page.evaluate(FIND, norm(q).strip('"'))
        if not final or final["lines"] != r["lines"]:
            return None  # The layout moved. Avoid highlighting unrelated text.
        return f, [[round(x * SCALE), round((y - top) * SCALE), round(w * SCALE), round(h * SCALE)] for x, y, w, h in r["lines"]]

    def images(s, prefix, publisher, limit=3):
        out = []
        for im in sorted(s.page.evaluate(IMAGES), key=lambda i: -min(i["w"] * i["h"], 4e6)):
            u = urlsplit(im["src"])
            if len(out) == limit or any(o["src"] == im["src"] for o in out):
                continue
            if not source_for(im["src"]) or not public_host(u.hostname):     # pictures only from the publisher's own hosts
                continue
            r = s.ctx.request.get(im["src"], timeout=60000)
            if not r.ok:
                continue
            f = s.out / f"{prefix}_{len(out)}.jpg"
            import cv2, numpy as np
            a = cv2.imdecode(np.frombuffer(r.body(), np.uint8), cv2.IMREAD_COLOR)
            if a is None:
                continue
            k = min(1, 3200 / max(a.shape[:2]))
            cv2.imwrite(str(f), cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else a, [1, 94])
            s._record(f, "image", src=im["src"])
            out.append(dict(file=f.name, credit=credit_of(im["cap"], publisher), src=im["src"], w=im["w"], h=im["h"]))
        return out

    def save_log(s):
        (s.out / "evidence.json").write_text(json.dumps(s.log, indent=1, ensure_ascii=False), encoding="utf-8")

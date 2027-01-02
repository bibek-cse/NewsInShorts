"""Pages for people who search and feeds for AI agents, written from the live feed.

news/<id>.html   one fast page per story: video, picture, text, sources, structured data
news/index.html  every story by section
sitemap.xml, news-sitemap.xml, rss.xml   for search engines and readers
news.json (JSON Feed 1.1), headlines.json, latest.md, llms.txt   for agents such as ChatGPT, Claude and Gemini
Nothing is written here that is not in the feed: no new claims, no extra keywords."""
import argparse
import html
import json
import re
import time
from pathlib import Path
from . import reader

BASE = "https://bibek-cse.github.io/NewsInShorts/"
MEDIA = "https://raw.githubusercontent.com/bibek-cse/NewsInShorts/gh-pages/media/"
CHANNEL = "https://www.youtube.com/@ainewsinshorts"
KEY = "5b0f6d0c9f4e4d7f9a3c1e8b72d6a4f1"          # IndexNow: a public ownership check, not a secret
NAMES = {"World": "Global News", "AI": "AI News", "Trending": "Trending on GitHub"}
LANGS = {"en": "English", "hi": "हिन्दी", "bn": "বাংলা"}
OG = {"en": "en_US", "hi": "hi_IN", "bn": "bn_IN"}
esc = lambda x: html.escape(str(x or ""), quote=True)
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
rfc = lambda t: time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(t))
link = lambda s: f"{BASE}news/{s['id']}.html"
image = lambda s: MEDIA + s["id"] + ("-post.jpg" if s.get("post") else ".jpg")


def youtube(s, now=None):
    """The public YouTube address, once its release time has passed."""
    v = s.get("youtube") or ""
    return f"https://www.youtube.com/shorts/{v}" if re.fullmatch(r"[\w-]{11}", v) and s.get("ytAt", 0) <= (now or time.time()) else None


def summary(s, most=155):
    out = s["text"] if len(s["text"]) <= most else s["text"][:most].rsplit(" ", 1)[0] + "…"
    return out


def data(s):
    """schema.org description of the story and its video."""
    org = {"@type": "Organization", "name": "NewsInShorts", "url": BASE, "logo": {"@type": "ImageObject", "url": BASE + "logo-512.png"}, "sameAs": [CHANNEL]}
    video = {"@type": "VideoObject", "name": s["hook"], "description": s["text"], "thumbnailUrl": [MEDIA + s["id"] + ".jpg"], "uploadDate": iso(s["added"]),
             "duration": f"PT{int(s.get('duration') or 40)}S", "contentUrl": MEDIA + s["id"] + ".mp4", "inLanguage": s["lang"], "publisher": org}
    if y := youtube(s):
        video["embedUrl"] = y.replace("/shorts/", "/embed/")
    art = {"@context": "https://schema.org", "@type": "Article" if s["domain"] == "Trending" or s.get("topics", [""])[:1] == ["learn"] else "NewsArticle", "headline": s["hook"][:110], "description": summary(s),
           "articleBody": s["text"], "image": [image(s)], "datePublished": iso(s["added"]), "dateModified": iso(s["added"]), "inLanguage": s["lang"],
           "articleSection": NAMES[s["domain"]], "mainEntityOfPage": link(s), "author": org, "publisher": org, "isAccessibleForFree": True,
           "citation": [{"@type": "CreativeWork", "name": r["title"], "url": r["url"], "publisher": {"@type": "Organization", "name": r["publisher"]}} for r in s["sources"]],
           "video": video}
    return json.dumps(art, ensure_ascii=False).replace("</", "<\\/")


STYLE = """*{box-sizing:border-box}body{margin:0;background:#0b0c0e;color:#f4f4f7;font:17px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif}
a{color:#ff8b89}header,main,footer{max-width:1120px;margin:auto;padding:16px clamp(16px,4vw,32px)}header{display:flex;align-items:center;gap:18px;flex-wrap:wrap}
header a{color:#fff;text-decoration:none}.brand{display:flex;gap:10px;align-items:center;font-weight:800;font-size:20px;margin-right:auto}.brand img{border-radius:8px}
.story{display:grid;grid-template-columns:minmax(0,360px) minmax(0,1fr);gap:clamp(20px,4vw,48px);align-items:start}
video,.pic{width:100%;height:auto;border-radius:20px;border:1px solid #ffffff2e;display:block;background:#111}video{aspect-ratio:9/16;max-height:86vh}
h1{font-size:clamp(27px,4.4vw,46px);line-height:1.14;margin:8px 0 14px;letter-spacing:-.5px}h2{font-size:21px;margin:30px 0 8px}
.tag{display:inline-block;background:var(--c);color:#0c0d12;font-weight:800;font-size:13px;padding:4px 11px;border-radius:7px;text-decoration:none}
.dim{color:#a9abb6;font-size:15px}blockquote{margin:10px 0;padding:2px 16px;border-left:3px solid var(--c);color:#d6d8e0}
.row{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0}.btn{background:#d32f38;color:#fff;padding:11px 18px;border-radius:11px;text-decoration:none;font-weight:700}.btn.alt{background:#24262d}
.list{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,210px),1fr));gap:20px;padding:0;list-style:none}.list img{width:100%;aspect-ratio:4/5;object-fit:cover;object-position:top;border-radius:14px;border:1px solid #ffffff24}
.list a{color:#fff;text-decoration:none;font-weight:700;line-height:1.35;display:block}.list a span{display:block;margin-top:8px}
@media(max-width:760px){.story{grid-template-columns:1fr}video{max-height:78vh;width:auto;max-width:100%;margin:auto}}
@media(max-width:480px){header{gap:14px;font-size:15px}.brand{font-size:17px}}"""
COLOR = {"World": "#ffb020", "AI": "#a78bfa", "Trending": "#22c55e"}


def shell(lang, title, desc, url, body, head="", color="#ff514f", made="Scripts and narration"):
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}"><link rel="canonical" href="{esc(url)}">
<meta name="robots" content="index,follow,max-image-preview:large,max-video-preview:-1,max-snippet:-1"><meta name="theme-color" content="#0b0c0e">
<link rel="icon" href="{BASE}logo.svg"><link rel="alternate" type="application/rss+xml" title="NewsInShorts" href="{BASE}rss.xml"><link rel="alternate" type="application/feed+json" title="NewsInShorts" href="{BASE}news.json">
{head}<style>:root{{--c:{color}}}{STYLE}</style></head><body>
<header><a class="brand" href="{BASE}"><img src="{BASE}logo.svg" width="32" height="32" alt="">NewsInShorts</a><a href="{BASE}news/">All stories</a><a href="{CHANNEL}">YouTube</a></header>
<main>{body}</main>
<footer class="dim">NewsInShorts makes short explainers from official sources and news agencies. {made} are made with AI and every line is checked against the quoted source. <a href="{BASE}privacy.html">Privacy</a> · <a href="{BASE}llms.txt">For AI agents</a></footer>
</body></html>
"""


def story_page(s, family, more):
    title, url, y = s["hook"], link(s), youtube(s)
    alt = "".join(f'<link rel="alternate" hreflang="{x["lang"]}" href="{link(x)}">' for x in family) if len(family) > 1 else ""
    head = f"""{alt}<meta property="og:type" content="article"><meta property="og:site_name" content="NewsInShorts"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(summary(s))}">
<meta property="og:url" content="{esc(url)}"><meta property="og:image" content="{esc(image(s))}"><meta property="og:locale" content="{OG[s['lang']]}"><meta property="og:video" content="{esc(MEDIA + s['id'])}.mp4"><meta property="og:video:type" content="video/mp4">
<meta property="article:published_time" content="{iso(s['added'])}"><meta property="article:section" content="{esc(NAMES[s['domain']])}"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{esc(image(s))}">
<script type="application/ld+json">{data(s)}</script>
"""
    refs = ""
    for i, r in enumerate(s["sources"]):
        q = list(dict.fromkeys(p["quote"] for p in s.get("proof", []) if p["source"] == i))[:3]
        refs += f'<p><a href="{esc(r["url"])}" rel="noopener">{esc(r["title"])}</a><br><span class="dim">{esc(r["publisher"])}{" · " + esc(r["date"]) if r.get("date") else ""}</span></p>' + "".join(f"<blockquote>{esc(x)}</blockquote>" for x in q)
    langs = " · ".join(f'<a href="{x["id"]}.html" hreflang="{x["lang"]}" lang="{x["lang"]}">{LANGS[x["lang"]]}</a>' for x in family if x["id"] != s["id"])
    post = f'<h2>Picture post</h2><a href="{esc(image(s))}"><img class="pic" loading="lazy" style="max-width:460px" src="{esc(image(s))}" width="1080" height="1350" alt="{esc(title)}"></a>' if s.get("post") else ""
    body = f"""<article class="story"><div><video controls playsinline preload="metadata" poster="{esc(MEDIA + s['id'])}.jpg" src="{esc(MEDIA + s['id'])}.mp4"></video></div>
<div class="words"><a class="tag" href="./#{s['domain']}">{esc(NAMES[s['domain']])}</a><h1>{esc(title)}</h1>
<p class="dim"><time datetime="{iso(s['added'])}">{time.strftime('%-d %B %Y', time.gmtime(s['added'] + 19800))}</time>{' · Preprint, not peer reviewed' if s.get('preprint') else ''}{' · ' + langs if langs else ''}</p>
{''.join(f'<p>{esc(x)}</p>' for x in re.split(r'(?<=[.!?।])\s+(?=\S)', s['text']) if x.strip())}
<div class="row"><a class="btn" href="{BASE}#{s['id']}">Watch in the app</a>{f'<a class="btn alt" href="{y}">Watch on YouTube</a>' if y else ''}</div>
<h2>Sources</h2>{refs}{post}</div></article>
<h2>More stories</h2>{cards(more)}"""
    return shell(s["lang"], f"{title} | NewsInShorts", summary(s), url, body, head, COLOR[s["domain"]], "Scripts" if reader.owner(s) else "Scripts and narration")


def cards(rows, prefix=""):
    return '<ul class="list">' + "".join(f'<li><a href="{prefix}{s["id"]}.html" lang="{s["lang"]}"><img loading="lazy" alt="" src="{esc(image(s))}"><span>{esc(s["hook"])}</span></a><span class="dim">{esc(s["sources"][0]["publisher"])}</span></li>' for s in rows) + "</ul>"


def build(feed, wire, out, now=None):
    """Write everything; return the addresses that are new or changed."""
    now = now or time.time()
    out = Path(out)
    (out / "news").mkdir(parents=True, exist_ok=True)
    shorts = [s for s in feed["shorts"] if s["added"] <= now and re.fullmatch(r"[\w-]+", s["id"]) and s["domain"] in NAMES and s["lang"] in LANGS]
    changed = []

    def put(name, text, url=None, core=None):
        f = out / name
        old = f.read_text(encoding="utf-8") if f.exists() else None
        if old != text:
            f.write_text(text, encoding="utf-8")
            if url and (old is None or core is None or core not in old):
                changed.append(url)

    families = {}
    for s in shorts:
        families.setdefault(s.get("pair", s["id"]), []).append(s)
    for s in shorts:
        more = [x for x in shorts if x["lang"] == s["lang"] and x["id"] != s["id"]]
        more = sorted(more, key=lambda x: (x["domain"] != s["domain"], -x["added"]))[:6]
        # "More stories" alone must not make an old page look new to search engines.
        put(f"news/{s['id']}.html", story_page(s, families[s.get("pair", s["id"])], more), link(s), data(s))
    live = {s["id"] for s in shorts}
    for f in (out / "news").glob("*.html"):                 # the video is gone, so the page goes too
        if f.stem != "index" and f.stem not in live:
            f.unlink()
    index = "<h1>All stories</h1>" + "".join(
        f'<section id="{d}"><h2>{esc(n)}</h2>' + "".join((f"<p class='dim'>{LANGS[l]}</p>" + cards(rows)) for l in LANGS if (rows := [s for s in shorts if s["domain"] == d and s["lang"] == l])) + "</section>"
        for d, n in NAMES.items())
    put("news/index.html", shell("en", "All stories: Global News and AI News | NewsInShorts", "Every NewsInShorts reel by section, in English, Hindi and Bengali, with its original sources.", BASE + "news/", index), BASE + "news/")

    def entry(s):
        fam = families[s.get("pair", s["id"])]
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{x["lang"]}" href="{link(x)}"/>' for x in fam) if len(fam) > 1 else ""
        return (f"<url><loc>{link(s)}</loc><lastmod>{iso(s['added'])}</lastmod>{alts}<image:image><image:loc>{esc(image(s))}</image:loc></image:image>"
                f"<video:video><video:thumbnail_loc>{esc(MEDIA + s['id'])}.jpg</video:thumbnail_loc><video:title>{esc(s['hook'][:100])}</video:title><video:description>{esc(s['text'][:2000])}</video:description>"
                f"<video:content_loc>{esc(MEDIA + s['id'])}.mp4</video:content_loc><video:duration>{int(s.get('duration') or 40)}</video:duration><video:publication_date>{iso(s['added'])}</video:publication_date></video:video></url>")
    ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    put("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset {ns} xmlns:image="http://www.google.com/schemas/sitemap-image/1.1" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        f"<url><loc>{BASE}</loc></url>\n<url><loc>{BASE}news/</loc></url>\n" + "\n".join(map(entry, shorts)) + "\n</urlset>\n")
    recent = [s for s in shorts if now - s["added"] < 2 * 86400 and s["domain"] != "Trending"]
    put("news-sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset {ns} xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n' + "\n".join(
        f"<url><loc>{link(s)}</loc><news:news><news:publication><news:name>NewsInShorts</news:name><news:language>{s['lang']}</news:language></news:publication><news:publication_date>{iso(s['added'])}</news:publication_date><news:title>{esc(s['hook'])}</news:title></news:news></url>" for s in recent) + "\n</urlset>\n")
    put("rss.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>NewsInShorts</title><link>{BASE}</link><description>Global news and AI news in short videos with their sources.</description><atom:link href="{BASE}rss.xml" rel="self" type="application/rss+xml"/>\n' + "\n".join(
        f"<item><title>{esc(s['hook'])}</title><link>{link(s)}</link><guid>{link(s)}</guid><pubDate>{rfc(s['added'])}</pubDate><category>{esc(NAMES[s['domain']])}</category><description>{esc(s['text'])}</description><media:content url=\"{esc(image(s))}\" medium=\"image\"/></item>" for s in shorts[:50]) + "\n</channel></rss>\n")
    # ---------- for agents ----------
    items = [dict(id=link(s), url=link(s), title=s["hook"], content_text=s["text"], summary=summary(s), image=image(s), date_published=iso(s["added"]), language=s["lang"],
                  tags=[NAMES[s["domain"]], *s.get("topics", [])], attachments=[dict(url=MEDIA + s["id"] + ".mp4", mime_type="video/mp4", duration_in_seconds=int(s.get("duration") or 0))],
                  _newsinshorts=dict(section=s["domain"], preprint=bool(s.get("preprint")), youtube=youtube(s, now), story=s.get("pair", s["id"]),
                                     sources=[{k: r.get(k) for k in ("publisher", "title", "url", "date")} for r in s["sources"]],
                                     evidence=[dict(source=p["source"], quote=p["quote"]) for p in s.get("proof", [])])) for s in shorts]
    put("news.json", json.dumps(dict(version="https://jsonfeed.org/version/1.1", title="NewsInShorts", home_page_url=BASE, feed_url=BASE + "news.json",
        description="Short, sourced news for people and AI agents. content_text is our summary; _newsinshorts.sources links the original reports. Cite the original source for facts.",
        authors=[dict(name="NewsInShorts", url=CHANNEL)], items=items), ensure_ascii=False, indent=1) + "\n")
    heads = [dict(title=x["title"], url=x["url"], publisher=x["publisher"], section=x["domain"], published=iso(x["published"])) for x in sorted((wire or {}).get("items", []), key=lambda x: -x["published"]) if x["domain"] in NAMES]
    for x in (wire or {}).get("world", []):
        first = x["links"][-1]
        heads.append(dict(title=x["title"], url=first["url"], publisher=" + ".join(l["publisher"] for l in x["links"]), section=x.get("domain", "World"), published=iso(x["published"]), reports=x["links"]))
    put("headlines.json", json.dumps(dict(description="Latest headlines seen on the sources we follow, with links to the originals.", items=heads), ensure_ascii=False, indent=1) + "\n")
    md = ["# NewsInShorts: latest", "", "Short, sourced news. Each story links its original reports; cite those for facts.", ""]
    for d, n in NAMES.items():
        md += [f"## {n}", ""]
        for s in [s for s in shorts if s["domain"] == d and s["lang"] == "en"][:12]:
            md += [f"### {s['hook']}", f"{time.strftime('%-d %b %Y', time.gmtime(s['added']))} · [Story and video]({link(s)})", "", s["text"], "", "Sources: " + "; ".join(f"[{r['publisher']}: {r['title']}]({r['url']})" for r in s["sources"]), ""]
        rows = [h for h in heads if h["section"] == d][:12]
        if rows:
            md += ["More headlines:", ""] + [f"- {h['title']} (" + ", ".join(f"[{l['publisher']}]({l['url']})" for l in h.get("reports", [h])) + ")" for h in rows] + [""]
    put("latest.md", "\n".join(md))
    put("llms.txt", f"""# NewsInShorts

> Global news (world affairs, countries, sport) and AI news (labs, press, research, model rankings, how things work), updated through the day in English, Hindi and Bengali. Every line is checked against a quote from the original source, and stories from news outlets need at least two of them.

Use these files instead of scraping the app. They are free, need no key and are refreshed after every edition. Summaries are written with AI. For facts, cite the original source that each item links to.

## Feeds

- [latest.md]({BASE}latest.md): today's stories as plain Markdown, the quickest file to read
- [news.json]({BASE}news.json): every story as JSON Feed 1.1, with sources, quotes, picture, video and YouTube link
- [headlines.json]({BASE}headlines.json): the newest headlines from the outlets we follow, with links
- [rss.xml]({BASE}rss.xml): RSS
- [news-sitemap.xml]({BASE}news-sitemap.xml): stories from the last two days

## Pages

- [App]({BASE}): swipe through the reels
- [All stories]({BASE}news/): one page per story
- [YouTube]({CHANNEL}): the same reels as Shorts
""")
    put(KEY + ".txt", KEY + "\n")
    return changed


def tell(urls):
    """IndexNow: Bing, Yandex and the engines that share it (Copilot and ChatGPT search use Bing) hear about new pages at once."""
    import httpx
    if urls:
        r = httpx.post("https://api.indexnow.org/indexnow", timeout=30, json=dict(host="bibek-cse.github.io", key=KEY, keyLocation=f"{BASE}{KEY}.txt", urlList=urls[:500]))
        print("IndexNow:", r.status_code, len(urls), "pages")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed", default="public/feed.json"); ap.add_argument("--wire", default="wire/wire.json"); ap.add_argument("--out", default=".")
    ap.add_argument("--changed", default=""); ap.add_argument("--tell", default="")
    a = ap.parse_args(argv)
    if a.tell:
        return tell(Path(a.tell).read_text().split())
    wire = json.loads(Path(a.wire).read_text(encoding="utf-8")) if Path(a.wire).is_file() else {}
    urls = build(json.loads(Path(a.feed).read_text(encoding="utf-8")), wire, a.out)
    print(len(urls), "pages new or changed")
    if a.changed:
        Path(a.changed).write_text("\n".join(urls))


if __name__ == "__main__":
    main()

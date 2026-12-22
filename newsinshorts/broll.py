"""Moving stock footage for the top of the reel, the way MoneyPrinterTurbo finds it (Pexels, then Pixabay).

Stock clips only show a general setting, never the event: search terms come from a fixed list
of things anyone could film (servers, a lab, storm clouds, a port), chosen from the story's topics
and words. Nothing is searched from names, places or events. Every clip carries a "Stock footage"
label on screen and a credit in the end card and the YouTube description.

With no key at all it still works: NASA's video library (public domain, no key) for sky,
weather, Earth and science scenes, then Wikimedia Commons videos under CC0, public domain or
CC BY. A free PEXELS_API_KEY, PIXABAY_API_KEY or COVERR_API_KEY secret adds those libraries first."""
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx

# topic or word -> search term. Only general settings, objects and nature.
TERMS = {
    "AI": {
        "models": "data center servers", "papers": "computer code screen", "research": "computer code screen",
        "science": "scientist laboratory", "medicine": "hospital technology", "technology": "circuit board",
        "agents": "robot arm", "robot": "robot arm", "robots": "robot arm", "chip": "circuit board", "gpu": "circuit board",
        "phone": "smartphone screen", "space": "night sky stars", "climate": "storm clouds", "weather": "storm clouds",
        "_": ["data center servers", "typing on laptop", "abstract technology"],
    },
    "World": {
        "diplomacy": "conference hall", "economy": "cargo ship port", "climate": "storm clouds", "health": "hospital corridor",
        "people": "airport terminal", "conflict": "world map globe", "flood": "flood water", "floods": "flood water",
        "drought": "drought cracked earth", "wildfire": "forest fire smoke", "earthquake": "world map globe",
        "vaccine": "medical laboratory", "trade": "cargo ship port", "oil": "oil refinery", "food": "wheat field",
        "election": "city skyline", "_": ["world map globe", "city skyline night", "newspaper printing press"],
    },
    "Trending": {
        "agents": "robot arm", "models": "data center servers", "repos": "programmer typing laptop",
        "music": "music studio", "3d": "3d printer", "game": "video game controller", "security": "computer code screen",
        "_": ["computer code screen", "programmer typing laptop"],
    },
}
HOSTS = {"pexels": ("videos.pexels.com", "player.vimeo.com"), "pixabay": ("cdn.pixabay.com",),
         "nasa": ("images-assets.nasa.gov",), "commons": ("upload.wikimedia.org",), "coverr": ("coverr.co",)}
UA = {"User-Agent": "NewsInShorts/1.0 (+https://github.com/bibek-cse/NewsInShorts)"}
# NASA only for scenes it really films; everything else goes to Commons.
NASA = {"night sky stars": "stars night sky", "storm clouds": "hurricane from space", "world map globe": "earth from space",
        "flood water": "flooding from space", "forest fire smoke": "wildfire smoke from space", "drought cracked earth": "drought",
        "scientist laboratory": "laboratory scientist", "circuit board": "electronics clean room", "robot arm": "robotic arm",
        "data center servers": "supercomputer", "abstract technology": "supercomputer visualization"}
# Titles that suggest a real event, a person speaking or something made up are skipped.
EVENT = re.compile(r"protest|riot|war\b|attack|bomb|military|soldier|army|police|funeral|election|rally|interview|speech|"
                   r"press conference|briefing|news|report|trailer|advert|animation|simulation|render|generated|reconstruction|cartoon|"
                   r"game ?play|music video|lecture", re.I)
FREE = re.compile(r"^(?:cc0|public domain|pd|cc by \d(?:\.\d)?|cc-by-\d(?:\.\d)?)$", re.I)


def terms(story, n=3):
    table = TERMS.get(story.get("domain"), TERMS["AI"])
    words = re.findall(r"[a-z0-9]+", " ".join([story.get("hook", "")] + [b.get("text", "") for b in story.get("beats", [])]).lower())
    out = []
    for key in list(story.get("topics", [])) + words:
        t = table.get(key)
        if t and t not in out:
            out.append(t)
    for t in table["_"]:
        if t not in out:
            out.append(t)
    return out[:n]


def search_pexels(term, key):
    r = httpx.get("https://api.pexels.com/videos/search?" + urlencode(dict(query=term, orientation="portrait", per_page=15, size="medium")),
                  headers={"Authorization": key}, timeout=30)
    r.raise_for_status()
    for v in r.json().get("videos", []):
        files = [f for f in v.get("video_files", []) if (f.get("width") or 0) >= 720 and (f.get("height") or 0) > (f.get("width") or 0)]
        if v.get("duration", 0) >= 5 and files:
            f = min(files, key=lambda f: f["width"] * f["height"])
            who = (v.get("user") or {}).get("name") or "Pexels"
            yield dict(media=f["link"], url=v.get("url", "https://www.pexels.com"), credit=f"Stock footage: {who} / Pexels", provider="pexels")


def search_pixabay(term, key):
    r = httpx.get("https://pixabay.com/api/videos/?" + urlencode(dict(key=key, q=term, per_page=15, safesearch="true")), timeout=30)
    r.raise_for_status()
    for v in r.json().get("hits", []):
        f = (v.get("videos") or {}).get("medium") or {}
        if v.get("duration", 0) >= 5 and f.get("url") and (f.get("width") or 0) >= 640:
            yield dict(media=f["url"], url=v.get("pageURL", "https://pixabay.com"), credit=f"Stock footage: {v.get('user', 'Pixabay')} / Pixabay", provider="pixabay")


def search_coverr(term, key):
    """Coverr, as MoneyPrinterTurbo searches it: vertical clips with a direct mp4_download link."""
    r = httpx.get("https://api.coverr.co/videos?" + urlencode(dict(query=term, page_size=20, urls="true", sort="popular", filter="is_vertical:true")),
                  headers={"Authorization": "Bearer " + key}, timeout=30)
    r.raise_for_status()
    for v in r.json().get("hits", []):
        try:
            duration = float(v.get("duration") or 0)
        except (TypeError, ValueError):
            continue
        link = (v.get("urls") or {}).get("mp4_download")
        if duration >= 5 and isinstance(link, str) and link:
            who = v.get("creator") or v.get("author") or "Coverr"
            who = who.get("name", "Coverr") if isinstance(who, dict) else str(who)
            page = str(v.get("canonical_url") or v.get("url") or "")
            yield dict(media=link, url=page if page.startswith("https://") else "https://coverr.co",
                       credit=f"Stock footage: {who} / Coverr", provider="coverr")


def search_nasa(term, key=None):
    q = NASA.get(term)
    if not q:
        return
    with httpx.Client(timeout=30, headers=UA) as c:
        items = c.get("https://images-api.nasa.gov/search", params=dict(q=q, media_type="video")).raise_for_status().json()
        for it in items.get("collection", {}).get("items", [])[:12]:
            data = (it.get("data") or [{}])[0]
            title = data.get("title", "")
            if EVENT.search(title + " " + " ".join(data.get("keywords") or [])[:300]):
                continue
            files = c.get(it["href"]).raise_for_status().json()         # the item's list of renditions
            mp4 = [u for u in files if isinstance(u, str) and u.endswith(".mp4")]
            pick = next((u for tag in ("~mobile", "~small", "~medium", "~orig") for u in mp4 if tag in u), None)
            if pick:
                nid = data.get("nasa_id", "")
                yield dict(media=pick.replace("http://", "https://"), url=f"https://images.nasa.gov/details/{nid}",
                           credit=f"Stock footage: NASA ({data.get('center') or 'public domain'})", provider="nasa")


def search_commons(term, key=None):
    words = [w for w in term.split() if len(w) > 3]
    with httpx.Client(timeout=30, headers=UA) as c:
        r = c.get("https://commons.wikimedia.org/w/api.php", params=dict(action="query", format="json", generator="search",
                  gsrnamespace=6, gsrlimit=20, gsrsearch=f"{term} filetype:video", prop="imageinfo", iiprop="url|size|mime|extmetadata"))
        pages = sorted(r.raise_for_status().json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        i = (p.get("imageinfo") or [{}])[0]
        meta = i.get("extmetadata", {})
        title = p["title"].removeprefix("File:").replace("_", " ")
        licence = re.sub(r"<[^>]+>", "", meta.get("LicenseShortName", {}).get("value", "")).strip()
        desc = re.sub(r"<[^>]+>", " ", meta.get("ImageDescription", {}).get("value", ""))[:400]
        if (not FREE.match(licence) or meta.get("Restrictions", {}).get("value") or EVENT.search(title + " " + desc)
                or not any(w.lower() in title.lower() for w in words) or i.get("height", 0) < 480
                or not 0 < i.get("size", 0) <= 60_000_000 or i.get("duration", 99) < 5):
            continue
        who = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()[:40] or "Wikimedia Commons"
        yield dict(media=i["url"], url=i.get("descriptionurl", "https://commons.wikimedia.org"),
                   credit=f"Stock footage: {who}, {licence} / Wikimedia Commons", provider="commons")


def download(clip, path):
    p = urlsplit(clip["media"])
    if p.scheme != "https" or not any(p.hostname == h or (p.hostname or "").endswith("." + h) for h in HOSTS[clip["provider"]]):
        raise ValueError("unexpected stock host")
    with httpx.Client(timeout=60, follow_redirects=True, headers=UA) as c, c.stream("GET", clip["media"]) as r:
        r.raise_for_status()
        data = b""
        for part in r.iter_bytes():
            data += part
            if len(data) > 60_000_000:
                raise ValueError("stock clip too large")
    if urlsplit(str(r.url)).scheme != "https":         # the start host is checked above; providers then hand off to their own CDNs
        raise ValueError("stock clip redirected off https")
    # 7 s, silent, filled to the top area (1080 x 1000), 30 fps
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-protocol_whitelist", "pipe", "-i", "pipe:0", "-t", "7", "-an",
                    "-vf", "scale=1080:1000:force_original_aspect_ratio=increase,crop=1080:1000,fps=30,eq=saturation=1.08:contrast=1.04",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(path)],
                   input=data, check=True, timeout=90)


def prepare(story, folder, n=3):
    """Find up to n stock clips. Any failure leaves the story as it was."""
    if story.get("broll") is not None or story.get("domain") not in ("AI", "World", "Trending"):
        return
    keys = [("pexels", os.environ.get("PEXELS_API_KEY"), search_pexels), ("pixabay", os.environ.get("PIXABAY_API_KEY"), search_pixabay),
            ("coverr", os.environ.get("COVERR_API_KEY"), search_coverr)]
    keys = [k for k in keys if k[1]] + [("nasa", "-", search_nasa), ("commons", "-", search_commons)]
    if os.environ.get("NIS_STOCK") == "off":
        return
    got, seen = [], set()
    for term in terms(story, n):
        for name, key, search in keys:
            try:
                for clip in search(term, key):
                    if clip["url"] in seen:
                        continue
                    path = Path(folder) / f"broll{len(got)}.mp4"
                    download(clip, path)
                    seen.add(clip["url"])
                    got.append(dict(file=path.name, term=term, credit=clip["credit"], url=clip["url"]))
                    break
                else:
                    continue
                break
            except (httpx.HTTPError, OSError, ValueError, KeyError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
                print(f"Stock search failed on {name} for {term!r}: {type(exc).__name__}")
    story["broll"] = got
    for c in got:
        story.setdefault("photos", []).append(dict(title=c["term"], url=c["url"], credit=c["credit"] + " (general footage, not of this event)"))

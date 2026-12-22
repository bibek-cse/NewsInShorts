"""Moving stock footage for the top of the reel, the way MoneyPrinterTurbo finds it (Pexels, then Pixabay).

Stock clips only show a general setting, never the event: search terms come from a fixed list
of things anyone could film (servers, a lab, storm clouds, a port), chosen from the story's topics
and words. Nothing is searched from names, places or events. Every clip carries a "Stock footage"
label on screen and a credit in the end card and the YouTube description.

Needs a free key in the PEXELS_API_KEY or PIXABAY_API_KEY repository secret. Without one,
the reel keeps the source pages and photos it already has."""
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
HOSTS = {"pexels": ("videos.pexels.com", "player.vimeo.com"), "pixabay": ("cdn.pixabay.com",)}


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


def download(clip, path):
    p = urlsplit(clip["media"])
    if p.scheme != "https" or not any(p.hostname == h or (p.hostname or "").endswith("." + h) for h in HOSTS[clip["provider"]]):
        raise ValueError("unexpected stock host")
    with httpx.Client(timeout=60, follow_redirects=True) as c, c.stream("GET", clip["media"]) as r:
        r.raise_for_status()
        data = b""
        for part in r.iter_bytes():
            data += part
            if len(data) > 60_000_000:
                raise ValueError("stock clip too large")
    final = urlsplit(str(r.url)).hostname or ""
    if not any(final == h or final.endswith("." + h) for h in HOSTS[clip["provider"]] + ("vimeocdn.com", "akamaized.net")):
        raise ValueError("stock clip redirected to an unexpected host")
    # 7 s, silent, filled to the top area (1080 x 1000), 30 fps
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-protocol_whitelist", "pipe", "-i", "pipe:0", "-t", "7", "-an",
                    "-vf", "scale=1080:1000:force_original_aspect_ratio=increase,crop=1080:1000,fps=30,eq=saturation=1.08:contrast=1.04",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(path)],
                   input=data, check=True, timeout=90)


def prepare(story, folder, n=3):
    """Find up to n stock clips. Any failure leaves the story as it was."""
    if story.get("broll") is not None or story.get("domain") not in ("AI", "World", "Trending"):
        return
    keys = [("pexels", os.environ.get("PEXELS_API_KEY"), search_pexels), ("pixabay", os.environ.get("PIXABAY_API_KEY"), search_pixabay)]
    keys = [k for k in keys if k[1]]
    if not keys:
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

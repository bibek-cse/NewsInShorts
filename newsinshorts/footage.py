"""Match silent documentary cutaways without substituting them for evidence."""
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import cv2
import httpx
import yaml

from . import ROOT
from .explore import strip


def match(story):
    if story.get("paid") or story.get("template") == "shop":
        return
    text = " ".join([story.get("title", ""), story["hook"], story.get("place") or ""] +
                    [s["title"] for s in story["sources"]])
    for item in yaml.safe_load((ROOT / "config/footage.yaml").read_text()) or []:
        if story.get("domain") in ("AI", "World", "Trending") and item["file"] != "chat.mp4":
            continue
        if any(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", text, re.I) for x in item["phrases"]):
            return item


def candidates(pages, phrase):
    """Only event-independent, public-domain cutaways with an exact subject in the title."""
    for p in sorted(pages, key=lambda x: x.get("index", 100)):
        i = (p.get("imageinfo") or [{}])[0]
        meta = i.get("extmetadata", {})
        title = p["title"].removeprefix("File:").replace("_", " ")
        licence = strip(meta.get("LicenseShortName", {}).get("value"))
        if (licence.lower() not in ("cc0", "public domain") or meta.get("Restrictions", {}).get("value")
                or not re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", title, re.I)
                or re.search(r"animation|simulation|render|generated|reconstruction|interview|report|cartoon", title, re.I)
                or i.get("mime") not in ("video/webm", "video/ogg") or i.get("height", 0) < 540
                or not 0 < i.get("size", 0) <= 40_000_000
                or urlsplit(i.get("url", ""))[:2] != ("https", "upload.wikimedia.org")
                or urlsplit(i.get("descriptionurl", ""))[:2] != ("https", "commons.wikimedia.org")):
            continue
        author = strip(meta.get("Artist", {}).get("value")) or "Wikimedia Commons"
        yield dict(file="cutaway.mp4", credit="Commons · " + licence, title=title,
                   terms=f"{author}, {licence}, cropped excerpt", url=i["descriptionurl"], media=i["url"])


def discover(story, folder=None):
    # Only use a named subject or a concrete literal phrase. Never guess a location.
    phrase = story.get("place") if story.get("template") == "explore" else None
    if not phrase:
        text = story.get("title", "") + " " + story["hook"]
        subjects = ("solar panels", "wind turbines", "solar eclipse", "lunar eclipse", "coral reef",
                    "rainforest", "glacier", "railway station", "rice field", "data center",
                    "circuit board", "electric vehicles", "ocean waves", "astronomical telescope",
                    "solar panel", "wind turbine", "electric vehicle", "Federal Reserve Board",
                    "Federal Reserve Building", "living root bridge", "Durga Puja", "ChatGPT",
                    "rocket launch", "space telescope", "solar flare", "semiconductor factory",
                    "air traffic control", "high speed rail", "container ship", "coral bleaching",
                    "sea ice", "solar farm", "offshore wind", "International Space Station")
        phrase = next((x for x in subjects if re.search(r"\b" + x + r"s?\b", text, re.I)), None)
    if not phrase or not re.fullmatch(r"[\w .'-]{3,70}", phrase):
        return
    with httpx.Client(timeout=12, headers={"User-Agent": "NewsInShorts/1.0 (+https://github.com/bibek-cse/NewsInShorts)"}) as client:
        r = client.get("https://commons.wikimedia.org/w/api.php", params=dict(action="query", format="json",
            generator="search", gsrnamespace=6, gsrlimit=12, gsrsearch=f'"{phrase}" filetype:video',
            prop="imageinfo", iiprop="url|size|mime|extmetadata"))
        pages = r.raise_for_status().json().get("query", {}).get("pages", {}).values()
        clip = next(candidates(pages, phrase), None)
        if not clip:
            return
        if folder is None:
            return clip  # Phone player streams directly from the reviewed Commons host.
        with client.stream("GET", clip.pop("media")) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes(65536):
                data.extend(chunk)
                if len(data) > 40_000_000:
                    return
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-protocol_whitelist", "pipe", "-i", "pipe:0",
                        "-t", "28", "-an", "-vf", "fps=24,scale=-2:720", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", str(folder / clip["file"])], input=data, check=True, timeout=50)
        return clip


def prepare(story, folder):
    if story.get("footage") or story.get("paid") or story.get("template") == "shop":
        return
    try:
        if story.get("domain") in ("AI", "World", "Trending"):
            # Only the credited ChatGPT cutaway matches these editions; real source pages carry the rest.
            clip = match(story)
            if not clip or clip["file"] != "chat.mp4":
                return
        else:
            clip = match(story) or discover(story, folder)
        if clip:
            if clip["file"] == "chat.mp4":
                clip["terms"] += " · Combined edit also CC BY-SA 4.0, except third-party rights"
            story["footage"] = clip
            story.setdefault("photos", []).append(dict(title=clip["title"], url=clip["url"],
                credit=f"Illustrative footage: {clip['credit']} · {clip['terms']}"))
    except (OSError, httpx.HTTPError, ValueError, subprocess.SubprocessError) as exc:
        print("No usable cutaway, retaining the original visuals:", type(exc).__name__)


class Clip:
    """Decode frames at the narration clock. Never repeat or reverse a short clip."""
    def __init__(self, path):
        self.cap = cv2.VideoCapture(str(path))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.length = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.frame = None
        self.position = -1

    def read(self, t):
        if not 1 <= self.fps <= 240 or self.length < self.fps * 3:
            return None
        target = int(t * self.fps)
        if not 0 <= target < self.length:
            return None
        if target < self.position or target > self.position + 5:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, target)
            self.position = target - 1
        while self.position < target:
            ok, self.frame = self.cap.read()
            if not ok:
                self.cap.release()
                self.length = 0
                return None
            self.position += 1
        return self.frame


def open_clip(story, folder):
    item = story.get("footage") or match(story)
    if not item:
        return None, None
    name = item["file"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+\.mp4", name):
        return None, None
    path = (Path(folder) if name == "cutaway.mp4" else ROOT / "assets/archive") / name
    if path.is_file():
        return Clip(path), "Archive footage · " + item["credit"]
    return None, None


def enrich_wire(items, deadline):
    """Backfill at most three items per scan, including older stories."""
    import time
    budget = 3
    for item in items:
        if not budget or time.time() >= deadline:
            break
        if item.get("clip_checked") or item.get("paid") or item.get("group") == "Shop":
            continue
        story = dict(hook=item["title"], sources=[])
        if match(story):
            continue  # Bundled footage is resolved by the player.
        budget -= 1
        try:
            clip = discover(story)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            continue
        item["clip_checked"] = True
        if clip:
            item["archive_clip"] = clip

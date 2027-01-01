"""Find a publisher's own reusable video on the cited article, never a related player."""
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import cv2
import httpx

from . import sources
from .capture import public_host

LICENSES = {"https://creativecommons.org/licenses/by/4.0": "CC BY 4.0",
            "https://creativecommons.org/publicdomain/zero/1.0": "CC0 1.0"}


def same_publisher(page, media):
    owner = sources.source_for(page)
    link = urlsplit(media)
    return (owner and link.scheme == "https" and link.username is None and link.port in (None, 443)
            and not link.query and not link.fragment and link.path.lower().endswith((".mp4", ".webm"))
            and any(link.hostname == h or (link.hostname or "").endswith("." + h) for h in owner["hosts"]))


def candidates(documents, source):
    for raw in documents:
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            graph = node.get("@graph")
            for article in graph if isinstance(graph, list) else [node]:
                if not isinstance(article, dict) or article.get("@type") not in ("NewsArticle", "Article", "ReportageNewsArticle"):
                    continue
                canonical = article.get("url") or article.get("mainEntityOfPage")
                if isinstance(canonical, dict):
                    canonical = canonical.get("@id")
                if canonical != source["url"]:
                    continue
                video = article.get("video")
                if isinstance(video, list) and len(video) == 1:
                    video = video[0]
                if not isinstance(video, dict) or video.get("@type") != "VideoObject":
                    continue
                media, license_url = video.get("contentUrl"), video.get("license")
                if not isinstance(media, str) or not isinstance(license_url, str):
                    continue
                license_url = license_url.rstrip("/")
                if license_url not in LICENSES or not same_publisher(canonical, media):
                    continue
                creator = video.get("creator") or video.get("author")
                name = creator.get("name") if isinstance(creator, dict) else creator
                title = video.get("name")
                if not all(isinstance(x, str) and x.strip() and not re.search(r"[<>\x00-\x1f]", x)
                           for x in (name, title)) or len(name) > 55 or len(title) > 150:
                    continue
                publisher = source["publisher"]
                credit = name if name == publisher else f"{name} via {publisher}"
                yield dict(media=media, url=canonical, credit=credit, term=title,
                           rights=f"{title} · {LICENSES[license_url]} {license_url}/ · cropped, muted excerpt")


def capture_video(camera, source, folder, index):
    """Keep temporary discovery data out of public story JSON."""
    documents = camera.page.eval_on_selector_all('script[type="application/ld+json"]',
        'els => els.slice(0,20).map(e=>e.textContent.slice(0,150000))')
    clip = next(candidates(documents, source), None)
    if clip:
        (Path(folder) / f"publisher-{index}.json").write_text(json.dumps(clip), encoding="utf-8")


def fetch(media, raw):
    if not public_host(urlsplit(media).hostname):
        raise ValueError("Non-public video host")
    with httpx.stream("GET", media, headers=sources.UA, timeout=12, follow_redirects=False) as response:
        response.raise_for_status()
        if response.headers.get("content-type", "").split(";")[0] not in ("video/mp4", "video/webm"):
            raise ValueError("Expected video")
        with raw.open("wb") as out:
            for block in response.iter_bytes(65536):
                if out.tell() + len(block) > 80_000_000:
                    raise ValueError("Publisher video too large")
                out.write(block)


def opening(story, folder):
    from .broll import best_parts, cut
    folder = Path(folder)
    cited = {(b.get("evidence") or {}).get("source") for b in story["beats"]}
    for index, source in enumerate(story.get("sources", [])):
        path = folder / f"publisher-{index}.json"
        if index not in cited or not path.is_file():
            continue
        try:
            clip = json.loads(path.read_text(encoding="utf-8"))
            media = clip.pop("media")
            if source["url"] != clip["url"] or not same_publisher(clip["url"], media):
                continue
            with TemporaryDirectory(dir=folder) as temp:
                raw = Path(temp) / ("original" + Path(media).suffix)
                fetch(media, raw)
                starts = best_parts(raw, most=1)
                if not starts:
                    continue
                out = Path(temp) / "broll0.mp4"
                cut(raw, starts[0], out)
                cap = cv2.VideoCapture(str(out))
                try:
                    if cap.get(cv2.CAP_PROP_FRAME_COUNT) < 90 or not cap.read()[0]:
                        continue
                finally:
                    cap.release()
                out.replace(folder / out.name)
                return [dict(clip, file=out.name, publisher_video=True, beat=0)]
        except Exception as exc:
            print("Publisher video unavailable:", type(exc).__name__)
    return []

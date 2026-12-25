"""One shareable picture per story (1080 x 1350): photo, headline, key facts and sources in the reel's frame.
It is the preview when a link is shared, the picture search engines read, and the Posts view of the app."""
import random
import re
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw
from . import render as R
from .documentary import INK, PAPER, ROUND, Face, wrap
from .modern import ACCENT, LABEL

W, H, INSET, LEFT = 1080, 1350, 28, 76
VERSION = 2                        # raise it to draw every post again at the next edition


def facts(text, most=3):
    """The first sentences of the story, each short enough for one point."""
    parts = [x.strip() for x in re.split(r"(?<=[.!?।])\s+(?=\S)", text) if x.strip()]
    return [p for p in parts if len(p) <= 170 and len(p.split()) >= 5 and not p.endswith("?")][:most]


def background(item, folder):
    """A reviewed library photo that fits the story, or None."""
    from . import broll
    words = " ".join([item["hook"], item["text"], item["sources"][0]["title"]])
    rng = random.Random(item.get("pair", item["id"]))
    usual, fits = list(broll.USUAL[item["domain"]]), broll.by_words(words)
    rng.shuffle(usual); rng.shuffle(fits)                       # so that posts of one section do not all look alike
    names = broll.places(words)[:2] + (fits + usual if item["domain"] == "World" else rng.sample(fits + usual, len(fits + usual)))
    for k, name in enumerate(list(dict.fromkeys(names))[:4]):
        got = broll.picture(name, folder, f"post{k}", set(), rng)
        if got:
            f = Path(folder) / got[0]["file"]
            img = cv2.imread(str(f))
            f.unlink(missing_ok=True)
            return img, got[0]
    return None, None


def draw(item, photo=None):
    lang, domain = item["lang"], item["domain"]
    accent = ACCENT.get(domain, ACCENT["AI"])
    f = np.full((H, W, 3), INK[::-1], np.uint8)
    top = 760
    if photo is not None:
        k = max(W / photo.shape[1], top / photo.shape[0])
        p = cv2.resize(photo, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        x, y = (p.shape[1] - W) // 2, int((p.shape[0] - top) * .4)
        f[:top] = p[y:y + top, x:x + W]
    else:
        g = np.linspace(.62, .12, top, dtype=np.float32)[:, None, None]
        f[:top] = np.clip(np.array(accent[::-1], np.float32) * g + np.array(INK[::-1], np.float32) * (1 - g), 0, 255).astype(np.uint8)
    y = np.arange(top, dtype=np.float32) / top
    shade = np.clip(1 - .55 * np.clip((.26 - y) / .26, 0, 1) - 1.02 * np.clip((y - .42) / .58, 0, 1) ** 1.3, 0, 1)[:, None, None]
    f[:top] = (f[:top] * shade + np.array(INK[::-1], np.float32) * (1 - shade)).astype(np.uint8)
    im = Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(im)
    logo = Image.fromarray(R.logo_layer(70))
    im.paste(logo, (LEFT, 78), logo)
    d.text((LEFT + 90, 113), "NEWS IN SHORTS", font=R.font("cap", 40), anchor="lm", fill=PAPER)
    text = LABEL.get(domain, LABEL["AI"]).get(lang) or LABEL["AI"]["en"]
    c = Face(32, lang)
    w = c.getlength(text) + 48
    d.rounded_rectangle((W - LEFT - w, 82, W - LEFT, 144), 11, fill=accent)
    c.draw(d, W - LEFT - w + 24, 125, text, INK)
    # Headline first; the facts take what is left, and one is dropped rather than squeezed.
    wide = W - 2 * LEFT
    tall = 1.16 if lang == "en" else 1.46
    face, lines = wrap(item["hook"], lang, wide - 20, 4, 82 if lang == "en" else 74)
    step = int(face.size * tall)
    points = facts(item["text"])
    foot = H - 150
    while True:
        size = 35 if lang == "en" else 33
        rows = [wrap(p, lang, wide - 40, 3, size) for p in points]
        need = sum(len(l) * int(fc.size * (1.32 if lang == "en" else 1.55)) + 20 for fc, l in rows)
        start = foot - need - 34 - len(lines) * step
        if start >= 500 or not points:
            break
        points = points[:-1]
    y = min(start, 640)
    y = max(y, 430)
    for line in lines:
        face.draw(d, LEFT, y + int(face.size * (.97 if lang == "en" else 1.02)), line, PAPER)
        y += step
    y += 30
    for fc, ls in rows:
        st = int(fc.size * (1.32 if lang == "en" else 1.55))
        d.rounded_rectangle((LEFT, y + 6, LEFT + 7, y + len(ls) * st - 4), 3, fill=accent)
        for line in ls:
            fc.draw(d, LEFT + 32, y + int(fc.size * (1.0 if lang == "en" else 1.08)), line, (214, 217, 226))
            y += st
        y += 20
    s0 = item["sources"][0]
    names = " + ".join(dict.fromkeys(s["publisher"] for s in item["sources"]))
    d.line((LEFT, H - 138, W - LEFT, H - 138), fill=(62, 65, 78), width=2)
    line = " · ".join(filter(None, ["Source: " + names, s0.get("date"), "Preprint" if item.get("preprint") else ""]))
    g, ls = R.fit_copy(line, "label", "en", wide, 1, 29)
    d.text((LEFT, H - 104), line, font=g, anchor="lm", fill=PAPER)
    d.text((LEFT, H - 66), "@ainewsinshorts  ·  bibek-cse.github.io/NewsInShorts", font=R.font("text", 25), anchor="lm", fill=(150, 154, 168))
    # The same frame as the reels.
    k = 2
    fr = Image.new("RGBA", (W * k, H * k), INK + (255,))
    e = ImageDraw.Draw(fr)
    x0, y0, x1, y1 = INSET * k, INSET * k, (W - INSET) * k - 1, (H - INSET) * k - 1
    e.rounded_rectangle((x0, y0, x1, y1), ROUND * k, fill=(0, 0, 0, 0), outline=(255, 255, 255, 92), width=3 * k)
    r, n, t = ROUND * k, 150 * k, 8 * k
    for box, a0, bars in (((x0, y0, x0 + 2 * r, y0 + 2 * r), 180, ((x0 + r, y0, x0 + n, y0 + t), (x0, y0 + r, x0 + t, y0 + n))),
                          ((x1 - 2 * r, y1 - 2 * r, x1, y1), 0, ((x1 - n, y1 - t, x1 - r, y1), (x1 - t, y1 - n, x1, y1 - r)))):
        e.arc(box, a0, a0 + 90, fill=accent, width=t)
        for b in bars:
            e.rectangle(b, fill=accent)
    fr = fr.resize((W, H), Image.LANCZOS)
    im.paste(fr, (0, 0), fr)
    return im


def make(site, item, photo=None):
    """Write media/<id>-post.jpg. Without a photo from the reel, one is taken from the library."""
    media = Path(site) / "media"
    out = media / (item["id"] + "-post.jpg")
    credit = None
    if photo is None:
        try:
            photo, credit = background(item, media)
        except Exception as exc:
            print("Post without a photo:", type(exc).__name__, str(exc)[:80])
    draw(item, photo).save(out, quality=86, optimize=True)
    item["post"] = VERSION
    if credit and credit["url"] not in {p["url"] for p in item.setdefault("photos", [])}:
        item["photos"].append(dict(title=credit["term"], url=credit["url"], credit="File footage: " + credit["credit"]))

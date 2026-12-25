"""Modern vertical style, used for every section.

Split screen: the real source (page capture with the quote marked, the whole page scrolling,
or a photo) fills the top, and big word-by-word captions sit on a dark panel below.
The top picture changes every 2.4 seconds with a quick punch-in zoom and a short flash,
so there is always something new to look at. Colour marks only the word being spoken."""
import re
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from . import render as R
from .reel import Reel, feature

W, H, FPS = R.W, R.H, R.FPS
TOP = 1000                         # the picture; the panel below holds the captions
CUT = 2.4                          # seconds between picture changes
SPOKEN = (255, 214, 10)            # the word being spoken
ACCENT = {"AI": (139, 92, 246), "World": (255, 176, 32), "Trending": (34, 197, 94)}
LABEL = {"AI": {"en": "AI NEWS", "hi": "AI न्यूज़", "bn": "AI খবর"},
         "World": {"en": "GLOBAL NEWS", "hi": "दुनिया", "bn": "বিশ্ব"},
         "Trending": {"en": "TRENDING ON GITHUB", "hi": "GitHub पर ट्रेंडिंग", "bn": "GitHub-এ ট্রেন্ডিং"},
         "learn": {"en": "HOW IT WORKS", "hi": "कैसे काम करता है", "bn": "কীভাবে কাজ করে"},
         "ranking": {"en": "BEST AI NOW", "hi": "सबसे अच्छा AI", "bn": "সেরা AI"},
         "sports": {"en": "SPORTS", "hi": "खेल", "bn": "খেলা"}}


def label(story):
    """The tag on the picture: the series or sport when there is one, otherwise the part of the app."""
    key = next((t for t in ("learn", "ranking", "sports") if t in (story.get("topics") or [])[:2]), story.get("domain", "AI"))
    names = LABEL.get(key, LABEL["AI"])
    return names.get(story.get("lang", "en")) or names["en"]


@lru_cache(4)
def panel(domain):
    """Dark panel with a thin accent rule, drawn once."""
    y = np.linspace(0, 1, H - TOP, dtype=np.float32)[:, None, None]
    top, bottom = np.array([28, 20, 16], np.float32), np.array([10, 8, 7], np.float32)        # BGR
    p = np.repeat((top * (1 - y) + bottom * y), W, axis=1).astype(np.uint8)
    p[:6] = ACCENT.get(domain, ACCENT["AI"])[::-1]
    return p


@lru_cache(8)
def chip(domain, lang):
    text = LABEL.get(domain, LABEL["AI"]).get(lang, LABEL.get(domain, LABEL["AI"])["en"])
    f = R.font("cap", 38, lang)
    w = round(f.getlength(text)) + 64
    def paint(d):
        d.rounded_rectangle((0, 0, w, 66), 33, fill=ACCENT.get(domain, ACCENT["AI"]))
        d.text((32, 33), text, font=f, anchor="lm", fill=(12, 12, 16))
    return R.text_layer(paint, w + 4, 70, shadow=False)


@lru_cache(300)
def caption(tokens, lang, active):
    """Two lines at most, very large; the spoken word in yellow, the rest white with a dark outline."""
    words = tuple(t.upper() if lang == "en" else t for t in tokens)
    kind = "head" if lang == "en" else "cap"
    face, rows = R.fit_copy(" ".join(words), kind, lang, 960, 2, 132 if lang == "en" else 104)
    step = int(face.size * (1.08 if lang == "en" else 1.45))
    stroke = max(4, face.size // 18)
    def paint(d):
        k = 0
        for i, line in enumerate(rows):
            parts = line.split()
            x = W // 2 - face.getlength(line) / 2
            y = 10 + i * step
            for j, w in enumerate(parts):
                d.text((x, y), w, font=face, fill=SPOKEN if k == active else (255, 255, 255),
                       stroke_width=stroke, stroke_fill=(8, 8, 12))
                x += face.getlength(w + " ")
                k += 1
    return R.text_layer(paint, W, len(rows) * step + 30, shadow=True)


def _vignette():
    y, x = np.mgrid[0:TOP, 0:W].astype(np.float32)
    d = ((x - W / 2) / (W * .75)) ** 2 + ((y - TOP * .45) / (TOP * .8)) ** 2
    v = np.clip(1.08 - .42 * d, .55, 1.0) * 255
    return cv2.merge([v.astype(np.uint8)] * 3)


VIGNETTE = _vignette()


@lru_cache(8)
def stock_label(credit):
    text = "STOCK FOOTAGE" + (f" · {credit}" if credit else "")
    f = R.font("label", 26, "en")
    w = round(f.getlength(text)) + 36
    def paint(d):
        d.rounded_rectangle((0, 0, w, 44), 10, fill=(0, 0, 0, 170))
        d.text((18, 22), text, font=f, anchor="lm", fill=(235, 235, 235))
    return R.text_layer(paint, w + 2, 46, shadow=False)


def zoom(img, s, cx=.5, cy=.5):
    """Scale about a point without changing the size (a punch-in)."""
    h, w = img.shape[:2]
    cw, ch = w / s, h / s
    x0 = min(max(cx * w - cw / 2, 0), w - cw)
    y0 = min(max(cy * h - ch / 2, 0), h - ch)
    crop = img[int(y0):int(y0 + ch), int(x0):int(x0 + cw)]
    return cv2.resize(crop, (w, h), interpolation=cv2.INTER_LINEAR)


def page_column(img):
    """The whole captured page at full width on white, sharp, for a slow scroll from top to bottom."""
    k = W / img.shape[1]
    col = cv2.resize(img, (W, max(TOP, round(img.shape[0] * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    return col[:4 * TOP]


def fit_top(img):
    return R.cover(img, W, TOP)


class Modern(Reel):
    def __init__(self, story, root):
        self.domain = story.get("domain", "AI")
        self.photos, self.fulls = {}, {}
        from .footage import Clip
        self.stock = [Clip(Path(root) / c["file"]) for c in story.get("broll") or []
                      if re.fullmatch(r"broll\d\.mp4", c.get("file", "")) and (Path(root) / c["file"]).is_file()]
        self.stock_credit = [c["credit"].removeprefix("Stock footage: ") for c in story.get("broll") or []]
        super().__init__(story, root)
        self.kind = {"AI": "ai", "World": "news", "Trending": "tech"}.get(self.domain, "ai")
        root = Path(root)
        self.clips = [R.chunk(R_words(b), max_words=3, max_chars=16 if self.lang == "en" else 22) for b in self.beats]
        for i, b in enumerate(self.beats):
            shot = b.get("shot") or {}
            if shot.get("type") == "page" and i not in self.pages:
                try:
                    self.pages[i] = R.PageShot(root, dict(shot, quote=(b.get("evidence") or {}).get("quote", "")))
                except FileNotFoundError:
                    pass
            if shot.get("full") and i not in self.fulls:
                img = cv2.imread(str(root / shot["full"]))
                if img is not None:
                    self.fulls[i] = page_column(img)
            if shot.get("type") == "image":
                img = cv2.imread(str(root / shot["file"]))
                if img is not None:
                    self.photos[i] = fit_top(img)
            if b.get("question"):
                continue
        self.cover = self.frame(int(.6 * FPS))
        self.cues = [(self.beats[0]["_start"] + .05, "impact")]
        for i, b in enumerate(self.beats):
            start, dur = b["_start"], b["_dur"]
            if i:
                self.cues.append((start, "whoosh"))
            k = 1
            while k * CUT < dur - .8:
                self.cues.append((start + k * CUT, "whoosh"))
                k += 1
            for g in self.clips[i][1:]:
                if any(re.search(r"\d", w[0]) for w in g):          # a soft pop only when a number lands
                    self.cues.append((g[0][1], "pop"))

    def views(self, i):
        """What the top can show during beat i, in order."""
        out = []
        if i in self.photos:
            out.append("photo")
        if i in self.pages:
            out.append("page")
        if i in self.fulls and self.domain != "Trending":       # a repository page starts with a long file list
            out.append("scroll")
        if self.stock and i:
            out.insert(1 if out else 0, "stock")                  # moving footage right after the source
        out.append("field")
        return out

    def top(self, i, b, t, elapsed):
        kinds = self.views(i)
        k = int(elapsed // CUT)
        local = elapsed - k * CUT
        view = kinds[k % len(kinds)]
        if view == "stock":
            j = (i + k) % len(self.stock)
            raw = self.stock[j].read(local + 1.5 * (i % 3))
            if raw is None:
                raw = self.stock[j].read(local)
            img = raw if raw is not None else self.motion.frame(t, i)[(H - TOP) // 2:(H - TOP) // 2 + TOP].copy()
            if raw is not None:
                R.blend(img, stock_label(self.stock_credit[j] if j < len(self.stock_credit) else ""), 40, 40)
        elif view == "photo":
            img = self.photos[i]
        elif view == "page":
            shot = self.pages[i]
            full = shot.frame(min(b["_dur"], elapsed), b["_dur"], background=None)
            # Fill the picture with the card: about 760 rows around it, enlarged.
            cy, half = int(shot.cy), 380
            y0 = min(max(cy - half, 0), H - 2 * half)
            img = R.cover(full[y0:y0 + 2 * half], W, TOP)
        elif view == "scroll":
            col = self.fulls[i]
            p = min(1., elapsed / max(b["_dur"], .1))
            y = int(R.ease(p) * max(0, col.shape[0] - TOP))
            img = col[y:y + TOP]
        else:
            f = self.motion.frame(t, i)
            img = f[(H - TOP) // 2 - 120:(H - TOP) // 2 - 120 + TOP].copy()
            layer = self.details.get(i, self.lead) if i else self.lead
            R.blend(img, layer, 0, TOP // 2 - layer.shape[0] // 2)
        # Punch in at every cut, then keep drifting so the picture is never still.
        s = 1.0 + .09 * R.out_expo(min(1., local / .22)) + .025 * local / CUT
        img = zoom(img, s, .5, .45 if view != "scroll" else .5)
        img = cv2.multiply(img, VIGNETTE, scale=1 / 255)          # film finish: a soft vignette
        if local < 2 / FPS and (k or i):
            img = cv2.addWeighted(img, .55, np.full_like(img, 255), .45, 0)
        elif local < 3 / FPS and (k or i):
            img = cv2.addWeighted(img, .82, np.full_like(img, 255), .18, 0)
        return img

    def frame(self, n):
        t = n / FPS
        i = sum(t >= c for c in self.cuts)
        if i >= len(self.beats):
            f = self.motion.frame(t, i)
            R.blend(f, self.end, 0, 0)
            return f
        b = self.beats[i]
        elapsed = max(0., t - b["_start"])
        f = np.empty((H, W, 3), np.uint8)
        raw = self.clip.read(t) if self.clip else None
        f[:TOP] = fit_top(raw) if raw is not None and i == 0 else self.top(i, b, t, elapsed)
        f[TOP:] = panel(self.domain)
        # Soft fade where the picture meets the panel.
        fade = np.linspace(0, 1, 90, dtype=np.float32)[:, None, None]
        f[TOP - 90:TOP] = (f[TOP - 90:TOP] * (1 - fade) + panel(self.domain)[12:13] * fade).astype(np.uint8)
        f[TOP:TOP + 6] = panel(self.domain)[:6]
        R.blend(f, chip(self.domain, "en" if b.get("caption_en") else self.lang), 48, TOP + 44)
        groups = self.clips[i]
        if groups:
            c = next((c for c in reversed(groups) if t >= c[0][1]), groups[0])
            current = max(0, sum(t >= w[1] for w in c) - 1)
            lang = "en" if b.get("caption_en") else self.lang
            layer = caption(tuple(w[0] for w in c), lang, current)
            pop = R.out_expo(min(1., (t - c[0][1]) / .12)) if t >= c[0][1] else 1.
            if pop < 1:
                k = .88 + .12 * pop
                layer = cv2.resize(layer, None, fx=k, fy=k, interpolation=cv2.INTER_LINEAR)
            R.blend(f, layer, (W - layer.shape[1]) // 2, TOP + 360 - layer.shape[0] // 2)
        R.blend(f, self.badges[int(bool(b.get("question")))], 0, H - 170)
        R.blend(f, R.logo_layer(78), W - 126, 48, .92)
        return f


def R_words(beat):
    from .reel import words
    return words(beat)

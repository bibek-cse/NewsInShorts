"""Vertical documentary renderer: real page captures, a highlighter, slow camera, captions."""
import json, re, subprocess, textwrap
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
from . import FONTS, voice as V, sound

W, H, FPS = 1080, 1920, 30
INK, PAPER, MARK = (12, 13, 16), (244, 242, 236), (255, 214, 10)   # RGB
TINT = {"Space": (38, 62, 128), "AI": (104, 52, 122), "Science": (20, 104, 104), "Economy": (30, 104, 62), "India": (132, 72, 24),
        "Cybersecurity": (124, 34, 44), "Health": (22, 92, 122), "Shop": (128, 44, 84), "World": (96, 34, 40), "Technology": (24, 84, 140), "Defence": (62, 78, 44)}
GAP, XF, END = 0.38, 9, 2.6       # pause between beats, crossfade frames, source card seconds
CAP_Y = 1330                       # caption centre: clear of the Shorts buttons and title


@lru_cache(64)
def font(kind, size, lang="en"):
    if lang in ("hi", "bn"):
        return ImageFont.truetype(str(FONTS / f"NotoSans-{'devanagari' if lang == 'hi' else 'bengali'}.ttf"), int(size * .92))
    return ImageFont.truetype(str(FONTS / {"head": "Anton.ttf", "serif": "Gloock.ttf", "cap": "InterDisplay-ExtraBold.otf",
                              "label": "InterDisplay-SemiBold.otf", "text": "InterDisplay-Medium.otf"}[kind]), size)


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def out_expo(x):
    return 1 - 2 ** (-10 * x) if x < 1 else 1.0


def blend(frame, layer, x, y, alpha=1.0):
    """Alpha-blend an RGBA layer on a BGR frame, clipped to the frame."""
    h, w = layer.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, frame.shape[1]), min(y + h, frame.shape[0])
    if x1 <= x0 or y1 <= y0 or alpha <= 0:
        return
    l = layer[y0 - y:y1 - y, x0 - x:x1 - x]
    a = l[..., 3:4].astype(np.float32) * (alpha / 255)
    roi = frame[y0:y1, x0:x1]
    roi[:] = (roi * (1 - a) + l[..., 2::-1] * a + .5).astype(np.uint8)


def cover(img, w=W, h=H):
    s = max(w / img.shape[1], h / img.shape[0])
    r = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    y, x = (r.shape[0] - h) // 2, (r.shape[1] - w) // 2
    return r[y:y + h, x:x + w]


@lru_cache(1)
def shades():
    """Vignette plus a floor gradient that keeps captions readable on any picture."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    v = 1 - .42 * np.clip((((x / W - .5) / .75) ** 2 + ((y / H - .47) / .72) ** 2), 0, 1)
    v *= 1 - .62 * np.clip((y - 960) / 420, 0, 1) ** 1.3
    v *= 1 - .45 * np.clip((330 - y) / 330, 0, 1)
    v = (v * 255).astype(np.uint8)
    rng = np.random.default_rng(3)
    grain = [cv2.merge([cv2.GaussianBlur(rng.integers(0, 255, (H, W), np.uint8), (0, 0), .8)] * 3) for _ in range(6)]
    return cv2.merge([v] * 3), grain


class ImageShot:
    """Full-bleed official picture. Move = [centre x, centre y, zoom] from and to, as fractions."""
    def __init__(s, root, d):
        img = cv2.imread(str(root / d["file"]))
        if img is None:
            raise FileNotFoundError(root / d["file"])
        s.a, s.b = d.get("from", [.5, .5, 1.0]), d.get("to", [.5, .5, 1.12])
        s.fit = max(W / img.shape[1], H / img.shape[0])
        k = s.fit * (s.a[2] + s.b[2]) / 2
        s.img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LANCZOS4)
        s.k = k

    def frame(s, t, dur):
        p = t / dur
        p = .75 * p + .25 * ease(p)
        z = s.a[2] * (s.b[2] / s.a[2]) ** p
        h, w = s.img.shape[:2]
        m = s.fit * z / s.k
        hw, hh = W / 2 / m, H / 2 / m
        cx = np.clip((s.a[0] + (s.b[0] - s.a[0]) * p) * w, hw, max(hw, w - hw))
        cy = np.clip((s.a[1] + (s.b[1] - s.a[1]) * p) * h, hh, max(hh, h - hh))
        M = np.float32([[m, 0, W / 2 - cx * m], [0, m, H / 2 - cy * m]])
        f = cv2.warpAffine(s.img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return cv2.multiply(f, shades()[0], scale=1 / 255)


def backdrop(root, d, page):
    if d.get("bg"):
        bg = cover(cv2.imread(str(root / d["bg"])))
    else:                                         # no licensed picture: a lit wall in the topic's colour
        y, x = np.mgrid[0:H:8, 0:W:8].astype(np.float32)
        glow = np.exp(-(((x / W - (.3 if d.get("tilt", 1) > 0 else .7)) / .62) ** 2 + ((y / H - .36) / .34) ** 2))[..., None]
        bg = cv2.resize((glow * np.float32(TINT.get(d.get("domain"), (70, 90, 120))[::-1]) * 1.35 + 12).clip(0, 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_CUBIC)
    small = cv2.GaussianBlur(cv2.resize(bg, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 9)
    bg = cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)
    return cv2.multiply(cv2.convertScaleAbs(bg, alpha=.42 if d.get("bg") else .8), shades()[0], scale=1 / 255)


class PageShot:
    """A real capture laid on a dark desk. Pixels are never redrawn: only a highlighter is added."""
    PAD = 70

    def __init__(s, root, d):
        page = cv2.imread(str(root / d["file"]))
        if page is None:
            raise FileNotFoundError(root / d["file"])
        x0, y0, x1, y1 = d.get("crop") or (0, 0, page.shape[1], page.shape[0])
        page = page[y0:y1, x0:x1]
        pad = d.get("margin", 0)       # blank paper around a paragraph-only capture
        if pad:
            page = cv2.copyMakeBorder(page, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=[int(c) for c in page[2, 2]])
        s.card_w = d.get("width", 1010)
        s.push = d.get("push", .075)
        s.card_w = min(s.card_w, d.get("max_h", 900) * page.shape[1] / page.shape[0])      # never reach the date or the captions
        k = s.card_w * max(1.15, 1 + s.push) / page.shape[1]
        s.page = cv2.resize(page, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        s.rects = [[int((x - x0 + pad) * k) - 8, int((y - y0 + pad) * k) - 9, int(w * k) + 16, int(h * k) + 18]
                   for x, y, w, h in d.get("highlights", [])]
        s.cy = d.get("y", 760)
        ph, pw = s.page.shape[:2]
        mask = np.zeros((ph + 2 * s.PAD, pw + 2 * s.PAD), np.uint8)
        cv2.rectangle(mask, (s.PAD, s.PAD + 18), (s.PAD + pw, s.PAD + ph + 18), 255, -1)
        s.shadow = cv2.GaussianBlur(mask, (0, 0), 26)
        s.bg = backdrop(root, d, page)
        s.side = d.get("tilt", 1)

    def frame(s, t, dur):
        page = s.page
        if s.rects:
            total = sum(r[2] for r in s.rects)
            start, span = .45, min(1.9, dur * .5)
            done = ease((t - start) / span) * total
            dim = 1 - .13 * ease((t - start + .3) / .6)
            page = cv2.convertScaleAbs(page, alpha=dim)
            for x, y, w, h in s.rects:
                x, y = max(0, x), max(0, y)
                r = int(min(w, done))
                if r > 2:
                    page[y:y + h, x:x + r] = cv2.multiply(s.page[y:y + h, x:x + r], (MARK[2] + 45., MARK[1] + 6., 255., 0), scale=1 / 255)
                done -= w
                if done <= 0:
                    break
            fx = float(np.mean([r[0] + r[2] / 2 for r in s.rects]))
            fy = float(np.mean([r[1] + r[3] / 2 for r in s.rects]))
        else:
            fx, fy = page.shape[1] / 2, page.shape[0] / 2
        ph, pw = page.shape[:2]
        p = t / dur
        z0 = s.card_w / pw
        q = ease(p * 1.5 - .15) if s.push > .2 else p
        z = z0 * (1 + s.push * q)
        turn = (1 - out_expo(min(1, t / 1.1))) * .16 + .010 * (1 - p)     # settles from a tilt
        lift = (1 - out_expo(min(1, t / .9))) * 150
        c = q * min(1, s.push / .4)                                       # drift the marked words to centre
        sx = W / 2 + (fx - pw / 2) * z0 * (1 - c)
        sy = s.cy + (fy - ph / 2) * z0 * (1 - c) + lift
        pts = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
        dst = []
        for x, y in pts:
            X, Y = (x - fx) * z, (y - fy) * z
            k = 1 / (1 + s.side * turn * X / W + turn * .5 * Y / W)
            dst.append([sx + X * k, sy + Y * k])
        M = cv2.getPerspectiveTransform(pts, np.float32(dst))
        off = np.float32([[1, 0, -s.PAD], [0, 1, -s.PAD], [0, 0, 1]])
        f = s.bg.copy()
        sh = cv2.warpPerspective(s.shadow, M @ off, (W, H), flags=cv2.INTER_LINEAR)
        f = cv2.multiply(f, cv2.merge([255 - cv2.convertScaleAbs(sh, alpha=.75)] * 3), scale=1 / 255)
        cv2.warpPerspective(page, M, (W, H), dst=f, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
        return f


@lru_cache(8)
def hook_shade(top, k):
    """Darken behind the headline so it reads on bright pictures too."""
    y = np.arange(H, dtype=np.float32)
    v = 1 - k * np.clip((y - top + 220) / 320, 0, 1)
    col = np.repeat((v * 255).astype(np.uint8)[:, None], W, 1)
    return cv2.merge([col] * 3)


class Montage:
    """Several pictures inside one sentence, cut on an even beat. Keeps Explore shorts moving."""
    def __init__(s, root, d):
        s.parts = [ImageShot(root, x) for x in d["shots"]]
        s.credits = [x.get("credit", "") for x in d["shots"]]

    def at(s, t, dur):
        n = len(s.parts)
        return min(n - 1, int(max(0, t) / dur * n))

    def frame(s, t, dur):
        k, each = s.at(t, dur), dur / len(s.parts)
        f = s.parts[k].frame(max(0, t - k * each), each)
        if k and t - k * each < .2:
            a = ease((t - k * each) / .2)
            f = cv2.addWeighted(s.parts[k - 1].frame(t - (k - 1) * each, each), 1 - a, f, a, 0)
        return f

    def credit(s, t, dur):
        return s.credits[s.at(t, dur)]


class Wall:
    """Headlines from different channels landing one after another, each under its own name."""
    def __init__(s, root, d):
        s.bg = backdrop(root, d, None)
        s.cards, y = [], d.get("y", 400)
        for k, c in enumerate(d["cards"][:3]):
            im = cv2.imread(str(root / c["file"]))
            w = 900
            k2 = min(w / im.shape[1], 340 / im.shape[0])                  # shrink to fit: a cut headline could mislead
            im = cv2.resize(im, None, fx=k2, fy=k2, interpolation=cv2.INTER_AREA)
            im = cv2.copyMakeBorder(im, 0, 0, 0, max(0, w - im.shape[1]), cv2.BORDER_CONSTANT, value=[int(c) for c in im[3, -3]])[:, :w]
            tab = Image.new("RGB", (w, 70), PAPER)
            ImageDraw.Draw(tab).text((30, 17), c["name"], font=font("label", 34), fill=INK)
            face = np.vstack([np.array(tab)[..., ::-1], im])
            h, pad = face.shape[0], 60
            layer = np.zeros((h + 2 * pad, w + 2 * pad, 4), np.uint8)
            mask = np.zeros(layer.shape[:2], np.uint8)
            mask[pad:pad + h, pad:pad + w] = 255
            layer[..., 3] = cv2.GaussianBlur(mask, (0, 0), 22) // 2
            layer[pad:pad + h, pad:pad + w, :3] = face[..., ::-1]
            layer[pad:pad + h, pad:pad + w, 3] = 255
            M = cv2.getRotationMatrix2D((w / 2 + pad, h / 2 + pad), (1.6, -1.3, .8)[k], 1)
            s.cards.append((cv2.warpAffine(layer, M, (w + 2 * pad, h + 2 * pad), flags=cv2.INTER_LINEAR), y - pad, .15 + k * .55))
            y += h + 44

    def frame(s, t, dur):
        f = s.bg.copy()
        for L, y, at in s.cards:
            p = out_expo(min(1, max(0, (t - at) / .6)))
            if p > 0:
                blend(f, L, (W - L.shape[1]) // 2, int(y + 190 * (1 - p) - 14 * t / dur), p)
        return f


class Spec:
    """One number from the maker's page, counted up on a lit stage."""
    def __init__(s, root, d):
        s.bg, s.d = backdrop(root, d, None), d
        s.lang = d.get("lang", "en")
        m = re.match(r"^(\D*)([\d.,]+)(.*)$", d["big"])
        s.parts = (m.group(1), float(m.group(2).replace(",", "")), m.group(3), len(m.group(2).partition(".")[2])) if m else None
        s.size = next((z for z in range(430, 110, -10) if font("head", z).getlength(d["big"]) <= 900), 110)
        s.unit = text_layer(s._unit, W, 260)

    def _unit(s, dr):
        f, lines = font("label", 58, s.lang), []
        for w in s.d["unit"].split():
            if lines and f.getlength(lines[-1] + " " + w) <= 860:
                lines[-1] += " " + w
            else:
                lines.append(w)
        for i, l in enumerate(lines[:3]):
            dr.text((W / 2, 20 + i * 76), l, font=f, fill=PAPER + (255,), anchor="ma")

    def frame(s, t, dur):
        f = s.bg.copy()
        p = out_expo(min(1, max(0, (t - .15) / 1.1)))
        txt = s.d["big"]
        if s.parts and p < 1:
            a, v, b, dec = s.parts
            txt = f"{a}{v * p:,.{dec}f}{b}"
        a = p * 360
        cv2.ellipse(f, (W // 2, 660), (452, 452), -90, 0, 360, (52, 52, 56), 5, cv2.LINE_AA)
        cv2.ellipse(f, (W // 2, 660), (452, 452), -90, 0, a, (MARK[2], MARK[1], MARK[0]), 9, cv2.LINE_AA)
        L = number_layer(txt, s.size)
        blend(f, L, 0, 600 - L.shape[0] // 2, min(1, t / .3))
        blend(f, s.unit, 0, 822, ease((t - .5) / .4))
        return f


class Price:
    """Store tags that swing in. A number appears only with the day it was seen."""
    def __init__(s, root, d):
        s.bg, s.tags = backdrop(root, d, None), []
        lang = d.get("lang", "en")
        for k, c in enumerate(d["stores"][:2]):
            w, h = 800, 320
            im = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
            dr = ImageDraw.Draw(im)
            dr.polygon([(110, 40), (w + 40, 40), (w + 40, h + 40), (110, h + 40), (40, h // 2 + 40)], fill=PAPER + (255,))
            dr.ellipse((92, h // 2 + 22, 128, h // 2 + 58), fill=INK + (255,))
            dr.text((180, 76), c["name"], font=font("label", 50), fill=INK + (255,))
            if c.get("price"):
                dr.text((180, 132), rupee_text(c["price"]), font=font("cap", 112), fill=INK + (255,))
                y, m, day = c["checked"].split("-")
                dr.text((180, 280), {"hi": f"{int(day)}/{int(m)}/{y} को देखी गई कीमत"}.get(lang, f"Price seen on {int(day)}/{int(m)}/{y}"), font=font("text", 36, lang), fill=(90, 90, 96, 255))
            else:
                dr.text((180, 170), {"hi": "आज की कीमत देखें"}.get(lang, "See today's price"), font=font("cap", 62, lang), fill=INK + (255,))
            s.tags.append(np.array(im))

    def frame(s, t, dur):
        f = s.bg.copy()
        y = 660 - 190 * (len(s.tags) - 1)
        for k, L in enumerate(s.tags):
            q = t - .1 - .35 * k
            if q > 0:
                ang = 9 * np.exp(-2.6 * q) * np.cos(7.5 * q) * (1 if k % 2 else -1)
                M = cv2.getRotationMatrix2D((110, L.shape[0] / 2), ang, .9 + .1 * out_expo(min(1, q / .5)))
                blend(f, cv2.warpAffine(L, M, (L.shape[1], L.shape[0]), flags=cv2.INTER_LINEAR), (W - L.shape[1]) // 2, int(y + k * 380 - L.shape[0] / 2), min(1, q / .2))
        return f


def rupee_text(n):
    from .shop import rupees
    return rupees(n)


@lru_cache(128)
def number_layer(txt, size):
    return text_layer(lambda dr: dr.text((W / 2, 40), txt, font=font("head", size), fill=PAPER + (255,), anchor="ma"), W, int(size * 1.35) + 80)


HI = {"Reported": "रिपोर्ट", "Official": "आधिकारिक", "Read the originals": "मूल स्रोत पढ़ें", "Space": "अंतरिक्ष", "Science": "विज्ञान", "Technology": "टेक्नोलॉजी", "Defence": "रक्षा", "Cybersecurity": "साइबर सुरक्षा",
      "World": "दुनिया", "India": "भारत", "Economy": "अर्थव्यवस्था", "Health": "स्वास्थ्य", "AD": "विज्ञापन", "Shop": "शॉप"}


def text_layer(draw_fn, w, h, shadow=True):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(im))
    a = np.array(im)
    if shadow:
        s = cv2.GaussianBlur(a[..., 3], (0, 0), 9).astype(np.float32) * .85
        al = a[..., 3].astype(np.float32)
        tot = al + s * (1 - al / 255)
        a[..., :3] = (a[..., :3] * (al / np.maximum(tot, 1))[..., None]).astype(np.uint8)
        a[..., 3] = np.clip(tot, 0, 255).astype(np.uint8)
    return a


def chunk(words, max_words=5, max_chars=27):
    """Caption groups that end at punctuation where they can."""
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or len(" ".join(c[0] for c in cur)) + len(w[0]) > max_chars):
            out.append(cur); cur = []
        cur.append(w)
        if w[0][-1] in ".,!?;:—।" and len(cur) >= 2:
            out.append(cur); cur = []
    if cur:
        if len(cur) == 1 and out and len(out[-1]) <= max_words and out[-1][-1][0][-1] not in ".!?।":
            out[-1] += cur
        else:
            out.append(cur)
    return out


@lru_cache(512)
def caption_layer(texts, active, lang):
    f = font("cap", 72, lang)
    lines, cur = [], []
    sp = f.getlength(" ")
    for i, w in enumerate(texts):
        if cur and sum(f.getlength(texts[j]) + sp for j in cur) + f.getlength(w) > 860:
            lines.append(cur); cur = []
        cur.append(i)
    lines.append(cur)
    if len(lines) == 2:                      # balance, so no word is left alone
        n = len(texts)
        wd = lambda a, b: sum(f.getlength(t) + sp for t in texts[a:b])
        k = min(range(1, n), key=lambda k: max(wd(0, k), wd(k, n)))
        lines = [list(range(k)), list(range(k, n))]
    lh = 88

    def d(dr):
        for li, idx in enumerate(lines):
            x = (W - sum(f.getlength(texts[j]) for j in idx) - sp * (len(idx) - 1)) / 2
            for j in idx:
                dr.text((x, 30 + li * lh), texts[j], font=f, fill=(MARK if j == active else PAPER) + (255,))
                x += f.getlength(texts[j]) + sp
    return text_layer(d, W, 60 + lh * len(lines) + 20)


@lru_cache(64)
def stamp_layer(domain, publisher, date, fill=MARK, lang="en"):
    def d(dr):
        word = HI.get(domain, domain) if lang == "hi" else domain
        f1, f2 = font("label", 33, lang if word != domain else "en"), font("text", 33)
        x = 64
        w = dr.textlength(word.upper(), f1)
        dr.rectangle((x, 12, x + w + 32, 64), fill=fill + (255,))
        dr.text((x + 16, 19), word.upper(), font=f1, fill=INK + (255,))
        x += w + 54
        dr.text((x, 19), publisher, font=font("label", 33), fill=PAPER + (255,))
        x += dr.textlength(publisher, font("label", 33)) + 18
        dr.text((x, 19), date, font=f2, fill=PAPER + (205,))
    return text_layer(d, W, 84)


@lru_cache(64)
def credit_layer(text):
    f = font("text", 28)
    return text_layer(lambda dr: dr.text((W / 2, 10), text, font=f, fill=PAPER + (200,), anchor="ma"), W, 60)


@lru_cache(32)
def head_layer(line, size, mark, lang, face="head"):
    f = font(face, size, lang)
    return text_layer(lambda dr: dr.text((64, 30), line, font=f, fill=(MARK if mark else PAPER) + (255,)), W, int(size * 1.5) + 50)


def head_size(lines, lang, face="head"):
    for size in range(210, 90, -4):
        if max(font(face, size, lang).getlength(l) for l in lines) <= W - 150:
            return size
    return 90


def end_layer(story):
    def d(dr):
        y = 560
        hi = story.get("lang") == "hi"
        dr.text((64, y), {"hi": HI["Read the originals"], "bn": "মূল সূত্র দেখুন"}.get(story.get("lang"), "Read the originals"), font=font("head", 84 if hi else 96, story.get("lang", "en")), fill=PAPER + (255,))
        y += 170
        for s in story["sources"]:
            dr.text((64, y), s["publisher"], font=font("label", 46), fill=MARK + (255,))
            y += 62
            for l in textwrap.wrap(s["title"], 42)[:2]:
                dr.text((64, y), l, font=font("text", 40), fill=PAPER + (255,)); y += 52
            dr.text((64, y + 2), "  ·  ".join(x for x in (s["url"].split("/")[2].removeprefix("www."), s["date"]) if x), font=font("text", 33), fill=PAPER + (190,))
            y += 92
    return text_layer(d, W, H, shadow=False)


def plan(story):
    """Voice every beat and lay the timeline out."""
    t, audio, cuts = 0.12, [np.zeros(int(.12 * V.SR), np.float32)], []
    for i, b in enumerate(story["beats"]):
        last = i == len(story["beats"]) - 1
        pace = .95 if i == 0 else .97 if last else 1.02 if i % 2 else 1.0          # a presenter's rhythm: land the hook, move, then settle
        a, words = V.narrate(b["text"], story["voice"], story.get("speed", 1.0) * pace, gap=.34 if i == 0 else .26)
        g = V.pause(b["text"], GAP + (.18 if i == 0 else 0))
        b["_start"], b["_dur"] = (0 if i == 0 else t), len(a) / V.SR + g + (t if i == 0 else 0)
        b["_words"] = [(w, t + s, t + e) for w, s, e in words]
        if i:
            cuts.append(t)
        audio += [a, np.zeros(int(g * V.SR), np.float32)]
        t += len(a) / V.SR + g
    cuts.append(t)
    audio.append(np.zeros(int(END * V.SR), np.float32))
    return np.concatenate(audio), cuts, t + END


def headline_cover(story, scene):
    """Keep the original image visible and the headline inside mobile controls."""
    canvas = Image.new("RGB", (W, H), "#f7f9fc")
    dr = ImageDraw.Draw(canvas)
    lang = story.get("lang", "en")
    canvas.paste(Image.open(FONTS.parent.parent / "icon.png").convert("RGB").resize((100, 100)), (68, 200))
    dr.text((194, 210), "NEWS IN SHORTS", font=font("head", 58), fill="#11203b")
    dr.text((890, 224), lang.upper(), font=font("label", 42), fill="#cc2118")
    canvas.paste(Image.fromarray(scene[490:1110, :, ::-1]), (0, 354))
    dr.rectangle((0, 974, W, 990), fill="#d50e03")
    lines = story["hook_lines"]
    size = min(120, int(490 / len(lines) / 1.45))
    while size > 12 and max(font("head", size, lang).getlength(l) for l in lines) > 858:
        size -= 2
    for i, line in enumerate(lines):
        dr.text((68, 1045 + i * int(size * 1.45)), line, font=font("head", size, lang), fill="#11203b")
    dr.text((68, 1560), "@ainewsinshorts", font=font("label", 42), fill="#bb2118")
    return cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)


class Film:
    def __init__(s, story, root):
        s.story, s.root, s.lang = story, Path(root), story.get("lang", "en")
        try:
            s.audio, s.cuts, s.total = plan(story)
        except Exception:
            fallback = {"en-IN-PrabhatNeural": "bm_george", "hi-IN-MadhurNeural": "hm_omega",
                        "bn-IN-BashkarNeural": "bn-BD-PradeepNeural"}
            if story["voice"] not in fallback:
                raise
            print("Primary speech unavailable, retrying the full track with a backup voice")
            story["voice"] = fallback[story["voice"]]
            s.audio, s.cuts, s.total = plan(story)
        s.kind = story.get("template", "tech")
        s.shots = [dict(image=ImageShot, montage=Montage, wall=Wall, page=PageShot, spec=Spec, price=Price)[b["shot"]["type"]](s.root, dict(b["shot"], domain=story["domain"], lang=s.lang)) for b in story["beats"]]
        s.cover = headline_cover(story, s.shots[0].frame(.1, story["beats"][0]["_dur"]))
        s.chunks = [chunk(b["_words"]) for b in story["beats"]]
        last = s.shots[-1]
        s.endbg = cv2.convertScaleAbs(cv2.GaussianBlur(cv2.resize(last.frame(.1, 1), (W // 4, H // 4)), (0, 0), 12), alpha=.35)
        s.endbg = cv2.resize(s.endbg, (W, H), interpolation=cv2.INTER_CUBIC)
        s.end = end_layer(story)

    def scene(s, i, t):
        if i >= len(s.shots):
            f = s.endbg.copy()
            blend(f, s.end, 0, int(30 * (1 - out_expo(min(1, (t - s.cuts[-1]) / .7)))), ease((t - s.cuts[-1]) / .35))
            return f
        b = s.story["beats"][i]
        return s.shots[i].frame(max(0, t - b["_start"]), b["_dur"] + XF / FPS)

    def frame(s, n):
        t = n / FPS
        if t < min(.85, s.cuts[0] * .4):
            return s.cover
        i = sum(t >= c for c in s.cuts)
        f = s.scene(i, t)
        if i and t - s.cuts[i - 1] < XF / FPS:
            a = ease((t - s.cuts[i - 1]) * FPS / XF)
            f = cv2.addWeighted(s.scene(i - 1, t), 1 - a, f, a, 0)
        if i < len(s.shots):
            s.overlay(f, i, t)
        return cv2.addWeighted(f, 1, shades()[1][n // 2 % 6], .05, -6.4)

    def overlay(s, f, i, t):
        b, st = s.story["beats"][i], s.story
        src = st["sources"][b["evidence"]["source"]]
        if s.kind == "explore":
            tag = stamp_layer(st.get("place", st["domain"]), src["publisher"], "", PAPER)
        elif s.kind == "shop":
            tag = stamp_layer("AD" if st.get("paid") else "Shop", st["place"], "", MARK, s.lang)
        elif s.kind == "news":
            tag = stamp_layer("Reported", src["publisher"], src["date"], PAPER, s.lang) if src.get("outlet") else stamp_layer("Official", src["publisher"], src["date"], MARK, s.lang)
        else:
            tag = stamp_layer(st["domain"], src["publisher"], src["date"], MARK, s.lang)
        blend(f, tag, 0, 150)
        if i == 0:
            face = "serif" if s.kind == "explore" and s.lang == "en" else "head"
            lines = [l.upper() if s.lang == "en" and face == "head" else l for l in st["hook_lines"]]
            size = min(head_size(lines, s.lang, face), 190 if face == "serif" else 210)
            lh = int(size * (1.22 if s.lang == "en" else 1.5))
            y = 1400 - lh * len(lines)
            k = 0
            if not hasattr(s, "_hk"):
                lum = float(f[max(0, y):1400, 64:W - 64].mean())
                s._hk = round(.15 + .5 * min(1, max(0, (lum - 45) / 70)), 2)     # brighter picture, deeper shade
            f[:] = cv2.multiply(f, hook_shade(y - 40, s._hk), scale=1 / 255)
            for j, l in enumerate(lines):
                at = b["_words"][min(k, len(b["_words"]) - 1)][1]
                k += len(l.split())
                p = out_expo(min(1, max(0, (t - at + .08) / .55)))
                if p > 0:
                    blend(f, head_layer(l, size, j == len(lines) - 1 and face == "head", s.lang, face), 0, int(y + j * lh + 70 * (1 - p)), p)
        else:
            for c in s.chunks[i]:
                nxt = min([d[0][1] for d in s.chunks[i] if d[0][1] > c[0][1]], default=b["_start"] + b["_dur"] - .05)
                if c[0][1] <= t < nxt:
                    act = max([j for j, w in enumerate(c) if w[1] <= t], default=0) if s.kind != "explore" else -1     # calmer captions
                    L = caption_layer(tuple(w[0] for w in c), act, s.lang)
                    blend(f, L, 0, CAP_Y - L.shape[0] // 2, min(1, (t - c[0][1]) / .08 + .35))
                    break
        credit = s.shots[i].credit(t - b["_start"], b["_dur"] + XF / FPS) if b["shot"]["type"] == "montage" else b["shot"].get("credit")
        if credit:
            blend(f, credit_layer(credit), 0, 1490)


def render(story_path, out, progress=lambda p: None, stills=None):
    story_path, out = Path(story_path), Path(out)
    story = json.loads(story_path.read_text(encoding="utf-8"))
    film = Film(story, story_path.parent)
    n = int(film.total * FPS)
    if stills is not None:
        for t in stills:
            cv2.imwrite(str(out.parent / f"{out.stem}_{t:05.2f}.jpg"), film.frame(int(t * FPS)), [1, 90])
        return film
    work = out.with_suffix("")
    v, m, tmp = f"{work}.voice.wav", f"{work}.music.wav", f"{work}.part.mp4"
    V.save(v, film.audio)
    sf.write(m, sound.score(film.total, film.cuts, mood=film.kind), sound.SR)
    mix = ("[1:a]aresample=48000,highpass=f=75,acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=3,"
           "equalizer=f=3200:t=q:w=1.2:g=2,aformat=channel_layouts=stereo,asplit[v][k];"
           "[2:a]volume=0.55[m];[m][k]sidechaincompress=threshold=0.03:ratio=5:attack=20:release=450[d];"
           "[v][d]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[a]")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-i", v, "-i", m, "-filter_complex", mix, "-map", "0:v", "-map", "[a]",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                          "-movflags", "+faststart", "-t", f"{n / FPS:.3f}", tmp], stdin=subprocess.PIPE)
    for k in range(n):
        p.stdin.write(film.frame(k).tobytes())
        if k % 30 == 0:
            progress(k / n)
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed")
    Path(tmp).replace(out)
    for x in (v, m):
        Path(x).unlink()
    cv2.imwrite(str(out.with_suffix(".jpg")), film.cover, [1, 92])
    progress(1)
    return film

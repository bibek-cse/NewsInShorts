"""Vertical documentary renderer: real page captures, a highlighter, slow camera, captions."""
import json, os, re, subprocess
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
from . import ROOT, FONTS, voice as V, sound, footage

W, H, FPS = 1080, 1920, 30
INK, PAPER, MARK = (12, 13, 16), (244, 242, 236), (255, 214, 10)   # RGB
TINT = {"Space": (38, 62, 128), "AI": (104, 52, 122), "Science": (20, 104, 104), "Economy": (30, 104, 62), "India": (132, 72, 24),
        "Cybersecurity": (124, 34, 44), "Health": (22, 92, 122), "Shop": (128, 44, 84), "World": (96, 34, 40), "Technology": (24, 84, 140), "Defence": (62, 78, 44)}
XF, END = 9, 4.0       # pause between beats (a new idea), crossfade frames, source card seconds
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


def blend_rgba(base, layer, x, y):
    """Put an RGBA layer on an RGBA layer."""
    h, w = layer.shape[:2]
    a = layer[..., 3:4].astype(np.float32) / 255
    roi = base[y:y + h, x:x + w]
    roi[..., :3] = (roi[..., :3] * (1 - a) + layer[..., :3] * a + .5).astype(np.uint8)
    roi[..., 3:] = np.maximum(roi[..., 3:], layer[..., 3:])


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


def still_background(img):
    blurred = cv2.GaussianBlur(cover(img), (0, 0), W * .0025)
    return cv2.convertScaleAbs(blurred, alpha=.43)


class ImageShot:
    """Keep the complete photograph visible against its own full-frame copy."""
    def __init__(s, root, d):
        img = cv2.imread(str(root / d["file"]))
        if img is None:
            raise FileNotFoundError(root / d["file"])
        s.bg = still_background(img)
        scale = min((W - 48) / img.shape[1], 866 / img.shape[0])
        s.img = cv2.resize(img, None, fx=scale, fy=scale,
                           interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
        s.reverse = d.get("from", [0, 0, 1])[2] > d.get("to", [0, 0, 1.08])[2]

    def frame(s, t, dur):
        p = ease(t / dur)
        k = (1 + .08 * (1 - p if s.reverse else p)) / 1.08
        photo = cv2.resize(s.img, None, fx=k, fy=k)
        h, w = photo.shape[:2]
        f = s.bg.copy()
        x, y = (W - w) // 2, 736 - h // 2
        f[y:y+h, x:x+w] = photo
        return f


SOFT, DIM = 5, .25                   # behind the quote the source page is blurred, then darkened 75% with black


def page_strip(page):
    """The whole source page as a paper cut-out on a tall strip. A frame shows one window of it,
    moving from the top of the page to the bottom during the shot."""
    h, w = page.shape[:2]
    most = 3 * H                                       # longer pages would race past; the rest is mostly footer
    width = int(np.clip(most * w / h, 560, 940))
    cut = cv2.resize(page, (width, max(1, round(h * width / w))), interpolation=cv2.INTER_AREA if w > width else cv2.INTER_CUBIC)[:most]
    ch, top = cut.shape[0], 150
    strip = np.full((max(H, ch + 2 * top), W, 3), INK[::-1], np.uint8)
    x, y = (W - width) // 2, top if ch + 2 * top > H else (H - ch) // 2
    shade = np.zeros(strip.shape[:2], np.uint8)
    cv2.rectangle(shade, (x - 4, y + 16), (x + width + 4, y + ch + 22), 255, -1)
    shade = cv2.GaussianBlur(shade, (0, 0), 24)[..., None] / 255
    strip = (strip * (1 - .7 * shade)).astype(np.uint8)
    strip[y:y + ch, x:x + width] = cut
    h2, w2 = strip.shape[0] // 2, strip.shape[1] // 2           # blur at half size: same look, a quarter of the work
    small = cv2.GaussianBlur(cv2.resize(strip, (w2, h2), interpolation=cv2.INTER_AREA), (0, 0), SOFT / 2)
    soft = cv2.resize(small, (strip.shape[1], strip.shape[0]), interpolation=cv2.INTER_LINEAR)
    return cv2.convertScaleAbs(soft, alpha=DIM)


def strip_window(strip, p):
    y = round(ease(p) * (strip.shape[0] - H))
    return strip[y:y + H]


def source_backdrop(page):
    """The top of the whole-page cut-out, for shots that do not move."""
    return strip_window(page_strip(page), 0).copy()


def backdrop(root, d, page):
    img = cv2.imread(str(root / d["bg"])) if d.get("bg") else None
    if img is not None:
        return cv2.convertScaleAbs(cover(img), alpha=.67)
    if page is not None:
        return source_backdrop(page)
    else:                                         # no licensed picture: a lit wall in the topic's colour
        y, x = np.mgrid[0:H:8, 0:W:8].astype(np.float32)
        glow = np.exp(-(((x / W - (.3 if d.get("tilt", 1) > 0 else .7)) / .62) ** 2 + ((y / H - .36) / .34) ** 2))[..., None]
        bg = cv2.resize((glow * np.float32(TINT.get(d.get("domain"), (70, 90, 120))[::-1]) * 1.35 + 12).clip(0, 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_CUBIC)
    small = cv2.GaussianBlur(cv2.resize(bg, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 9)
    bg = cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)
    return cv2.multiply(cv2.convertScaleAbs(bg, alpha=.42 if d.get("bg") else .8), shades()[0], scale=1 / 255)


def margin_note(quote):
    """Use a literal, compact excerpt. Never generate a new factual claim."""
    for pattern in (r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2}, \d{4}\b",
                    r"\b(?:over |under |about |up to )?\d[\d,.]*[ -](?:million|billion|gigapixel|km|minutes|days|hours|years|satellites)\b",
                    r"\b[A-Z]{2,8}(?:-\d+)?\b"):
        found = re.search(pattern, quote)
        if found and len(found[0]) <= 24:
            return found[0]
    return "Key passage"


@lru_cache(64)
def pen_label(text):
    face = ImageFont.truetype(str(ROOT / "Caveat.ttf"), 74)
    width = int(face.getlength(text)) + 48
    img = Image.new("RGBA", (width, 108))
    dr = ImageDraw.Draw(img)
    dr.rounded_rectangle((0, 0, width-1, 107), 15, fill=(11, 16, 26, 234))
    dr.text((24, 50), text, anchor="lm", font=face, fill=(255, 231, 127))
    return np.array(img)


def ink_phase(p):
    # Hold long enough for the viewer to read before pulling back.
    return ease(p / .24) * ease((1 - p) / .16), min(1., max(0., (p - .14) / .60))


def readable_rows(row):
    """Split wide text only inside a clear run of paper, never through a glyph."""
    h, w = row.shape[:2]
    if w > h*21:
        gray = cv2.cvtColor(row, cv2.COLOR_BGR2GRAY)
        clear = np.max(np.abs(gray.astype(float)-np.median(gray)), axis=0) < 42
        gaps = np.flatnonzero(np.diff(np.r_[False,clear,False])).reshape(-1,2)
        cuts = [(b-a,(a+b)//2) for a,b in gaps if b-a>=h*.19 and w*.32<(a+b)/2<w*.68]
        if cuts:
            _,cut = max(cuts,key=lambda pair: pair[0]-.016*abs(pair[1]-w/2))
            return readable_rows(row[:,:cut])+readable_rows(row[:,cut:])
    return [row]


def quote_cutout(page, rects, x0=0, y0=0):
    """Lift only the captured line pixels, in source order, onto a small paper mat."""
    strips = []
    for x, y, w, h in rects:
        if min(w,h) <= 0:
            continue
        x, y = x-x0, y-y0
        left, top = max(0,x-2), max(0,y-2)
        right, bottom = min(page.shape[1],x+w+2), min(page.shape[0],y+h+2)
        if right>left and bottom>top:
            strips.extend(readable_rows(page[top:bottom,left:right]))
    if not strips:
        return page, []
    gap = max(4, round(np.median([r.shape[0] for r in strips])*.32))
    pad = gap*2
    width = max(r.shape[1] for r in strips)+pad*2
    height = sum(r.shape[0] for r in strips)+gap*(len(strips)-1)+pad*2
    paper = np.full((height,width,3), np.median(strips[0],axis=(0,1)), np.uint8)
    y, boxes = pad, []
    for row in strips:
        h,w = row.shape[:2]
        paper[y:y+h,pad:pad+w] = row
        boxes.append((pad,y,w,h))
        y += h+gap
    return paper, boxes


class PageShot:
    """A real capture laid on a dark desk. Keep source type intact and annotations in a separate layer."""
    PAD = 70

    def __init__(s, root, d):
        page = cv2.imread(str(root / d["file"]))
        if page is None:
            raise FileNotFoundError(root / d["file"])
        original = page
        x0, y0, x1, y1 = d.get("crop") or (0, 0, page.shape[1], page.shape[0])
        page = page[y0:y1, x0:x1]
        page, boxes = quote_cutout(page, d.get("highlights", []), x0, y0)
        pad = 0 if boxes else d.get("margin", 0)
        if pad:
            page = cv2.copyMakeBorder(page, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=[int(c) for c in page[2, 2]])
        s.push = min(.08, max(0, d.get("push", .08)))
        # Fit the largest frame first, then animate up to it.
        max_w, max_h = (820, 460) if boxes else (850, 620)
        s.card_w = min(max_w, d.get("width", max_w), page.shape[1]*1.45,
                       min(max_h,d.get("max_h",max_h))*page.shape[1]/page.shape[0])
        k = max(1., s.card_w/page.shape[1])
        s.page = cv2.resize(page, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        s.rects = [[round(x*k),round(y*k),round(w*k),round(h*k)] for x,y,w,h in boxes]
        s.note = pen_label(margin_note(d.get("quote", ""))) if s.rects else None
        s.cy = d.get("y", 760)
        ph, pw = s.page.shape[:2]
        mask = np.zeros((ph + 2 * s.PAD, pw + 2 * s.PAD), np.uint8)
        cv2.rectangle(mask, (s.PAD, s.PAD + 18), (s.PAD + pw, s.PAD + ph + 18), 255, -1)
        s.shadow = cv2.GaussianBlur(mask, (0, 0), 26)
        photo = cv2.imread(str(root / d["bg"])) if d.get("bg") else None
        s.bg_credit = d.get("bg_credit") if photo is not None else None
        whole = cv2.imread(str(root / d["full"])) if d.get("full") and photo is None else None
        s.strip = page_strip(whole if whole is not None else original) if photo is None else None
        s.bg = cv2.convertScaleAbs(cover(photo), alpha=.67) if photo is not None else strip_window(s.strip, 0).copy()

    def frame(s, t, dur, background=None):
        page = s.page
        ph, pw = page.shape[:2]
        p = min(1., max(0., t / max(dur, .001)))
        lens, sweep = ink_phase(p)
        tip = None
        if s.rects:
            scale = s.card_w/pw * (.95+.05*lens)
            tx,ty = (W-pw*scale)/2, 820-ph*scale/2
            M = np.float64([[scale,0,tx],[0,scale,ty],[0,0,1]])
            done = sum(r[2] for r in s.rects) * sweep
            page = cv2.convertScaleAbs(page, alpha=1-.14*lens)
            for x,y,w,h in s.rects:
                a,b = max(x,0),max(y,0)
                u,v = min(pw,x+int(min(w,done))),min(ph,y+h)
                if u>a and v>b:
                    page[b:v,a:u] = cv2.multiply(s.page[b:v,a:u], (91.,222.,255.,0), scale=1/255)
                    tip = (int(tx+scale*u), int(ty+scale*(v+b)/2))
                done -= w
                if done <= 0:
                    break
        else:
            zoom = (1 + s.push * ease(p)) / (1 + s.push)
            w, h = s.card_w * zoom, s.card_w * zoom * ph / pw
            cy = np.clip(s.cy, 296 + h / 2, 1180 - h / 2)
            M = np.float64([[w / pw, 0, (W - w) / 2], [0, h / ph, cy - h / 2], [0, 0, 1]])
        off = np.float32([[1, 0, -s.PAD], [0, 1, -s.PAD], [0, 0, 1]])
        if background is not None:
            f = cv2.convertScaleAbs(background, alpha=.74)
        else:
            f = strip_window(s.strip, p).copy() if s.strip is not None else s.bg.copy()
        sh = cv2.warpPerspective(s.shadow, M @ off, (W, H), flags=cv2.INTER_LINEAR)
        f = cv2.multiply(f, cv2.merge([255 - cv2.convertScaleAbs(sh, alpha=.75)] * 3), scale=1 / 255)
        if s.rects:
            roi = f[452:1148, 26:W-26]
            M[:2,2] -= (26,452)
            cv2.warpPerspective(page, M, (roi.shape[1],roi.shape[0]), dst=roi,
                                flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
            if tip and sweep < 1:
                x,y = tip
                cv2.line(f,(x,y+9),(x+7,y-9),(29,54,89),13,cv2.LINE_AA)
                cv2.line(f,(x,y+9),(x+7,y-9),(36,211,255),8,cv2.LINE_AA)
            # Write the note in the margin and finish it with a freehand stroke.
            width = s.note.shape[1]
            reveal = int(width*ease((p-.25)/.37))
            if reveal:
                blend(f, s.note[:,:reveal], 65, 316)
            n = int(75*ease((p-.62)/.19))
            if n > 1:
                path = [(80+int((width-26)*i/74), int(428-7*np.sin(i*.042)+2*np.sin(i*.13))) for i in range(n)]
                cv2.polylines(f, [np.int32(path)], False, (66,76,255), 6, cv2.LINE_AA)
        else:
            cv2.warpPerspective(page, M, (W, H), dst=f, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
        return f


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
        first = cv2.imread(str(root / d["cards"][0]["file"])) if d["cards"] else None
        s.bg = backdrop(root, d, first)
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


RED = (245, 52, 52)
LOOK = dict(caption=0, title=0)
ACCENTS = [(245, 52, 52), (255, 168, 0), (0, 186, 168), (46, 140, 255), (232, 64, 140)]
WHY = {"en": "WHY IT MATTERS", "hi": "यह क्यों अहम है", "bn": "কেন গুরুত্বপূর্ণ"}


def story_seed(story):
    import hashlib
    key = story.get("pair") or re.sub(r"-(hi|bn)$", "", str(story.get("id") or story.get("hook", "")))
    return int.from_bytes(hashlib.blake2s(key.encode(), digest_size=4).digest(), "big")


def set_look(story):
    """Every story gets its own accent colour, caption style, title card and caption height, kept across its
    languages, so the channel does not look stamped from one template."""
    global RED, CAP_Y
    n = story_seed(story)
    RED = ACCENTS[n % 5]
    CAP_Y = (1330, 1250, 1290)[n // 5 % 3]
    LOOK.update(caption=n // 15 % 3, title=n // 45 % 3)
    for f in (caption_layer, title_layers, why_layer):
        getattr(f, "cache_clear", lambda: None)()
    return n


def dark_on(rgb):
    return .299 * rgb[0] + .587 * rgb[1] + .114 * rgb[2] > 150


def fit_copy(text, kind, lang, width, max_lines, size):
    """Wrap complete words using shaped glyph widths, including Indic scripts."""
    for pt in range(size, 14, -2):
        face = font(kind, pt, lang)
        lines = []
        for word in text.split():
            if lines and face.getlength(lines[-1] + " " + word) <= width:
                lines[-1] += " " + word
            else:
                lines.append(word)
        if len(lines) <= max_lines and all(face.getlength(line) <= width for line in lines):
            return face, lines
    return face, lines


@lru_cache(40)
def caption_layer(text, lang, focus=""):
    face, lines = fit_copy(text, "cap", lang, 766, 2, 64)
    step = int(face.size * 1.42)
    h = step * len(lines) + 48

    style = LOOK["caption"]

    def draw(dr):
        box, ink = (PAPER + (240,), INK) if style == 1 else (INK + (234,), PAPER)
        dr.rectangle((48, 0, 898, h), fill=box)
        if style == 2:
            dr.rectangle((48, h - 9, 898, h), fill=RED)            # an underline in place of the side bar
        else:
            dr.rectangle((48, 0, 57, h), fill=RED)
        for j, line in enumerate(lines):
            y = 24 + step * j
            dr.text((88, y), line, font=face, fill=ink, anchor="lt")
            if focus and focus in line:
                left = 88 + int(face.getlength(line.split(focus, 1)[0]))
                dr.rectangle((left, y+step-6, left+int(face.getlength(focus)), y+step-1),
                             fill=INK if style == 1 else MARK)
    return text_layer(draw, W, h, shadow=False)


@lru_cache(4)
def why_layer(lang):
    """A small tag over the closing line of news and tech stories, marking the original context."""
    face = font("cap", 34, lang)
    label = WHY.get(lang, WHY["en"])
    w = int(face.getlength(label)) + 44

    def draw(dr):
        dr.rectangle((48, 0, 48 + w, 58), fill=RED)
        dr.text((70, 29), label, font=face, fill=INK if dark_on(RED) else PAPER, anchor="lm")
    return text_layer(draw, W, 58, shadow=False)


def source_strip(story, beat, index):
    src = story["sources"][beat["evidence"]["source"]]
    role = "AD" if story.get("paid") else "Reported" if src.get("outlet") else story["domain"]
    source = "   /   ".join(filter(None, [src["publisher"], src.get("date")]))
    face, lines = fit_copy(source, "label", "en", 808, 1, 34)

    def draw(dr):
        dr.rectangle((48, 0, 898, 128), fill=INK + (228,))
        dr.rectangle((48, 0, 57, 128), fill=RED)
        dr.text((80, 16), "NEWS IN SHORTS", font=font("cap", 31), fill=PAPER)
        dr.text((870, 16), f"{role.upper()}    {index+1:02}/{len(story['beats']):02}",
                font=font("label", 30), fill=PAPER, anchor="ra")
        dr.text((80, 70), " ".join(lines), font=face, fill=(212, 218, 226))
    return text_layer(draw, W, 128, shadow=False)


@lru_cache(8)
def logo_layer(size, alpha=255):
    """The app logo with rounded corners, as an RGBA layer."""
    im = Image.open(Path(__file__).resolve().parent.parent / "assets" / "logo.png").convert("RGB").resize((size, size), Image.LANCZOS)
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), size * 4 // 5, fill=alpha)
    im.putalpha(m.resize((size, size), Image.LANCZOS))
    return np.array(im)


@lru_cache(64)
def credit_layer(text):
    f = font("text", 28)
    return text_layer(lambda dr: dr.text((W / 2, 10), text, font=f, fill=PAPER + (200,), anchor="ma"), W, 60)


def end_layer(story):
    def draw(dr):
        lang = story.get("lang", "en")
        title = {"hi": "मूल स्रोत", "bn": "মূল সূত্র"}.get(lang, "Sources")
        dr.rectangle((0, 0, W, H), fill=INK + (175,))
        dr.text((140, 266), "NEWS IN SHORTS", font=font("cap", 43), fill=PAPER)
        dr.text((64, 380), title, font=font("cap", 98, lang), fill=PAPER)
        dr.text((124, 1520), f"Voice by {story.get('narrator') or V.narrator(lang)}", font=font("text", 37), fill=PAPER)
        dr.text((64, 1574), "Original explainers. Sources on screen.", font=font("text", 38), fill=PAPER)
        dr.text((64, 1630), "Subscribe to News In Shorts", font=font("cap", 40), fill=(255, 141, 130))
        if m := story.get("music"):
            dr.text((64, 1700), f"Music: {m['title']}, {m['artist'].split(' (')[0]} ({m['licence']})", font=font("text", 27), fill=(170, 175, 188))
        cited = list(dict.fromkeys(b["evidence"]["source"] for b in story["beats"]))
        order = cited + [i for i in range(len(story["sources"])) if i not in cited]
        for j, idx in enumerate(order[:4]):
            src = story["sources"][idx]
            y = 560 + j * 236
            dr.line((64, y, 895, y), fill=(129, 134, 145), width=2)
            label = "   /   ".join(filter(None, [src["publisher"], src.get("date")]))
            f, _ = fit_copy(label, "label", "en", 830, 1, 36)
            dr.text((64, y + 18), label, font=f, fill=(255, 141, 130))
            title = src["title"]
            f, lines = fit_copy(title, "text", "en", 822, 2, 41)
            for k, line in enumerate(lines):
                dr.text((64, y + 71 + k * 49), line, font=f, fill=PAPER)
            host = src["url"].split("/")[2].removeprefix("www.")
            dr.text((64, y + 175), host, font=font("text", 30), fill=(195, 201, 214))
    layer = text_layer(draw, W, H, shadow=False)
    blend_rgba(layer, logo_layer(60), 64, 256)                       # logo beside the name
    blend_rgba(layer, logo_layer(46), 64, 1517)                      # logo beside the voice credit
    return layer



def plan(story):
    """Voice every beat and lay the timeline out."""
    from . import ownvoice
    t, audio, cuts = 0.12, [np.zeros(int(.12 * V.SR), np.float32)], []
    count, speed = len(story["beats"]), story.get("speed", 1.0)
    own = ownvoice.cast(story, [speed * V.beat_timing(i, count)[0] for i in range(count)])      # the lines the owner reads, if any
    diya = {i: V.narrate(b["text"], story["voice"], speed * V.beat_timing(i, count)[0], gap=.42) for i, b in enumerate(story["beats"]) if i not in own}
    usual = np.median([ownvoice.level(a) for a, _ in diya.values()]) if diya else 0
    story["narrator"] = ownvoice.credit(own, count)
    for i, b in enumerate(story["beats"]):
        pace, hold = V.beat_timing(i, count)
        a, words = own.get(i) or diya[i]
        if i in own and usual and ownvoice.level(a):          # both presenters equally loud
            a = np.clip(a * usual / ownvoice.level(a), -1, 1).astype(np.float32)
        g = V.pause(b["text"], hold, story["beats"][i + 1]["text"] if i + 1 < len(story["beats"]) else "")
        b["_start"], b["_dur"] = (0 if i == 0 else t), len(a) / V.SR + g + (t if i == 0 else 0)
        b["_words"] = [(w, t + s, t + e) for w, s, e in words]
        if i:
            cuts.append(t)
        audio += [a, np.zeros(int(g * V.SR), np.float32)]
        t += len(a) / V.SR + g
    cuts.append(t)
    audio.append(np.zeros(int(END * V.SR), np.float32))
    return np.concatenate(audio), cuts, t + END


def title_layers(story):
    """The poster and first shot share a full-bleed editorial title."""
    lang = story.get("lang", "en")
    from .discovery import candidates
    hook = story["hook"]
    if story.get("sources") and story["sources"][0].get("publisher"):
        options = candidates(dict(story, lang=lang, text=" ".join(b["text"] for b in story["beats"])))
        if len(options[2]) <= 58 and not options[2].endswith(hook):
            hook = options[2]
    face, lines = fit_copy(hook, "cap", lang, 752, 4, 104)
    canvas = Image.new("RGBA", (W,H))
    ramp = np.interp(np.arange(H), [0, 570, 1010, 1410, H], [70, 0, 170, 245, 255])
    mask = np.repeat((255 - ramp).astype("uint8")[:, None], W, axis=1)
    dr = ImageDraw.Draw(canvas)
    step = int(face.size * (1.16 if lang == "en" else 1.45))
    y = 1330 - step * len(lines)
    width = int(max(face.getlength(line) for line in lines)) + 66
    card, ink, back = [(PAPER, INK, RED), (INK, PAPER, RED), (RED, INK if dark_on(RED) else PAPER, PAPER)][LOOK["title"]]
    dr.rectangle((50, y - 10, width + 50, 1372), fill=back)
    dr.rectangle((68, y - 30, width + 68, 1352), fill=card)
    for j, line in enumerate(lines):
        dr.text((98, y + j * step), line, font=face, fill=ink, anchor="lt")
    return cv2.merge([mask] * 3), np.asarray(canvas)[y-60:1440], y-60


def headline_cover(story, scene, layers=None):
    mask, ink, y = layers or title_layers(story)
    f = cv2.multiply(scene, mask, scale=1 / 255)
    blend(f, ink, 0, y)
    blend(f, source_strip(story, story["beats"][0], 0), 0, 144)
    return f


class Film:
    def __init__(s, story, root, timed_audio=None):
        s.story, s.root, s.lang = story, Path(root), story.get("lang", "en")
        s.seed = set_look(story)
        try:
            s.audio, s.cuts, s.total = timed_audio if timed_audio is not None else plan(story)
        except Exception:
            if not story["voice"].endswith("Neural") or os.environ.get("NIS_ONLINE_SPEECH") != "1":
                raise
            # Rebuild every beat so the speaker never changes halfway through a story.
            print("Online narration unavailable. Rebuilding the complete track offline.")
            story["voice"] = V.offline(story["voice"])
            s.audio, s.cuts, s.total = plan(story)
        s.kind = story.get("template", "tech")
        s.shots = [dict(image=ImageShot, montage=Montage, wall=Wall, page=PageShot, spec=Spec, price=Price)[b["shot"]["type"]](s.root, dict(b["shot"], domain=story["domain"], lang=s.lang, quote=b.get("evidence", {}).get("quote", ""))) for b in story["beats"]]
        s.title = title_layers(story)
        s.clip, s.clip_label = footage.open_clip(story, s.root)
        s.cover = s.scene(0, 0)
        if s.clip and s.clip.frame is not None:
            blend(s.cover, credit_layer(s.clip_label), 0, 1440)
        s.strips = [source_strip(story, b, i) for i, b in enumerate(story["beats"])]
        s.chunks = [chunk(b["_words"], max_words=8, max_chars=42) for b in story["beats"]]
        last = s.shots[-1]
        s.endbg = cv2.convertScaleAbs(cv2.GaussianBlur(cv2.resize(last.frame(.1, 1), (W // 4, H // 4)), (0, 0), 12), alpha=.35)
        s.endbg = cv2.resize(s.endbg, (W, H), interpolation=cv2.INTER_CUBIC)
        s.end = end_layer(story)

    def scene(s, i, t):
        if i >= len(s.shots):
            f = s.endbg.copy()
            blend(f, s.end, 0, int(30 * (1 - out_expo(min(1, (t - s.cuts[-1]) / .7)))), ease((t - s.cuts[-1]) / .35))
            return f
        beat = s.story["beats"][i]
        elapsed = max(0, t - beat["_start"])
        dur = beat["_dur"] + XF / FPS
        shot = s.shots[i]
        if isinstance(shot, PageShot) and shot.rects and beat.get("_words"):
            # Drive the sweep by the spoken interval, excluding the following silence.
            first, last = beat["_words"][0][1], beat["_words"][-1][2]
            elapsed, dur = max(0., t - first), max(.1, last - first)
        # Reserve the first part for a moving opener and the next for evidence.
        # Keep original photos and montages visible on their own beats.
        raw = s.clip.read(t) if s.clip and (not i or isinstance(shot, PageShot)) else None
        if raw is not None:
            moving = cover(raw)
            if not i:
                return headline_cover(s.story, moving, s.title)
            return shot.frame(elapsed, dur, background=moving)
        frame = shot.frame(elapsed, dur)
        return frame if i else headline_cover(s.story, frame, s.title)

    def frame(s, n):
        t = n / FPS
        i = sum(t >= c for c in s.cuts)
        f = s.scene(i, t)
        if i and t - s.cuts[i - 1] < XF / FPS:
            a = ease((t - s.cuts[i - 1]) * FPS / XF)
            f = cv2.addWeighted(s.scene(i - 1, t), 1 - a, f, a, 0)
        if i < len(s.shots):
            s.overlay(f, i, t)
            blend(f, logo_layer(104), W - 48 - 104, 156, .92)         # the logo, in every frame but the end card
        return cv2.addWeighted(f, 1, shades()[1][n // 2 % 6], .05, -6.4)

    def overlay(s, f, i, t):
        b = s.story["beats"][i]
        if i:
            blend(f, s.strips[i], 0, 144)
        count = len(s.shots)
        progress = min(1, max(0, (t - b["_start"]) / b["_dur"]))
        for j in range(count):
            x = 48 + 850 * j // count
            right = 48 + 850 * (j + 1) // count - 5
            cv2.rectangle(f, (x, 272), (right, 278), (82, 81, 80), -1)
            if j <= i:
                edge = right if j < i else x + round((right - x) * progress)
                cv2.rectangle(f, (x, 272), (edge, 278), RED[::-1], -1)
        if i:
            for c in reversed(s.chunks[i]):
                if t >= c[0][1]:
                    focus = next((w[0] for w in reversed(c) if t >= w[1]), "")
                    layer = caption_layer(" ".join(w[0] for w in c), s.lang, focus)
                    blend(f, layer, 0, CAP_Y - layer.shape[0] // 2)
                    if i == count - 1 and count >= 3 and s.story.get("template") in ("tech", "news", "investigate"):
                        blend(f, why_layer(s.lang), 0, CAP_Y - layer.shape[0] // 2 - 72)
                    break
        credit = s.shots[i].credit(t - b["_start"], b["_dur"] + XF / FPS) if b["shot"]["type"] == "montage" else b["shot"].get("credit")
        if isinstance(s.shots[i], PageShot) and s.shots[i].bg_credit:
            credit = s.shots[i].bg_credit
        if s.clip and (not i or isinstance(s.shots[i], PageShot)) and s.clip.frame is not None and t * s.clip.fps < s.clip.length:
            credit = s.clip_label
        if credit:
            blend(f, credit_layer(credit), 0, 1460)


MIX = ("[1:a]aresample=48000,highpass=f=75,acompressor=threshold=-20dB:ratio=2:attack=18:release=150:makeup=2,"
       "equalizer=f=3200:t=q:w=1.2:g=0.8,aformat=channel_layouts=stereo,asplit[v][k];"
       "[2:a]volume=0.28,highpass=f=65,lowpass=f=5500[m];[m][k]sidechaincompress=threshold=0.025:ratio=4:attack=12:release=520[d];"
       "[v][d]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[a]")


def render(story_path, out, progress=lambda p: None, stills=None):
    story_path, out = Path(story_path), Path(out)
    story = json.loads(story_path.read_text(encoding="utf-8"))
    if story.get("domain") in ("AI", "World", "Trending"):
        if os.environ.get("NIS_STYLE") == "classic" and story.get("domain") == "AI":
            from .reel import Reel
            film = Reel(story, story_path.parent)
        elif os.environ.get("NIS_STYLE") == "split":
            from .modern import Modern          # split screen, big word-by-word captions, fast punch-in cuts
            film = Modern(story, story_path.parent)
        else:
            from .documentary import Documentary      # full-screen topic footage with the narration typed over it
            film = Documentary(story, story_path.parent)
    else:
        film = Film(story, story_path.parent)
    if story.get("narrator"):                 # the feed and the descriptions name who really read it
        path = json.loads(story_path.read_text(encoding="utf-8"))
        story_path.write_text(json.dumps(dict(path, narrator=story["narrator"]), indent=1, ensure_ascii=False), encoding="utf-8")
    n = int(film.total * FPS)
    if stills is not None:
        for t in stills:
            cv2.imwrite(str(out.parent / f"{out.stem}_{t:05.2f}.jpg"), film.frame(int(t * FPS)), [1, 90])
        return film
    work = out.with_suffix("")
    v, m, tmp = f"{work}.voice.wav", f"{work}.music.wav", f"{work}.part.mp4"
    V.save(v, film.audio)
    try:
        from . import music as M
        music = M.bed(story["music"], film.total) if story.get("music") else None
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        print("Track not used:", type(exc).__name__); music = None
    if music is None:
        music = sound.score(film.total, film.cuts, seed=film.seed, mood=film.kind)
    if getattr(film, "cues", None):                 # whooshes on cuts and pops on captions (cinematic-skill)
        from .cinema import track
        fx = track(film.cues, film.total, film.seed)
        fx = np.pad(fx, (0, max(0, len(music) - len(fx))))[:len(music)]
        music = music + (fx[:, None] if music.ndim == 2 else fx) / .28      # the music bus is turned down to .28 in the mix
    sf.write(m, music, sound.SR)
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-i", v, "-i", m, "-filter_complex", MIX, "-map", "0:v", "-map", "[a]",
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

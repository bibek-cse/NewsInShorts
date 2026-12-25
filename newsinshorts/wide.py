"""The 16:9 look of the weekly video: words on the left, moving footage or the source page on the right.

Everything is timed by the presenter's own recording. Each card of the script appears when he opens it."""
import json
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw
from . import render as R, sound, voice as V
from .documentary import Moving, Post, Still, subscribe
from .modern import ACCENT

W, H, FPS = 1920, 1080, 30
LEFT, TEXT = 104, 880                                   # the text column
PX, PY, PW, PH = 1180, 118, 636, 820                    # the picture panel
CARD = 760                                              # width of a source card; it lies over the panel
INK, PAPER, RED, GOLD = (13, 14, 20), (250, 250, 252), (230, 33, 41), (255, 214, 10)
TONE = {"case": (255, 176, 32), "lesson": (64, 208, 160), "news": (139, 108, 246), "open": (230, 33, 41), "close": (230, 33, 41)}
FADE = .3


def tone(sid):
    return TONE.get(sid.split("-")[0], ACCENT["AI"])


def layer(draw, w, h, shadow=False):
    return R.text_layer(draw, w, h, shadow=shadow)


@lru_cache(1)
def panel_mask():
    m = Image.new("L", (PW * 2, PH * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, PW * 2 - 1, PH * 2 - 1), 72, fill=255)
    return cv2.merge([np.array(m.resize((PW, PH), Image.LANCZOS))] * 3).astype(np.float32) / 255


@lru_cache(8)
def ground(colour):
    """A dark studio wall with a soft light in the colour of the part."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    glow = np.exp(-(((x - 1500) / 900) ** 2 + ((y - 300) / 620) ** 2)) * .20 + np.exp(-(((x - 100) / 700) ** 2 + ((y - 1080) / 420) ** 2)) * .10
    base = np.array(INK[::-1], np.float32)
    f = base + glow[..., None] * np.array(colour[::-1], np.float32)
    grid = ((x.astype(int) % 60 == 0) | (y.astype(int) % 60 == 0)).astype(np.float32) * 5
    noise = np.random.default_rng(4).normal(0, .8, (H, W, 1)).astype(np.float32)       # keeps the gradient smooth after encoding
    return np.clip(f + grid[..., None] + noise, 0, 255).astype(np.uint8)


def copy_layer(text, size, rows, colour=PAPER, kind="cap", width=TEXT, lead=1.22):
    face, lines = R.fit_copy(text, kind, "en", width, rows, size)
    step = int(face.size * lead)
    return layer(lambda d: [d.text((6, 6 + i * step), x, font=face, fill=colour) for i, x in enumerate(lines)], width + 24, step * len(lines) + 24)


def chip(text, colour, size=30):
    f = R.font("cap", size)
    w = int(f.getlength(text)) + 40
    def go(d):
        d.rounded_rectangle((0, 0, w - 1, size + 25), 12, fill=colour)
        d.text((w / 2, (size + 26) / 2), text, font=f, anchor="mm", fill=INK if sum(colour) > 380 else PAPER)
    return layer(go, w, size + 26)


def quote_card(path, boxes):
    """The sentence in the source that proves the line, cut from the photographed page and marked in yellow."""
    img = cv2.imread(str(path))
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    if y1 - y0 > 900:
        raise ValueError("quote too long to show")
    for x, y, w, h in boxes:
        roi = img[max(0, y):y + h, max(0, x):x + w]
        roi[:] = np.minimum(roi, np.array([96, 228, 255], np.uint8)) if roi.mean() > 110 else roi
    if x0 >= img.shape[1] or y0 >= img.shape[0] or x1 <= 0 or y1 <= 0:
        raise ValueError("the sentence is not on the photograph")
    pad, air = 34, 10                                     # wide at the sides, tight above and below, so no half lines show
    return img[max(0, y0 - air):y1 + air, max(0, x0 - pad):min(img.shape[1], x1 + pad)].copy()


def pop(f, art, x, y, t, dy=26, dur=.45, alpha=1.):
    p = R.out_expo(min(1., max(0., t / dur)))
    if p > 0:
        R.blend(f, art, x, round(y + dy * (1 - p)), min(1., p * 1.2) * alpha)


class Part:
    """One section with its pictures, cards and text, laid out once."""
    def __init__(s, sec, folder, k):
        s.sec, s.colour, s.k = sec, tone(sec["id"]), k
        root = folder / sec["story"] if sec.get("story") and re.fullmatch(r"weekly-[a-z0-9-]+", sec["story"]) else None
        story = json.loads((root / "story.json").read_text(encoding="utf-8")) if root and (root / "story.json").is_file() else {}
        s.shots, s.credits = [], []
        for c in story.get("broll") or []:
            if re.fullmatch(r"broll\d+\.(?:mp4|jpg)", c["file"]) and (root / c["file"]).is_file():
                shot = Moving(root / c["file"]) if c["file"].endswith("mp4") else Still(root / c["file"])
                credit = c.get("credit", "").removeprefix("Stock footage: ")
                s.shots.append((shot, credit, c.get("beat", 0)))
                if c.get("url"):
                    s.credits.append(f"{credit} {c['url']}")
        s.head = copy_layer(sec["title"].rstrip("."), 58, 2, PAPER)
        s.chip = chip(sec["chip"], s.colour)
        s.cards = {}
        for i, c in enumerate(sec["cards"]):
            try:
                art = s._source(c, sec, story, root)
            except (cv2.error, ValueError, KeyError, FileNotFoundError, IndexError, TypeError, AttributeError) as exc:
                print("Source card skipped:", type(exc).__name__, str(exc)[:80])
                art = None
            if art is not None:
                s.cards[i] = art
        s.lines = [s._line(c, sec) for c in sec["cards"]]
        s.stamp = chip(sec["verdict"], RED, 44) if sec.get("verdict") else None
        s.points = [copy_layer(p, 46, 2, PAPER, "label", TEXT - 80) for p in sec.get("points") or []]
        s.list = [copy_layer(p, 42, 2, PAPER, "label", TEXT - 90) for p in sec.get("list") or []]

    def _source(s, c, sec, story, root):
        """A card that shows where the words come from: the headline first, then the marked sentence."""
        if not root:
            return None
        src = c.get("source") or sec.get("source")
        if not src:
            return None
        meta = dict(publisher=src["publisher"], date=src.get("date", ""), domain="World" if sec["id"].startswith("case") else "AI", host=src["url"].split("/")[2].removeprefix("www."))
        if "item" in c:
            file = (story.get("cards") or {}).get(str(c["item"]))
        elif c.get("beat") == 0:
            file = (story.get("posts") or [{}])[0].get("file")
        elif "beat" in c:
            shot = (story["beats"][c["beat"]] or {}).get("shot") or {}
            if not shot.get("highlights"):
                return None
            file = shot["file"]
            cut = quote_card(root / file, shot["highlights"])
            tmp = root / f"cut_{c['beat']}.png"
            cv2.imwrite(str(tmp), cut)
            return Post(root, dict(meta, file=tmp.name, picture=True)).art
        else:
            return None
        return Post(root, dict(meta, file=file)).art if file else None

    def _line(s, c, sec):
        if "ask" in c:
            return copy_layer(c["ask"], 66, 5, PAPER)
        if sec["id"] in ("open", "lesson"):
            return copy_layer(c["say"], 44, 3, (206, 210, 222), "label")
        return copy_layer(c.get("line") or c["say"], 60, 6, PAPER)


def equaliser(level, colour):
    """Five bars that move with the presenter's voice."""
    im = np.zeros((44, 74, 4), np.uint8)
    for i, k in enumerate((.55, .9, 1., .8, .5)):
        h = int(6 + 36 * min(1., level * k))
        cv2.rectangle(im, (i * 15, 22 - h // 2), (i * 15 + 8, 22 + h // 2), (*colour, 255), -1)
    return im


class Show:
    def __init__(s, pack, secs, voice, total, folder):
        s.pack, s.secs, s.total = pack, secs, total + 5.
        s.parts = [Part(x, folder, k) for k, x in enumerate(secs)]
        spare = [x for p in s.parts for x in p.shots]
        for i, p in enumerate(s.parts):                     # the opening and the end borrow pictures from the cases
            if not p.shots:
                p.shots = spare[i::3][:3] or spare[:3]
        n = V.SR // FPS
        level = np.sqrt((voice[: len(voice) // n * n].reshape(-1, n) ** 2).mean(1))
        s.level = np.convolve(level / max(1e-4, np.percentile(level, 96)), [.25, .5, .25], "same")
        who = pack["presenter"]
        s.name = layer(lambda d: (d.text((0, 0), who["name"], font=R.font("cap", 34), fill=PAPER), d.text((0, 42), who["role"], font=R.font("label", 25), fill=(176, 181, 196))), 520, 84)
        s.brand = layer(lambda d: d.text((78, 32), "NEWS IN SHORTS", font=R.font("cap", 30), anchor="lm", fill=PAPER), 420, 66)
        R.blend_rgba(s.brand, R.logo_layer(60), 4, 3)
        s.show = layer(lambda d: d.text((500, 30), f"{pack['show']}  #{pack['number']}", font=R.font("label", 28), anchor="rm", fill=(200, 204, 216)), 506, 60)
        s.mine = chip("MY VIEW", GOLD)
        s.ask = subscribe("en")[0]
        s.end = s._end()

    def _end(s):
        rows = [f"{x['source']['publisher']}   {x['source']['url'].split('/')[2].removeprefix('www.')}   {x['source'].get('date', '')}" for x in s.secs if x.get("source")]
        rows += [f"{c['source']['publisher']}   {c['source']['url'].split('/')[2].removeprefix('www.')}   {c['source'].get('date', '')}" for x in s.secs for c in x["cards"] if c.get("source")]
        def go(d):
            d.text((0, 0), "Fact checks and sources", font=R.font("cap", 58), fill=PAPER)
            for i, r in enumerate(list(dict.fromkeys(rows))[:8]):
                d.text((0, 104 + i * 54), r, font=R.font("label", 32), fill=(206, 210, 222))
            d.text((0, 560), "Links are in the description.", font=R.font("text", 30), fill=(150, 155, 170))
        return layer(go, 1000, 640)

    def picture(s, p, t):
        """The panel: each shot stays about six seconds, and the shots of a line are used for that line first."""
        sec = p.sec
        if not p.shots:
            return None, ""
        span = 6.
        k = int((t - sec["at"]) / span)
        shot, credit, _ = p.shots[k % len(p.shots)]
        f = shot.frame((t - sec["at"]) % span, span, k)
        if f is None:
            return None, ""
        h = round(1080 * PH / PW)
        y = (f.shape[0] - h) // 2
        return cv2.resize(f[y:y + h], (PW, PH), interpolation=cv2.INTER_AREA), credit

    def frame(s, n):
        t = n / FPS
        k = max(0, sum(t >= x["at"] for x in s.secs) - 1)
        p, sec = s.parts[k], s.secs[k]
        f = ground(p.colour).copy()
        ending = t > s.secs[-1]["till"]
        i = max(0, sum(t >= c["at"] for c in sec["cards"]) - 1)
        c, since, inside = sec["cards"][i], t - sec["cards"][i]["at"], t - sec["at"]
        asked = "ask" in c
        if not ending:
            img, credit = s.picture(p, t)
            if img is not None:
                art = p.cards.get(i)
                shade = 1 - .5 * R.ease(since / .3) if art is not None else .92
                m = panel_mask() * (R.ease(inside / .4) if k else 1.)
                roi = f[PY:PY + PH, PX:PX + PW]
                roi[:] = (img.astype(np.float32) * shade * m + roi * (1 - m)).astype(np.uint8)
                if credit:
                    R.blend(f, s._credit(credit), PX, PY + PH + 10)
                if art is not None:
                    a = s._card(k, i)
                    pop(f, a, PX + PW // 2 - a.shape[1] // 2 - 24, PY + (PH - a.shape[0]) // 2, since, 60, .6)
                elif p.stamp is not None and c.get("beat", 0) >= 1 or p.stamp is not None and asked:
                    R.blend(f, p.stamp, PX + PW - p.stamp.shape[1] - 28, PY + 28)
            pop(f, p.chip, LEFT, 150, inside)
            if asked:
                pop(f, s.mine, LEFT + p.chip.shape[1] + 16, 150, since)
            y = 226
            pop(f, p.head, LEFT - 6, y, inside - .08)
            y += p.head.shape[0] + 34
            cv2.rectangle(f, (LEFT, y), (LEFT + int(120 * R.out_expo(min(1., max(0., inside / .7)))), y + 6), p.colour[::-1], -1)
            y += 44
            s._words(f, p, sec, i, c, since, inside, y, asked)
        else:
            gone = t - s.secs[-1]["till"]
            pop(f, s.end, LEFT, 230, gone)
            pop(f, s.ask, 1180, 470, gone - .3)
        # the steady parts: brand, presenter, progress
        R.blend(f, s.brand, LEFT - 6, 48)
        R.blend(f, s.show, W - LEFT - 506, 50)
        lv = float(s.level[min(len(s.level) - 1, n)]) if len(s.level) and not ending else 0.
        R.blend(f, equaliser(lv, GOLD if asked else p.colour), LEFT, 960)
        R.blend(f, s.name, LEFT + 96, 944)
        s._progress(f, t)
        return f

    def _words(s, f, p, sec, i, c, since, inside, y, asked):
        if sec["id"] == "open" and p.list:
            for j, x in enumerate(p.list):
                a = inside - .5 - .5 * j
                pop(f, s._number(j + 1, p.colour), LEFT, y + 4, a)
                pop(f, x, LEFT + 78, y, a)
                y += x.shape[0] + 10
            if y < 720:                                       # a long list keeps the column to itself
                pop(f, p.lines[i], LEFT - 6, 734, since)
        elif sec["id"] == "lesson" and p.points and not asked:
            n = len(sec["cards"]) - 1
            for j, x in enumerate(p.points):                  # the three points arrive over the lesson and stay
                a = t0 = inside - (sec["cards"][min(n, 1 + j * max(1, (n - 1) // 3))]["at"] - sec["at"])
                if a > 0:
                    pop(f, s._number(j + 1, p.colour), LEFT, y + 4, a)
                    pop(f, x, LEFT + 78, y, a)
                y += x.shape[0] + 16
            pop(f, p.lines[i], LEFT - 6, 734, since)
        else:
            pop(f, p.lines[i], LEFT - 6, y + (20 if asked else 0), since)

    @lru_cache(16)
    def _number(s, n, colour):
        def go(d):
            d.ellipse((0, 0, 55, 55), fill=colour)
            d.text((28, 28), str(n), font=R.font("cap", 32), anchor="mm", fill=INK if sum(colour) > 380 else PAPER)
        return layer(go, 58, 58)

    @lru_cache(40)
    def _credit(s, text):
        face, _ = R.fit_copy("File footage: " + text, "text", "en", PW, 1, 20)
        return layer(lambda d: d.text((4, 2), "File footage: " + text, font=face, fill=(140, 145, 160)), PW + 8, 30)

    @lru_cache(60)
    def _card(s, k, i):
        a = s.parts[k].cards[i]
        z = min(CARD / 850, 700 / a.shape[0] * 1.1)
        return cv2.resize(a, None, fx=z, fy=z, interpolation=cv2.INTER_AREA)

    def _progress(s, f, t):
        x, gap, wide = LEFT, 8, W - 2 * LEFT
        span = s.secs[-1]["till"]
        for sec, p in zip(s.secs, s.parts):
            w = wide * (sec["till"] - sec["at"]) / span - gap
            cv2.rectangle(f, (round(x), 1050), (round(x + w), 1055), (62, 60, 58), -1)
            done = min(1., max(0., (t - sec["at"]) / (sec["till"] - sec["at"])))
            if done:
                cv2.rectangle(f, (round(x), 1050), (round(x + w * done), 1055), p.colour[::-1], -1)
            x += w + gap


def thumbnail(show, out):
    """1280 x 720: three big words, the first case, and a stamp. No faces and no claim that is not in the video."""
    p = next((p for p in show.parts if p.sec["id"].startswith("case")), show.parts[0])
    f = ground((230, 33, 41)).copy()
    img, _ = show.picture(p, p.sec["at"] + 1)
    if img is not None:
        big = cv2.resize(img, (900, round(900 * PH / PW)), interpolation=cv2.INTER_CUBIC)[40:40 + H]
        fade = np.clip(np.linspace(-.35, 1.2, 900, dtype=np.float32), 0, 1)[None, :, None] * .85
        f[:big.shape[0], W - 900:] = (big * fade + f[:big.shape[0], W - 900:] * (1 - fade)).astype(np.uint8)
    R.blend(f, copy_layer("REAL", 230, 1, PAPER, "head", 1100), 90, 70)
    R.blend(f, copy_layer("OR FAKE?", 230, 1, GOLD, "head", 1300), 90, 320)
    R.blend(f, copy_layer(p.sec["title"].rstrip("."), 72, 3, PAPER, "cap", 1080), 96, 640)
    if p.stamp is not None:
        a = cv2.resize(p.stamp, None, fx=1.7, fy=1.7, interpolation=cv2.INTER_CUBIC)
        h, w = a.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), 7, 1)
        M[:, 2] += 60
        R.blend(f, cv2.warpAffine(a, M, (w + 120, h + 120)), W - w - 180, 90)
    cv2.imwrite(str(out), cv2.resize(f, (1280, 720), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])


def render(pack, secs, voice, total, folder, out, thumb, log=print, stills=None):
    """Draw and encode. Returns the footage credits for the description. `stills` gives single frames for a check."""
    show = Show(pack, secs, voice, total, Path(folder))
    credits = list(dict.fromkeys(c for p in show.parts for c in p.credits))
    if thumb:
        thumbnail(show, thumb)
    if stills is not None:
        return [show.frame(int(t * FPS)) for t in stills]
    cuts = [s["at"] for s in secs[1:]] + [total]
    bed = sound.score(show.total, cuts, seed=pack["number"], mood="ai")
    v, m = str(out) + ".voice.wav", str(out) + ".music.wav"
    V.save(v, np.concatenate([voice, np.zeros(int((show.total - len(voice) / V.SR) * V.SR), np.float32)]))
    sf.write(m, bed * .75, sound.SR)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", v, "-i", m, "-filter_complex", R.MIX,
                          "-map", "0:v", "-map", "[a]", "-t", f"{show.total:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    n = int(show.total * FPS)
    for i in range(n):
        p.stdin.write(show.frame(i).tobytes())
        if i % 1800 == 0:
            log(f"Drawing {i * 100 // n}%")
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed")
    os.unlink(v), os.unlink(m)
    return credits

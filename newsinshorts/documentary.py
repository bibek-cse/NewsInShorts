"""Full-screen documentary style, used for every section.

Moving topic footage fills the whole 9:16 picture. The narration types itself over it, word by word,
in time with the voice: the word being spoken is yellow, the ones already said are white. The headline
sits on solid blocks. Headlines and marked passages follow their cited lines. Everything stays inside one branded frame, so nothing is lost at the edge of any screen."""
import re
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw
from . import anime, depth, render as R
from .footage import Clip
from .modern import ACCENT, label
from .reel import Field, timed, words

W, H, FPS = R.W, R.H, R.FPS
LEFT, WIDE = 72, 850               # text column: clear of the Shorts buttons on the right
BASE = 1500                        # text ends here: clear of the Shorts title at the bottom
SPOKEN = (255, 214, 10)
FADE = 5                           # dissolve only between stills
PROOF = 3.4                        # seconds the source page is shown
POST = 4.2                         # seconds the original posts are shown
INSET, ROUND = 28, 46              # the frame: distance from the edge, corner radius
INK, PAPER = (12, 13, 18), (250, 250, 252)


@lru_cache(1)
def grade():
    """Darker top and lower half, so white text reads on any footage. A multiply mask, made once."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    v = 1 - .10 * np.clip(((x / W - .5) / .72) ** 2 + ((y / H - .45) / .8) ** 2, 0, 1)
    v *= 1 - .56 * np.clip((y - 870) / 430, 0, 1) ** 1.2
    v *= 1 - .50 * np.clip((430 - y) / 430, 0, 1)
    return cv2.merge([(v * 255).astype(np.uint8)] * 3)


@lru_cache(4)
def border(domain):
    """The frame, drawn once: ink outside, a thin line inside, and two corner strokes in the section colour.
    Returned as (alpha, colour) strips, because only the edges change."""
    k = 2
    im = Image.new("RGBA", (W * k, H * k), INK + (255,))
    d = ImageDraw.Draw(im)
    box = (INSET * k, INSET * k, (W - INSET) * k - 1, (H - INSET) * k - 1)
    d.rounded_rectangle(box, ROUND * k, fill=(0, 0, 0, 0), outline=(255, 255, 255, 92), width=3 * k)
    c = ACCENT.get(domain, ACCENT["AI"]) + (255,)
    x0, y0, x1, y1 = box
    n, t = 150 * k, 8 * k
    for cx, cy, a0, a1, h, v in ((x0, y0, 180, 270, (x0 + ROUND * k, y0, x0 + n, y0 + t), (x0, y0 + ROUND * k, x0 + t, y0 + n)),
                                 (x1 - 2 * ROUND * k, y1 - 2 * ROUND * k, 0, 90, (x1 - n, y1 - t, x1 - ROUND * k, y1), (x1 - t, y1 - n, x1, y1 - ROUND * k))):
        d.arc((cx, cy, cx + 2 * ROUND * k, cy + 2 * ROUND * k), a0, a1, fill=c, width=t)
        d.rectangle(h, fill=c); d.rectangle(v, fill=c)
    a = np.array(im.resize((W, H), Image.LANCZOS))
    e = INSET + ROUND + 6
    return [(ys, xs, a[ys, xs]) for ys, xs in ((slice(0, e), slice(0, W)), (slice(H - e, H), slice(0, W)),
                                               (slice(e, H - e), slice(0, INSET + 12)), (slice(e, H - e), slice(W - INSET - 12, W)))]


def framed(f, domain):
    for ys, xs, layer in border(domain):
        R.blend(f, layer, xs.start, ys.start)
    return f


ASK = {"en": ("Subscribe", "for daily Global + AI news"), "hi": ("Subscribe", "रोज़ दुनिया और AI की खबरें"), "bn": ("Subscribe", "রোজ বিশ্ব ও AI-এর খবর")}


@lru_cache(4)
def subscribe(lang):
    """(button, button pressed) as layers: a red button with a bell, and one line that says what a subscriber gets."""
    word, why = ASK.get(lang, ASK["en"])
    out = []
    for on in (False, True):
        def paint(d):
            f = R.font("cap", 52)
            w = f.getlength(word if not on else "Subscribed") + 176
            x = (WIDE - w) / 2
            d.rounded_rectangle((x, 10, x + w, 118), 54, fill=(58, 60, 70) if on else (230, 33, 41))
            d.text((x + 44, 64), "Subscribed" if on else word, font=f, anchor="lm", fill=PAPER)
            bx, by = x + w - 70, 62                            # the bell
            d.pieslice((bx - 22, by - 28, bx + 22, by + 20), 180, 360, fill=PAPER); d.rectangle((bx - 22, by - 5, bx + 22, by + 14), fill=PAPER)
            d.rounded_rectangle((bx - 30, by + 11, bx + 30, by + 19), 4, fill=PAPER); d.ellipse((bx - 8, by + 18, bx + 8, by + 32), fill=PAPER)
            g = Face(38, lang)
            wide = g.getlength(why)
            d.rounded_rectangle(((WIDE - wide) / 2 - 24, 132, (WIDE + wide) / 2 + 24, 198), 20, fill=INK + (190,))      # readable on any picture
            g.draw(d, (WIDE - wide) / 2, 177, why, PAPER)
        out.append(R.text_layer(paint, WIDE, 210, shadow=True))
    return out


def invite(f, layers, t):
    """Pops in, is pressed after a second and a half, and stays until the sources."""
    if t < .35:
        return
    p = R.out_expo(min(1., (t - .35) / .5))
    pressed = t > 1.9
    k = (.8 + .2 * p) * (1 - .06 * np.exp(-((t - 1.9) / .09) ** 2))
    art = layers[pressed]
    h, w = art.shape[:2]
    if abs(k - 1) > .004:
        art = cv2.warpAffine(art, cv2.getRotationMatrix2D((w / 2, 64), 0, k), (w, h), flags=cv2.INTER_LINEAR)
    R.blend(f, art, (W - w) // 2, 640, p)


class Post:
    """The original post as a card: the outlet and its address, then the real page as captured."""
    WIDE = 850

    def __init__(s, root, post):
        shot = cv2.imread(str(root / post["file"]))
        if shot is None:
            raise FileNotFoundError(post["file"])
        g = cv2.cvtColor(shot, cv2.COLOR_BGR2GRAY)
        if g.std() < 12:
            raise ValueError("blank capture")
        if not post.get("picture"):                       # cut empty rows above and below the headline
            rows = np.flatnonzero((np.abs(g.astype(np.int16) - int(np.median(g))) > 40).mean(1) > .004)
            if len(rows):
                shot = shot[max(0, rows[0] - 26):rows[-1] + 30]
        w = s.WIDE
        shot = cv2.resize(shot, (w, round(shot.shape[0] * w / shot.shape[1])), interpolation=cv2.INTER_AREA if shot.shape[1] > w else cv2.INTER_CUBIC)[:660 if post.get("table") else 470]
        head = 96
        im = Image.new("RGB", (w, head + shot.shape[0]), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, w, head), fill=(241, 242, 246))
        colour = ACCENT.get(post.get("domain"), ACCENT["AI"])
        d.ellipse((24, 20, 80, 76), fill=colour)
        d.text((52, 48), post["publisher"][:1].upper(), font=R.font("cap", 32), anchor="mm", fill=INK)
        f, _ = R.fit_copy(post["publisher"], "cap", "en", 430, 1, 34)
        d.text((98, 34), post["publisher"], font=f, anchor="lm", fill=(18, 19, 26))
        d.text((98, 70), post["host"], font=R.font("text", 24), anchor="lm", fill=(96, 99, 112))
        d.text((w - 26, 48), post.get("date", ""), font=R.font("label", 26), anchor="rm", fill=(96, 99, 112))
        im.paste(Image.fromarray(cv2.cvtColor(shot, cv2.COLOR_BGR2RGB)), (0, head))
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), 26, fill=255)
        im.putalpha(m)
        pad = 60
        a = np.zeros((im.height + 2 * pad, w + 2 * pad, 4), np.uint8)
        a[pad:-pad, pad:-pad] = np.array(im)
        shade = np.zeros(a.shape[:2], np.uint8)
        shade[pad + 16:-pad + 16, pad:-pad] = np.array(m)
        shade = cv2.GaussianBlur(shade, (0, 0), 20)
        a[..., 3] = np.maximum(a[..., 3], (shade * .6).astype(np.uint8))       # soft shadow behind the card
        s.art, s.h, s.pad = a, im.height, pad

    def draw(s, f, t, y, tilt, scale=1.):
        """Slide in from below, then drift. y is the top of the card."""
        p = R.out_expo(max(0., t) / .6)
        if p <= 0:
            return
        k = scale * (.94 + .06 * p + .006 * t)
        h, w = s.art.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), tilt * (1 + .5 * (1 - p)), k)
        art = cv2.warpAffine(s.art, M, (w, h), flags=cv2.INTER_LINEAR)
        R.blend(f, art, (W - w) // 2, round(y - s.pad + 190 * (1 - p)), min(1., p * 1.3))


class Moving:
    """A video shot. Played slightly slower than life when a beat outlasts it."""
    def __init__(s, path, drawn=False):
        s.clip, s.last, s.drawn, s.cel = Clip(path), None, drawn, None
        s.length = s.clip.length / s.clip.fps if s.clip.fps else 0
        first = s.clip.read(.5)
        s.gain = 1. if first is None else float(np.clip(112 / max(20., first[::16, ::16].mean()), .9, 1.45))      # lift dark clips a little

    def frame(s, t, dur, k):
        rate = min(1., (s.length - .15) / max(dur, .1))
        at = max(0., t) * rate
        if s.drawn:                                   # hand-drawn animation holds each drawing for a few frames
            n = int(at * anime.STEP)
            if n != s.cel:
                img = s.clip.read(n / anime.STEP)
                s.cel, s.last = n, anime.paint(img, (W, H)) if img is not None else s.last
        else:
            img = s.clip.read(at)
            s.last = img if img is not None else s.last
        if s.last is None:
            return None
        if s.last.shape[:2] != (H, W):                # library clips are kept a little smaller
            s.last = cv2.resize(s.last, (W, H), interpolation=cv2.INTER_CUBIC)
        f = push(s.last, 1 + .05 * t / max(dur, .1), .5, .5)
        return cv2.convertScaleAbs(f, alpha=s.gain) if abs(s.gain - 1) > .04 else f


class Still:
    """A photograph that moves like footage: the camera glides and near things pass faster than far ones."""
    ROOM = 1.16                                   # spare picture around the frame for the move

    def __init__(s, path, drawn=False):
        img = cv2.imread(str(path))
        w, h = round(W * s.ROOM), round(H * s.ROOM)
        k = max(w / img.shape[1], h / img.shape[0])
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        x, y = (img.shape[1] - w) // 2, (img.shape[0] - h) // 2
        s.img = img[y:y + h, x:x + w].copy()
        s.gain = float(np.clip(108 / max(20., s.img[::16, ::16].mean()), .9, 1.35))
        # The move is worked out on a quarter-size grid and enlarged; the picture itself is read at full size.
        gw, gh = W // 4, H // 4
        s.gx, s.gy = np.meshgrid(np.linspace(-.5, .5, gw, dtype=np.float32), np.linspace(-.5, .5, gh, dtype=np.float32))
        far = cv2.resize(depth.near(s.img), (w // 4, h // 4), interpolation=cv2.INTER_AREA)
        if drawn:                                     # depth is read from the real photograph, then the picture is painted
            s.img = anime.paint(s.img)
        y0, x0 = (far.shape[0] - gh) // 2, (far.shape[1] - gw) // 2
        s.near = far[y0:y0 + gh, x0:x0 + gw]

    def frame(s, t, dur, k):
        p = R.ease(min(1., max(0., t / max(dur, .1)))) * .75 + .25 * min(1., max(0., t / max(dur, .1)))
        side = 1 if k % 2 else -1
        h, w = s.img.shape[:2]
        glide = side * (p - .5)                                          # sideways, -0.5 to 0.5
        zoom = 1 + (.075 * p if k % 3 else .075 * (1 - p)) * (.35 + s.near)     # and in (or out), near things more
        mx = w / 2 + W * (s.gx / zoom + glide * (.030 + .055 * (s.near - .5)))
        my = h / 2 + H * (s.gy / zoom + .012 * (p - .5) * (s.near - .5))
        big = lambda m: cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
        f = cv2.remap(s.img, big(mx.astype(np.float32)), big(my.astype(np.float32)), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return cv2.convertScaleAbs(f, alpha=s.gain) if abs(s.gain - 1) > .04 else f


def push(img, z, cx, cy):
    h, w = img.shape[:2]
    return cv2.warpAffine(img, np.float64([[z, 0, cx * (1 - z) * w], [0, z, cy * (1 - z) * h]]), (w, h), flags=cv2.INTER_LINEAR)


@lru_cache(4)
def glyphs(lang):
    from fontTools.ttLib import TTFont
    return frozenset(TTFont(str(R.FONTS / f"NotoSans-{'devanagari' if lang == 'hi' else 'bengali'}.ttf")).getBestCmap())


class Face:
    """One line of text in two fonts: the Indian script font has no Latin letters or commas, so those come from the English one."""
    def __init__(s, size, lang):
        s.lang, s.size = lang, size
        s.main, s.latin = R.font("cap", size, lang), R.font("cap", int(size * .86), "en")

    def runs(s, text):
        if s.lang not in ("hi", "bn"):
            return [(s.main, text)]
        have, out = glyphs(s.lang), []
        for part in re.findall(r"[ -~‘’“”–—…°€£]+|[^ -~‘’“”–—…°€£]+", text):
            # A run of plain Latin or punctuation goes to the English font only when the script font lacks some of it.
            face = s.main if all(ord(c) in have for c in part) else s.latin
            out.append((face, part))
        return out

    def getlength(s, text):
        return sum(f.getlength(t) for f, t in s.runs(text))

    def draw(s, d, x, y, text, fill):
        """y is the baseline, shared by both fonts."""
        for f, t in s.runs(text):
            d.text((x, y), t, font=f, fill=fill, anchor="ls")
            x += f.getlength(t)


def wrap(text, lang, width, rows, size):
    for pt in range(size, 20, -2):
        face, lines = Face(pt, lang), []
        for w in text.split():
            if lines and face.getlength(lines[-1] + " " + w) <= width:
                lines[-1] += " " + w
            else:
                lines.append(w)
        if len(lines) <= rows and all(face.getlength(x) <= width for x in lines):
            break
    return face, lines


class Typed:
    """One phrase, laid out once. frame() shows it up to the letter being spoken."""
    def __init__(s, group, lang, size, rows, block=False):
        s.block = block                          # the headline: dark letters on solid paper blocks
        text = [w[0] for w in group]
        s.times = [(w[1], w[2]) for w in group]
        s.face, lines = wrap(" ".join(text), lang, WIDE, rows, size)
        s.step = int(s.face.size * ((1.27 if block else 1.17) if lang == "en" else 1.5 if block else 1.46))
        s.base = int(s.face.size * ((1.0 if block else .97) if lang == "en" else 1.02))        # baseline inside a row; marks above and below stay in it
        s.pad = 24
        s.h = len(lines) * s.step + 2 * s.pad
        s.places = []                            # (row, left, right) of every word
        for r, line in enumerate(lines):
            ws = line.split()
            for j in range(len(ws)):
                a = s.face.getlength(" ".join(ws[:j]) + (" " if j else ""))
                s.places.append((r, a, s.face.getlength(" ".join(ws[:j + 1]))))
        def paint(fill):
            def go(d):
                for r, line in enumerate(lines):
                    s.face.draw(d, s.pad, s.pad + r * s.step + s.base, line, fill)
            return go
        w = WIDE + 2 * s.pad
        s.white = R.text_layer(paint(INK if block else (255, 255, 255)), w, s.h, shadow=not block)
        s.gold = s.white if block else R.text_layer(paint(SPOKEN), w, s.h, shadow=True)
        s.ends = [max(x1 for r, _, x1 in s.places if r == row) for row in range(len(lines))]

    def draw(s, f, t, y, caret):
        now = max(0, sum(t >= a for a, _ in s.times) - 1)
        now = min(now, len(s.places) - 1)
        a, b = s.times[min(now, len(s.times) - 1)]
        p = min(1., max(0., (t - a) / max(.06, min(.30, .75 * (b - a)))))       # the word types in, then holds
        row, x0, x1 = s.places[now]
        edge = x0 + (x1 - x0) * p
        if s.block:
            for r in range(row + 1):
                y0 = y + s.pad + r * s.step
                cv2.rectangle(f, (LEFT - 22, y0), (LEFT + int(s.ends[r] if r < row else edge) + 22, y0 + s.step), PAPER[::-1], -1)
        for r in range(row + 1):
            low = s.pad + int(.075 * s.step)                # rows split under the descenders
            top = 0 if r == 0 else low + r * s.step
            bottom = low + (r + 1) * s.step if r < s.places[-1][0] else s.h
            if r < row:
                R.blend(f, s.white[top:bottom], LEFT - s.pad, y + top)
            else:
                cutx = s.pad + int(x0) - 3
                if cutx > s.pad:
                    R.blend(f, s.white[top:bottom, :cutx], LEFT - s.pad, y + top)
                R.blend(f, s.gold[top:bottom, max(0, cutx):s.pad + int(edge) + (3 if p < 1 else 8)], LEFT - s.pad + max(0, cutx), y + top)
        if p < 1 or (caret and int(t * 2.6) % 2 == 0):
            x = LEFT + int(edge) + 9
            cy = y + s.pad + row * s.step
            cv2.rectangle(f, (x, cy + int(.18 * s.step)), (x + 6, cy + int(.90 * s.step)), (INK if s.block else SPOKEN)[::-1], -1)


def heading(story):
    """The brand line: logo and name on the left, the section on the right, the outlets and the date below."""
    domain, lang = story.get("domain", "AI"), story.get("lang", "en")
    text = label(story)
    f = Face(30 if lang == "en" else 31, lang)              # labels such as "AI ও প্রযুক্তি" need both fonts
    names = list(dict.fromkeys(s["publisher"] for s in story["sources"]))[:3]
    line = " · ".join([" + ".join(names)] + ([story["sources"][0]["date"]] if story["sources"][0].get("date") else []) + (["PREPRINT"] if story.get("preprint") else []))
    wide = W - 2 * LEFT
    g, _ = R.fit_copy(line, "label", "en", wide - 20, 1, 32)
    def paint(d):
        d.text((90, 40), "NEWS IN SHORTS", font=R.font("cap", 36), anchor="lm", fill=PAPER)
        w = max(f.getlength(text), 40) + 44
        d.rounded_rectangle((wide - w + 8, 12, wide + 8, 68), 10, fill=ACCENT.get(domain, ACCENT["AI"]))
        f.draw(d, wide + 8 - w / 2 - f.getlength(text) / 2, 51, text, INK)
        d.text((10, 96), line, font=g, anchor="lt", fill=(240, 242, 246))
    layer = R.text_layer(paint, wide + 16, 144, shadow=True)
    R.blend_rgba(layer, R.logo_layer(64), 8, 8)
    return layer


@lru_cache(20)
def file_label(line):
    f, _ = R.fit_copy(line, "text", "en", 780, 1, 25)
    return R.text_layer(lambda d: d.text((8, 6), line, font=f, fill=(226, 228, 232)), 800, 44, shadow=True)


def chapter(beat, lang, domain, before=None):
    """The label of a line, such as WHY IT HAPPENED, as a small tag in the section colour."""
    from .parts import label as name
    text = name(beat, lang, before)
    if not text:
        return None
    face, _ = wrap(text, lang, WIDE - 60, 1, 38 if lang == "en" else 40)
    w = round(face.getlength(text)) + 48
    def paint(d):
        d.rounded_rectangle((0, 0, w, 64), 12, fill=ACCENT.get(domain, ACCENT["AI"]))
        face.draw(d, 24, 46, text, INK)
    return R.text_layer(paint, w + 2, 68, shadow=False)


class Documentary:
    def __init__(self, story, root):
        root = Path(root)
        self.story, self.seed, self.lang = story, R.story_seed(story), story["lang"]
        self.kind = {"AI": "ai", "World": "news", "Trending": "tech"}.get(story.get("domain"), "ai")
        try:
            work, self.audio, self.cuts, self.total = timed(story)
        except Exception as exc:
            if not story["voice"].endswith("Neural") or R.os.getenv("NIS_ONLINE_SPEECH") != "1":
                raise
            print("::warning::Diya's voice could not be reached, using the spare one:", type(exc).__name__, str(exc)[:120])
            work, self.audio, self.cuts, self.total = timed(dict(story, voice=R.V.offline(story["voice"])))
        self.beats, story["narrator"] = work["beats"], work.get("narrator")
        self._shots(story, root)
        self.head = heading(story)
        self.cards, self.proofs = self._evidence(story, root)
        self.tables = {}
        for i, b in enumerate(self.beats):
            if b.get("board") in (story.get("boards") or {}):
                t = story["boards"][b["board"]]
                self.tables[i] = Post(root, dict(file=f"shots/board_{b['board']}.png", picture=True, table=True, publisher="Arena", host="open leaderboard data", date=t["date"], domain=story.get("domain")))
        self.ask = subscribe(self.lang)
        self.end = R.end_layer(story)
        self.text = []
        for i, b in enumerate(self.beats):
            lang = "en" if b.get("caption_en") else self.lang
            # The hook stays whole and large; other lines come in phrases of up to three rows.
            groups = [words(b)] if i == 0 and len(words(b)) <= 9 else R.chunk(words(b), max_words=7, max_chars=36)
            self.text.append([Typed(g, lang, 88 if i == 0 else 76, 4 if i == 0 else 3, block=i == 0) for g in groups if g])
        self.chapters = [chapter(b, self.lang, story.get("domain"), self.beats[i - 1]) if i else None for i, b in enumerate(self.beats)]
        self.cues = [(self.beats[0]["_start"] + .05, "impact")] + [(b["_start"], "whoosh") for b in self.beats[1:]]
        first = self.beats[0]
        self.cover = self.frame(int(max(first["_start"], first["_start"] + first["_dur"] - .25) * FPS))

    def _shots(self, story, root):
        """The edit: which picture runs from when to when."""
        own, every, priority = {}, [], {}
        self.anime, self.drawn = bool(story.get("anime")), set()
        for c in story.get("broll") or []:
            if not re.fullmatch(r"broll\d+\.(?:mp4|jpg)", c.get("file", "")) or not (root / c["file"]).is_file():
                continue
            original = c.get("event") or c.get("publisher_video")
            drawn = self.anime and not original and not c.get("own")            # the owner's pictures show named people: never redrawn
            shot = (Moving if c["file"].endswith("mp4") else Still)(root / c["file"], drawn)
            if isinstance(shot, Moving) and (shot.length < 3 or shot.clip.read(0) is None):
                continue
            if drawn:
                self.drawn.add(shot)
            kind = ("Illustration" if drawn else "Source video" if c.get("publisher_video") else
                    "Event footage" if c.get("event") else
                    "File footage" if isinstance(shot, Moving) else "File photo")
            priority[shot] = (not original, not c.get("own"), not isinstance(shot, Moving))
            item = (shot, kind + " · " + c.get("credit", "").removeprefix("Stock footage: "))
            own.setdefault(c.get("beat", len(every)), []).append(item)
            if not original:
                every.append(item)
        self.field = None if every else Field(self.seed, {"World": "amber", "Trending": "iris"}.get(story.get("domain"), "model"))
        self.edit, loan = [], 0
        for i, b in enumerate(self.beats):
            mine = sorted(own.get(i, []), key=lambda item: priority[item[0]])
            need = max(1, round(b["_dur"] / 3.2))                  # a new picture about every three seconds
            while every and len(mine) < need and any(item not in mine for item in every):     # borrow, never the picture that is on screen now
                last = mine[-1] if mine else (self.edit[-1][2] if self.edit else None)
                pick = next((every[(loan + j) % len(every)] for j in range(len(every)) if every[(loan + j) % len(every)] not in mine and every[(loan + j) % len(every)] is not last), every[loan % len(every)])
                loan = every.index(pick) + 1
                mine.append(pick)
            start = 0 if i == 0 else b["_start"]
            end = b["_start"] + b["_dur"]
            for j, item in enumerate(mine[:need]):
                n = min(need, len(mine))
                self.edit.append((start + (end - start) * j / n, start + (end - start) * (j + 1) / n, item))

    def _evidence(self, story, root):
        """Show each headline once, then rotate through distinct, cited excerpts."""
        posts = {p["source"]: p for p in story.get("posts") or []}
        cards, proofs, shown, used = {}, {}, set(), set()
        last = None
        for i, beat in enumerate(self.beats[1:-1], 1):
            if beat.get("board") is not None or beat["_dur"] < 1.6:
                continue
            primary = beat.get("evidence") or {}
            refs = [("primary", primary), ("also", primary.get("also") or {})]
            refs.sort(key=lambda pair: (pair[1].get("source") in shown, pair[1].get("source") == last))
            for key, ev in refs:
                si = ev.get("source")
                if not isinstance(si, int) or not 0 <= si < len(story["sources"]):
                    continue
                src = story["sources"][si]
                if si in posts and si not in shown:
                    try:
                        cards[i] = Post(root, dict(posts[si], publisher=src["publisher"],
                            date=src.get("date") or "", domain=story.get("domain"),
                            host=src["url"].split("/")[2].removeprefix("www.")))
                        last = si
                        shown.add(si)
                        break
                    except (FileNotFoundError, ValueError, KeyError, IndexError, cv2.error):
                        posts.pop(si)
                shot = (beat.get("captures") or {}).get(key)
                if not shot and key == "primary":
                    shot = beat.get("shot") or {}
                quote = ev.get("quote", "").strip()
                token = " ".join(quote.lower().split())
                if not shot or shot.get("source", si) != si or not shot.get("highlights") or not token or token in used:
                    continue
                try:
                    page = R.PageShot(root, dict(file=shot["file"], highlights=shot["highlights"], quote=quote))
                    ink = cv2.cvtColor(page.page, cv2.COLOR_BGR2GRAY)
                    if np.median(ink) > 150 and (ink < 70).mean() > .2:
                        continue
                    if not page.rects or ink.std() <= 22 or (np.abs(ink.astype(float) - np.median(ink)) > 60).mean() <= .03:
                        continue
                    proofs[i] = page, heading(dict(story, sources=[src]))
                except (FileNotFoundError, ValueError, KeyError, IndexError, cv2.error):
                    continue
                used.add(token)
                shown.add(si)
                last = si
                break
        return cards, proofs

    def picture(self, t):
        if not self.edit or (self.field is not None and t >= self.edit[-1][1]):
            f = self.field.frame(t, 0)
            return f, "", False
        k = max(0, sum(t >= a for a, _, _ in self.edit) - 1)
        a, b, (shot, credit) = self.edit[k]
        f = shot.frame(t - a, b - a, k)
        n = (t - a) * FPS
        if k and n < FADE and isinstance(shot, Still) and isinstance(self.edit[k - 1][2][0], Still):
            pa, pb, (before, _) = self.edit[k - 1]
            old = before.frame(t - pa, pb - pa, k - 1) if before is not shot else None
            if f is None or old is None:
                f = f if f is not None else old
            else:
                p = R.ease((n + 1) / (FADE + 1))
                f = cv2.addWeighted(old, 1 - p, f, p, 0)
        if f is None:
            f = np.full((H, W, 3), 24, np.uint8)
        return (f if f.shape[:2] == (H, W) else R.cover(f)), credit, shot in self.drawn

    def frame(self, n):
        t = n / FPS
        i = sum(t >= c for c in self.cuts)
        if i >= len(self.beats):
            f = self.picture(self.cuts[-1] - .05)[0]
            f = cv2.convertScaleAbs(cv2.resize(cv2.GaussianBlur(cv2.resize(f, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 7), (W, H)), alpha=.42)
            R.blend(f, self.end, 0, 0, R.ease((t - self.cuts[-1]) / .3))
            return framed(f, self.story.get("domain"))
        b = self.beats[i]
        f, credit, drawn = self.picture(t)
        elapsed = t - b["_start"]
        table = self.tables.get(i)
        card = table or self.cards.get(i)
        proof = self.proofs.get(i)
        hold = b["_dur"] if table else min(PROOF if proof else POST, b["_dur"])
        # Let the shot establish the subject before showing the cited document.
        delay = min(1.25, max(0., b["_dur"] - 2.2)) if self.edit and not table else 0.
        hold = min(hold, b["_dur"] - delay)
        local = elapsed - delay
        active = 0 <= local < hold
        head = self.head
        if active and proof:
            page, head = proof
            # The captured article itself fills the background during its highlight.
            capture = page.frame(local, hold)
            k = R.ease(local / .25) * R.ease((hold - local) / .25)
            f = cv2.addWeighted(f, 1 - k, capture, k, 0)
            if k > .5:
                credit = ""
        elif active and card:
            f = cv2.convertScaleAbs(f, alpha=1 - .38 * R.ease(local / .3))
        f = cv2.multiply(f, grade(), scale=1 / 255)
        if active and card:
            out = R.ease((hold - local) / .25)
            clean = f.copy() if out < 1 else None
            if table:
                table.draw(f, elapsed, 300, 0, 1.)
            else:
                card.draw(f, local, 685 - card.h / 2, 1.2 if i % 2 else -1.2)
            if clean is not None:
                f = cv2.addWeighted(clean, 1 - out, f, out, 0)
        self._progress(f, t)
        R.blend(f, head, LEFT - 8, 118)
        groups = self.text[i]
        if groups:
            c = next((g for g in reversed(groups) if t >= g.times[0][0]), groups[0])
            if t >= c.times[0][0] - .02:
                y = min(BASE - c.h, 1180)
                bar = R.ease((t - c.times[0][0]) / .2)
                cv2.rectangle(f, (LEFT - 28, y + c.pad + 6), (LEFT - 20, y + c.pad + 6 + int((c.h - 2 * c.pad - 12) * bar)), ACCENT.get(self.story.get("domain"), ACCENT["AI"])[::-1], -1)
                c.draw(f, t, y, True)
                if self.chapters[i] is not None and not (active and (card or proof)):      # which question this line answers
                    p = R.out_expo(min(1., max(0., elapsed) / .45))
                    R.blend(f, self.chapters[i], LEFT - 28 - round(60 * (1 - p)), y - 62, p)
        if credit:
            R.blend(f, file_label(credit), LEFT - 8, 1532)
        if i == len(self.beats) - 1:                         # the closing question: ask once, with the button in view
            invite(f, self.ask, elapsed)
        return framed(f, self.story.get("domain"))

    def _progress(self, f, t):
        """One bar per line of the story, filling as it is told."""
        n, gap = len(self.beats), 10
        w = (W - 2 * LEFT - gap * (n - 1)) / n
        for k, b in enumerate(self.beats):
            x = LEFT + k * (w + gap)
            a, z = (0 if k == 0 else b["_start"]), b["_start"] + b["_dur"]
            p = min(1., max(0., (t - a) / max(.1, z - a)))
            roi = f[92:99, round(x):round(x + w)]
            roi[:] = cv2.addWeighted(roi, .62, np.full_like(roi, 255), .38, 0)
            if p > 0:
                cv2.rectangle(f, (round(x), 92), (round(x + w * p), 98), PAPER[::-1], -1)

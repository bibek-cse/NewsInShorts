"""Full-screen documentary style, used for every section.

Moving topic footage fills the whole 9:16 picture. The narration types itself over it, word by word,
in time with the voice: the word being spoken is yellow, the ones already said are white. The section,
the outlet and the date stay on top, and once per reel the marked source page slides in as proof."""
import re
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from . import depth, render as R
from .footage import Clip
from .modern import ACCENT, LABEL
from .reel import Field, timed, words

W, H, FPS = R.W, R.H, R.FPS
LEFT, WIDE = 72, 850               # text column: clear of the Shorts buttons on the right
BASE = 1500                        # text ends here: clear of the Shorts title at the bottom
SPOKEN = (255, 214, 10)
FADE = 7                           # frames of dissolve between shots
PROOF = 3.4                        # seconds the source page is shown


@lru_cache(1)
def grade():
    """Darker top and lower half, so white text reads on any footage. A multiply mask, made once."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    v = 1 - .22 * np.clip(((x / W - .5) / .72) ** 2 + ((y / H - .45) / .8) ** 2, 0, 1)
    v *= 1 - .56 * np.clip((y - 780) / 520, 0, 1) ** 1.2
    v *= 1 - .50 * np.clip((430 - y) / 430, 0, 1)
    return cv2.merge([(v * 255).astype(np.uint8)] * 3)


class Moving:
    """A video shot. Played slightly slower than life when a beat outlasts it."""
    def __init__(s, path):
        s.clip, s.last = Clip(path), None
        s.length = s.clip.length / s.clip.fps if s.clip.fps else 0
        first = s.clip.read(.5)
        s.gain = 1. if first is None else float(np.clip(112 / max(20., first[::16, ::16].mean()), .9, 1.45))      # lift dark clips a little

    def frame(s, t, dur, k):
        rate = min(1., (s.length - .15) / max(dur, .1))
        img = s.clip.read(max(0., t) * rate)
        s.last = img if img is not None else s.last
        if s.last is None:
            return None
        f = push(s.last, 1 + .05 * t / max(dur, .1), .5, .5)
        return cv2.convertScaleAbs(f, alpha=s.gain) if abs(s.gain - 1) > .04 else f


class Still:
    """A photograph that moves like footage: the camera glides and near things pass faster than far ones."""
    ROOM = 1.16                                   # spare picture around the frame for the move

    def __init__(s, path):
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
    def __init__(s, group, lang, size, rows):
        text = [w[0] for w in group]
        s.times = [(w[1], w[2]) for w in group]
        s.face, lines = wrap(" ".join(text), lang, WIDE, rows, size)
        s.step = int(s.face.size * (1.17 if lang == "en" else 1.46))
        s.base = int(s.face.size * (.97 if lang == "en" else 1.02))        # baseline inside a row; marks above and below stay in it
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
        s.white = R.text_layer(paint((255, 255, 255)), w, s.h, shadow=True)
        s.gold = R.text_layer(paint(SPOKEN), w, s.h, shadow=True)

    def draw(s, f, t, y, caret):
        now = max(0, sum(t >= a for a, _ in s.times) - 1)
        now = min(now, len(s.places) - 1)
        a, b = s.times[min(now, len(s.times) - 1)]
        p = min(1., max(0., (t - a) / max(.06, min(.30, .75 * (b - a)))))       # the word types in, then holds
        row, x0, x1 = s.places[now]
        edge = x0 + (x1 - x0) * p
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
            cv2.rectangle(f, (x, cy + int(.18 * s.step)), (x + 6, cy + int(.90 * s.step)), SPOKEN[::-1], -1)


def heading(story):
    """Section chip, then the outlets and the date."""
    domain, lang = story.get("domain", "AI"), story.get("lang", "en")
    text = LABEL.get(domain, LABEL["AI"]).get(lang) or LABEL["AI"]["en"]
    f = R.font("cap", 36, lang)
    names = list(dict.fromkeys(s["publisher"] for s in story["sources"]))[:3]
    line = " · ".join([" + ".join(names)] + ([story["sources"][0]["date"]] if story["sources"][0].get("date") else []) + (["PREPRINT"] if story.get("preprint") else []))
    g, _ = R.fit_copy(line, "label", "en", 720, 1, 32)
    w = round(f.getlength(text)) + 52
    def paint(d):
        d.rounded_rectangle((8, 8, 8 + w, 70), 12, fill=ACCENT.get(domain, ACCENT["AI"]))
        d.text((8 + w / 2, 39), text, font=f, anchor="mm", fill=(12, 12, 16))
        d.text((10, 88), line, font=g, anchor="lt", fill=(240, 242, 246))
    return R.text_layer(paint, 780, 140, shadow=True)


@lru_cache(20)
def file_label(credit):
    f, _ = R.fit_copy("File footage: " + credit, "text", "en", 780, 1, 25)
    return R.text_layer(lambda d: d.text((8, 6), "File footage: " + credit, font=f, fill=(226, 228, 232)), 800, 44, shadow=True)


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
            print("Online narration unavailable, using the offline voice:", type(exc).__name__, str(exc)[:120])
            work, self.audio, self.cuts, self.total = timed(dict(story, voice=R.V.offline(story["voice"])))
        self.beats = work["beats"]
        self._shots(story, root)
        self.head, self.logo = heading(story), R.logo_layer(84)
        self.end = R.end_layer(story)
        self.text = []
        for i, b in enumerate(self.beats):
            lang = "en" if b.get("caption_en") else self.lang
            # The hook stays whole and large; other lines come in phrases of up to three rows.
            groups = [words(b)] if i == 0 and len(words(b)) <= 13 else R.chunk(words(b), max_words=9, max_chars=46)
            self.text.append([Typed(g, lang, 112 if i == 0 else 82, 5 if i == 0 else 3) for g in groups if g])
        self.cues = [(self.beats[0]["_start"] + .05, "impact")] + [(b["_start"], "whoosh") for b in self.beats[1:]]
        first = self.beats[0]
        self.cover = self.frame(int(max(first["_start"], first["_start"] + first["_dur"] - .25) * FPS))

    def _shots(self, story, root):
        """The edit: which picture runs from when to when."""
        own, every = {}, []
        for c in story.get("broll") or []:
            if not re.fullmatch(r"broll\d+\.(?:mp4|jpg)", c.get("file", "")) or not (root / c["file"]).is_file():
                continue
            shot = Moving(root / c["file"]) if c["file"].endswith("mp4") else Still(root / c["file"])
            if isinstance(shot, Moving) and shot.length < 2:
                continue
            item = (shot, c.get("credit", "").removeprefix("Stock footage: "))
            own.setdefault(c.get("beat", len(every)), []).append(item)
            every.append(item)
        self.field = None if every else Field(self.seed, {"World": "amber", "Trending": "iris"}.get(story.get("domain"), "model"))
        self.edit, loan = [], 0
        for i, b in enumerate(self.beats):
            mine = list(own.get(i) or [])
            need = max(1, round(b["_dur"] / 3.2))                  # a new picture about every three seconds
            while every and len(mine) < min(need, len(every)):     # borrow, never the picture that is on screen now
                last = mine[-1] if mine else (self.edit[-1][2] if self.edit else None)
                pick = next((every[(loan + j) % len(every)] for j in range(len(every)) if every[(loan + j) % len(every)] not in mine and every[(loan + j) % len(every)] is not last), every[loan % len(every)])
                loan = every.index(pick) + 1
                mine.append(pick)
            start = 0 if i == 0 else b["_start"]
            end = b["_start"] + b["_dur"]
            for j, item in enumerate(mine[:need]):
                n = min(need, len(mine))
                self.edit.append((start + (end - start) * j / n, start + (end - start) * (j + 1) / n, item))
        # Proof: the first line whose source page was captured properly.
        self.proof = None
        for i, b in enumerate(self.beats[1:-1], 1):
            shot = b.get("shot") or {}
            if shot.get("type") != "page" or not shot.get("highlights"):
                continue
            try:
                page = R.PageShot(root, dict(shot, quote=(b.get("evidence") or {}).get("quote", ""), bg=None))
            except (FileNotFoundError, cv2.error, ValueError):
                continue
            ink = cv2.cvtColor(page.page, cv2.COLOR_BGR2GRAY)
            if page.rects and ink.std() > 22 and (cv2.absdiff(ink, np.full_like(ink, int(np.median(ink)))) > 60).mean() > .03:     # not a blank capture
                self.proof = (i, page)
                break

    def picture(self, t):
        if not self.edit:
            f = self.field.frame(t, 0)
            return f, ""
        k = max(0, sum(t >= a for a, _, _ in self.edit) - 1)
        a, b, (shot, credit) = self.edit[k]
        f = shot.frame(t - a, b - a, k)
        n = (t - a) * FPS
        if k and n < FADE:
            pa, pb, (before, _) = self.edit[k - 1]
            old = before.frame(t - pa, pb - pa, k - 1) if before is not shot else None
            if f is None or old is None:
                f = f if f is not None else old
            else:
                p = R.ease((n + 1) / (FADE + 1))
                f = cv2.addWeighted(old, 1 - p, f, p, 0)
        if f is None:
            f = np.full((H, W, 3), 24, np.uint8)
        return (f if f.shape[:2] == (H, W) else R.cover(f)), credit

    def frame(self, n):
        t = n / FPS
        i = sum(t >= c for c in self.cuts)
        if i >= len(self.beats):
            f, _ = self.picture(self.cuts[-1] - .05)
            f = cv2.convertScaleAbs(cv2.resize(cv2.GaussianBlur(cv2.resize(f, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 7), (W, H)), alpha=.42)
            R.blend(f, self.end, 0, 0, R.ease((t - self.cuts[-1]) / .3))
            return f
        b = self.beats[i]
        f, credit = self.picture(t)
        elapsed = t - b["_start"]
        proof = self.proof and self.proof[0] == i and elapsed < min(PROOF, b["_dur"])
        if proof:
            dur = min(PROOF, b["_dur"])
            page = self.proof[1].frame(max(0., elapsed), dur, background=f)
            k = R.ease(elapsed / .25) * R.ease((dur - elapsed) / .25)
            f = page if k >= 1 else cv2.addWeighted(f, 1 - k, page, k, 0)
        f = cv2.multiply(f, grade(), scale=1 / 255)
        R.blend(f, self.head, LEFT - 8, 150)
        R.blend(f, self.logo, W - 84 - 60, 150, .95)
        groups = self.text[i]
        if groups:
            c = next((g for g in reversed(groups) if t >= g.times[0][0]), groups[0])
            if t >= c.times[0][0] - .02:
                y = min(BASE - c.h, 1180)
                bar = R.ease((t - c.times[0][0]) / .2)
                cv2.rectangle(f, (LEFT - 28, y + c.pad + 6), (LEFT - 20, y + c.pad + 6 + int((c.h - 2 * c.pad - 12) * bar)), ACCENT.get(self.story.get("domain"), ACCENT["AI"])[::-1], -1)
                c.draw(f, t, y, True)
        if credit:
            R.blend(f, file_label(credit), LEFT - 8, 1532)
        return f

"""Paint real footage as modern documentary anime.

No model and no licence limits: plain OpenCV, so the reels may earn money, and a normal GitHub runner is
quick enough. A frame goes through four steps:

1. Paint: every point takes the colour of its calmest side, so texture melts into brush strokes and edges stay sharp.
2. Light: soft steps of brightness, blue shadows, warm highlights and richer colour.
3. Line: thin dark lines where the drawing changes.
4. Glow: bright things bleed a little light.

Video is painted ten times a second and held in between, as hand-drawn animation is."""
import os
import re
from functools import lru_cache
import cv2
import numpy as np

STEP = 10                          # drawings per second
# Stories that stay with real pictures: grief, violence, votes and courts are never shown as a cartoon.
REAL = re.compile(r"\b(?:war|wars|warfare|attack\w*|strikes?|airstrikes?|bomb\w*|missiles?|troops|soldiers?|invasion|hostage\w*|ceasefire|"
                  r"kill\w*|dead|death\w*|dies|died|murder\w*|shooting\w*|shot|victims?|injur\w*|suicide|abuse\w*|rape\w*|assault\w*|"
                  r"earthquakes?|floods?|cyclones?|hurricanes?|wildfires?|tsunami|crash\w*|disasters?|famine|outbreak|epidemic|"
                  r"elections?|vot(?:e|es|ed|er|ers|ing)|ballots?|referendum|court|trial|verdict|arrest\w*|terror\w*|genocide|refugees?|protests?)\b", re.I)


def choose(story):
    """True when a new story should be drawn. NIS_ANIME: auto (every second calm AI and Trending story, so the two
    looks can be compared), all (every calm story, World news too) or off. Translations copy the answer."""
    mode = os.environ.get("NIS_ANIME", "").strip().lower() or "auto"
    if mode not in ("auto", "all") or story.get("domain") not in ("AI", "Trending", "World"):
        return False
    from .music import mood
    from .render import story_seed
    text = " ".join([story.get("title", ""), story.get("hook", "")] + [b["text"] for b in story["beats"]])
    if REAL.search(text) or mood(story) in ("sombre", "danger"):
        return False
    return mode == "all" or story["domain"] != "World" and story_seed(story) // 7 % 2 == 0


def strokes(img, r):
    """A soft Kuwahara filter: the average of eight neighbouring patches, weighted to the calmest ones."""
    f = img.astype(np.float32) / 255
    m = cv2.GaussianBlur(f, (0, 0), r * .5)
    v = cv2.GaussianBlur(f * f, (0, 0), r * .5) - m * m
    v = cv2.transform(v, np.float32([[1, 1, 1]]))
    h, w = v.shape[:2]
    p = r + 1
    m, v = (cv2.copyMakeBorder(x, p, p, p, p, cv2.BORDER_REFLECT) for x in (m, v))
    out, total = np.zeros_like(f), np.zeros((h, w), np.float32)
    d = round(r * .71)
    for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r), (d, d), (-d, d), (d, -d), (-d, -d)):
        at = np.s_[p + dy:p + dy + h, p + dx:p + dx + w]
        k = 1 / (4e-4 + np.maximum(v[at], 0))
        k = k * k; k = k * k
        total += k
        out += m[at] * k[..., None]
    return np.clip(out / total[..., None] * 255, 0, 255).astype(np.uint8)


@lru_cache(1)
def tables():
    """Brightness in soft steps, and the colour each brightness leans to."""
    x = np.arange(256, dtype=np.float32) / 255
    n = 8
    q = x * n
    base, part = np.floor(q), q - np.floor(q)
    steps = (base + 1 / (1 + np.exp(-(part - .5) * 9))) / n
    y = .60 * x + .40 * steps
    y = y - .045 * np.sin(2 * np.pi * y)                     # contrast
    light = np.clip(y * 255, 0, 255).astype(np.uint8)
    dark, high = np.clip(1 - x / .5, 0, 1) ** 1.3, np.clip((x - .55) / .45, 0, 1)
    b, g, r = x + .085 * dark - .035 * high, x + .012 * dark + .008 * high, x + .010 * dark + .035 * high
    tone = np.clip(np.dstack([b, g, r]) * 255, 0, 255).astype(np.uint8)
    rich = np.clip(255 * (x ** .80) * 1.04, 0, 255).astype(np.uint8)      # pale colours gain the most
    rich[:14] = np.linspace(0, rich[14], 14).astype(np.uint8)             # greys stay grey
    gold = np.interp(np.arange(256), [0, 17, 30, 42, 255], [0, 17, 21, 42, 255]).astype(np.uint8)    # lemon turns gold, which stays clean when darkened
    return light, tone, rich, gold


def lines(gray):
    """1 for paper, darker where a line is drawn."""
    g = gray.astype(np.float32) / 255
    a, b = cv2.GaussianBlur(g, (0, 0), .8), cv2.GaussianBlur(g, (0, 0), 1.5)
    d = (a - b) * 100 + .8
    return np.clip(1 + np.tanh(.75 * np.minimum(d, 0)), .22, 1).astype(np.float32)


def paint(img, size=None):
    """One drawing. Any size in, `size` (width, height) or the same size out."""
    h, w = img.shape[:2]
    out = size or (w, h)
    k = min(1., 1440 / max(h, w))
    s = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else img
    s = cv2.medianBlur(s, 3)
    fine = strokes(s, 3)
    # A broad brush for sky, walls and leaves; the fine one where there is detail to keep, such as windows and machinery.
    half = cv2.resize(fine, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    broad = cv2.resize(strokes(half, 3), (s.shape[1], s.shape[0]), interpolation=cv2.INTER_CUBIC)
    g = cv2.cvtColor(half, cv2.COLOR_BGR2GRAY).astype(np.float32)
    m = cv2.GaussianBlur(g, (0, 0), 6)
    busy = np.sqrt(np.maximum(cv2.GaussianBlur(g * g, (0, 0), 6) - m * m, 0))
    keep = cv2.resize(np.clip((busy - 5) / 16, 0, 1), (s.shape[1], s.shape[0]))[..., None]
    raw = s
    s = (broad * (1 - keep) + fine * keep).astype(np.uint8)
    gray = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
    spark = cv2.subtract(gray, cv2.GaussianBlur(gray, (0, 0), 5))         # lamps, stars and lit windows
    spark = np.clip((spark.astype(np.float32) - 26) / 40, 0, 1)[..., None]
    s = (s * (1 - spark) + raw * spark).astype(np.uint8)
    light, tone, rich, gold = tables()
    ink = lines(cv2.cvtColor(s, cv2.COLOR_BGR2GRAY))
    hsv = cv2.cvtColor(s, cv2.COLOR_BGR2HSV)
    hsv[..., 0], hsv[..., 1] = cv2.LUT(hsv[..., 0], gold), cv2.LUT(hsv[..., 1], rich)
    s = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    lab = cv2.cvtColor(s, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.LUT(lab[..., 0], light)
    s = cv2.LUT(cv2.cvtColor(lab, cv2.COLOR_LAB2BGR), tone)
    if (s.shape[1], s.shape[0]) != out:                      # lines are laid on at full size, so they stay crisp
        s, ink = cv2.resize(s, out, interpolation=cv2.INTER_CUBIC), cv2.resize(ink, out, interpolation=cv2.INTER_CUBIC)
    shade = np.dstack([.86 * ink + .14, .80 * ink + .20, .80 * ink + .20]).astype(np.float32)
    s = cv2.multiply(s, shade, dtype=cv2.CV_8U)
    small = cv2.resize(s, (max(1, out[0] // 8), max(1, out[1] // 8)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(cv2.subtract(small, (190, 185, 180, 0)), (0, 0), max(2., out[0] / 150))
    return cv2.addWeighted(s, 1, cv2.resize(small, out, interpolation=cv2.INTER_LINEAR), .4, 0)

"""Vertical AI explainers. Illustrations are separate from the cited source captures."""
from functools import lru_cache
from pathlib import Path
import copy
import math
import re
import cv2
import numpy as np
from . import render as R

W, H, FPS = R.W, R.H, R.FPS
# Colour is reserved for a single spoken word. Each white strip hugs its text.
PURPLE = (86, 59, 220)
ENDINGS = {
    "en": ("Which result should we look at more closely?", "What would you try first?", "Which part should we explain next?"),
    "hi": ("किस नतीजे के बारे में आप और जानना चाहेंगे?", "आप सबसे पहले क्या आज़माएँगे?", "अगली बार किस हिस्से को विस्तार से समझाएँ?"),
    "bn": ("কোন ফলাফল নিয়ে আরও জানতে চান?", "আপনি প্রথমে কী চেষ্টা করবেন?", "এর কোন দিকটা আরও বুঝতে চান?"),
}


SECTION_ENDINGS = {
    "sports": {
        "en": ("Who are you backing next?", "Which match should we follow next?", "What was the turning point for you?"),
        "hi": ("अगली बार आप किसके साथ हैं?", "अगला कौन सा मुक़ाबला देखें?", "आपके लिए सबसे अहम पल कौन सा था?"),
        "bn": ("এরপর আপনি কার পক্ষে?", "এরপর কোন ম্যাচটা দেখব?", "আপনার কাছে মোড় ঘোরানো মুহূর্ত কোনটা?"),
    },
    "learn": {
        "en": ("What should we explain next?", "Did you know how this works?", "Which machine should we open up next?"),
        "hi": ("अगली बार क्या समझाएँ?", "क्या आपको पता था यह कैसे काम करता है?", "अगली बार किस मशीन को समझें?"),
        "bn": ("পরের বার কী বোঝাব?", "এটা কীভাবে কাজ করে, আপনি কি জানতেন?", "পরের বার কোন যন্ত্রটা বোঝাব?"),
    },
    "ranking": {
        "en": ("Which AI do you use most?",) * 3, "hi": ("आप कौन सा AI सबसे ज़्यादा इस्तेमाल करते हैं?",) * 3, "bn": ("আপনি কোন AI সবচেয়ে বেশি ব্যবহার করেন?",) * 3,
    },
    "World": {
        "en": ("What should we follow next on this story?", "Which part of this should we explain next?", "Where should we look next?"),
        "hi": ("इस ख़बर में आगे हम किस पर नज़र रखें?", "इसका कौन सा हिस्सा अगली बार समझाएँ?", "आगे हम कहाँ देखें?"),
        "bn": ("এই খবরে এরপর আমরা কী দেখব?", "এর কোন অংশটা পরের বার বোঝাব?", "এরপর আমরা কোথায় নজর দেব?"),
    },
    "Trending": {
        "en": ("Would you try this project?", "Which repo should we explain next?", "What would you build with it?"),
        "hi": ("क्या आप यह प्रोजेक्ट आज़माएँगे?", "अगली बार कौन सा रिपॉज़िटरी समझाएँ?", "आप इससे क्या बनाएँगे?"),
        "bn": ("আপনি কি এই প্রজেক্টটা চেষ্টা করবেন?", "পরের বার কোন রিপোজিটরি বোঝাব?", "এটা দিয়ে আপনি কী বানাবেন?"),
    },
}


def closing(story, lang=None):
    """The question at the end of a reel. It is the same for a story every time."""
    lang = lang or story["lang"]
    key = next((t for t in ("learn", "ranking", "sports") if t in (story.get("topics") or [])[:2]), story.get("domain"))
    if key in SECTION_ENDINGS:
        return SECTION_ENDINGS[key][lang][R.story_seed(story) % 3]
    return ENDINGS[lang][0 if story.get("preprint") else 1 if "models" in story.get("topics", []) and "science" not in story["topics"] else 2]


def timed(story):
    """Give the editorial question its own audio and no fabricated evidence."""
    work = copy.deepcopy(story)
    close = dict(text=closing(story), question=True)
    if story["lang"] == "hi" and story["beats"][0].get("caption_en"):
        close["caption_en"] = closing(story, "en")
    work["beats"].append(close)
    audio, cuts, total = R.plan(work)
    return work, audio, cuts, total


def words(beat):
    timed_words = beat["_words"]
    if not beat.get("caption_en") or not timed_words:
        return timed_words
    # Match the checked English sentence to the duration of the Hindi line.
    tokens = beat["caption_en"].split()
    start, end = timed_words[0][1], timed_words[-1][2]
    edges = np.cumsum([0] + [len(t) + 2 for t in tokens])
    at = start + (end - start) * edges / edges[-1]
    return list(zip(tokens, at, at[1:]))


@lru_cache(100)
def ribbons(tokens, lang, active):
    tokens = tuple(t.upper() if lang == "en" else t for t in tokens)
    face, rows = R.fit_copy(" ".join(tokens), "cap", lang, 813, 2, 65)
    step = int(face.size * (1.31 if lang == "en" else 1.63))
    def paint(d):
        cursor = 0
        for i, line in enumerate(rows):
            y = step * i + 3
            left = 503 - round(face.getlength(line) / 2)
            d.rounded_rectangle((left - 18, y, 1006 - left + 18, y+step+3), 9, fill="white")
            bounds = d.textbbox((0, 0), line, font=face)
            base = y + (step - bounds[3] - bounds[1]) // 2 + 2
            for j, token in enumerate(line.split()):
                offset = face.getlength(" ".join(line.split()[:j]) + (" " if j else ""))
                d.text((left + offset, base), token, font=face, fill=PURPLE if cursor == active else (16, 16, 24))
                cursor += 1
    return R.text_layer(paint, W, len(rows) * step + 12, shadow=False)


class Field:
    """Project a rotating 3-D point cloud with depth, a soft halo and a dark lower third."""
    def __init__(self, seed, style):
        self.style = style
        rnd = np.random.default_rng(seed)
        n = 46000
        u, v, w = rnd.uniform(0, 1, (3, n)).astype('float32')
        a = math.tau * u
        if style == "cosmos":
            radius = v ** 1.7
            a = math.tau * np.floor(u*4)/4 + radius*7 + rnd.normal(0,.26,n) + .7*w
            x, y, z = radius*np.cos(a), radius*np.sin(a), rnd.normal(0,.038,n)*(.3+radius)
        elif style == "helix":
            z = 2*u-1
            a = z*5.4 + (v > .5)*math.pi
            radius = np.where(w < .77, .48 + .035*np.sin(a*15), .48*(w-.77)/.23)
            x, y = radius*np.cos(a), radius*np.sin(a)
        elif style == "iris":
            radius = .34 + .56*v + .025*np.cos(17*a)
            a = np.floor(a*50)/50 + v*.28
            x, y, z = radius*np.cos(a), radius*np.sin(a), .15*np.sin(5*a+8*v)
        else:
            # Curved filaments on a torus knot, with highlights at the folds.
            a = math.tau * np.floor(u*84)/84
            r = .27 + .08*np.sin(3*a)
            x = (.59 + r*np.cos(math.tau*v))*np.cos(a)
            y = (.59 + r*np.cos(math.tau*v))*np.sin(a)
            z = r*np.sin(math.tau*v) + .24*np.sin(3*a)
        self.points = (np.array([x,y,z]) + rnd.normal(0,.006,(3,n))).astype(np.float32)
        self.power = np.float32(12 + 120*w**7)
        self.star = rnd.integers(0, 540*960, 1600)
        self.starlight = rnd.integers(6, 104, len(self.star)).astype('uint8')
        y, x = np.mgrid[:960,:540]
        haze = np.exp(-((x-270)**2 + (y-387)**2) / 113000.)
        self.base = (haze * 30 + 4).astype('uint8')
        self.base.flat[self.star] = self.starlight
        colors = {
            'cosmos': ['030714','101d40','274bc2','7b9dfb','ffd0a9','fff9dd'],
            'amber': ['130707','401716','aa3421','ff7049','ffbb7e','fff6cb'],
            'helix': ['031419','05343f','006e7d','00c1bc','67f0d3','effffb'],
            'iris': ['0d0923','22194c','5924af','9458fa','e4abff','fff9fc'],
            'model': ['060818','111b43','1b52aa','368bf7','80e3fd','e7fffd']}
        ramp = np.array([list(bytes.fromhex(h))[::-1] for h in colors[style]])
        self.lut = np.uint8(np.stack([np.interp(np.arange(256),[0,34,68,116,177,255],v) for v in ramp.T],1)).reshape(-1,1,3)

    def frame(self, t, i):
        a = .20*t + i*.42
        ca, sa = math.cos(a), math.sin(a)
        b = 1.06+.18*math.sin(t*.8) if self.style=="cosmos" else 1.28 if self.style=="helix" else .36*math.sin(t*.75)
        cb, sb = math.cos(b), math.sin(b)
        x, y, z = self.points
        xx, yy = ca*x-sa*y, sa*x+ca*y
        scale = (301+24*math.sin(t*1.2+i))/(1 + .24*(sb*yy+cb*z))
        xx, yy = xx*scale, (cb*yy-sb*z)*scale
        x = np.int32(270+xx*.913+yy*.408)
        y = np.int32(391+yy*.913-xx*.408)
        ok = (x>=0)&(y>=0)&(x<540)&(y<960)
        ink = np.bincount(y[ok]*540+x[ok], self.power[ok], minlength=540*960).reshape(960,540)
        ink = cv2.convertScaleAbs(np.minimum(ink, 330),alpha=.72)
        blur = cv2.GaussianBlur(ink,(5,5),1.2)
        glow = cv2.GaussianBlur(cv2.resize(blur,(135,240),interpolation=cv2.INTER_AREA),(0,0),3)
        density = cv2.addWeighted(ink,.85,blur,.94,0)
        density = cv2.addWeighted(density,1.,cv2.resize(glow,(540,960)),1.45,0)
        col = cv2.applyColorMap(cv2.add(self.base,density),self.lut)
        return cv2.resize(col,(W,H),interpolation=cv2.INTER_LINEAR)


def subject(story):
    first = story["sources"][0]
    if story.get("domain") == "Trending":
        return first["title"].split(":")[0].strip()[:40] or "GitHub"
    if story.get("domain") == "World":
        return " · ".join(dict.fromkeys(s["publisher"] for s in story["sources"]))[:40]
    name = re.search(r"\b(?:GPT[-‑][\w.]+|ChatGPT|Claude(?: (?:Sonnet|Opus))?(?: [\d.]+)?|Gemini(?: [\d.]+)?|DeepSeek|Qwen\S*|Llama\S*|[A-Z][a-z]+[A-Z]\w+)", first["title"])
    if name:
        return name[0].replace('‑','-').strip('.')
    return {"medicine":"Medical AI", "science":"AI in science", "technology":"AI technology"}.get((story.get("topics") or [""])[0], first["publisher"])


def feature(text, label, size=119):
    f, rows = R.fit_copy(text, "cap", "en", 897, 2, size)
    step = round(f.size * 1.11)
    def draw(d):
        d.text((W//2,24), label.upper(), font=R.font("cap",32), anchor="mt", fill=(227,233,255))
        for i, line in enumerate(rows):
            d.text((W//2,85+i*step), line, font=f, fill="white", anchor="mt")
    return R.text_layer(draw,W,100+step*len(rows))


def byline(story, closing):
    src = story["sources"][0]
    line = src["publisher"] + ("   /   PREPRINT" if story.get("preprint") else "") + "   /   " + src["date"]
    if closing:
        line = f"Voice by {story.get('narrator') or 'Diya'}   /   NewsInShorts"
    face, _ = R.fit_copy(line, "cap", "en", 790, 1, 33)
    def paint(d):
        d.rectangle((0,0,round(face.getlength(line))+88,68),fill=(235,237,246,243))
        d.rectangle((0,0,10,68),fill=PURPLE)
        d.text((48,33),line,font=face,anchor="lm",fill=(19,24,51))
    return R.text_layer(paint,W,70,False)


class Reel:
    def __init__(self, story, root):
        self.kind = "ai"
        self.seed = R.story_seed(story)
        try:
            work, self.audio, self.cuts, self.total = timed(story)
        except Exception:
            if not story["voice"].endswith("Neural") or R.os.getenv("NIS_ONLINE_SPEECH") != "1":
                raise
            work, self.audio, self.cuts, self.total = timed(dict(story, voice=R.V.offline(story["voice"])))
        self.beats, story["narrator"] = work["beats"], work.get("narrator")
        self.lang = story["lang"]
        self.clips = [R.chunk(words(b),max_words=7,max_chars=39) for b in self.beats]
        self.badges = [byline(story,b) for b in (False, True)]
        self.clip, self.credit = R.footage.open_clip(story, Path(root))
        self.pages = {}
        topics = story.get("topics") or ["research"]
        publisher = story["sources"][0]["publisher"]
        style = "helix" if "medicine" in topics else "cosmos" if "science" in topics else "amber" if publisher=="Anthropic" else "iris" if "papers" in topics else "model"
        self.motion = Field(self.seed,style)
        tag = "arXiv  /  Preprint" if story.get("preprint") else publisher + "  /  " + {"World": "World affairs", "Trending": "Open source"}.get(story.get("domain"), "AI in science" if style == "cosmos" else "AI news")
        self.lead = feature(subject(story), tag)
        self.details = {}
        for i, b in enumerate(self.beats[1:-1],1):
            shot = b["shot"]
            if shot["type"] == "page" and (i%2 or i==len(self.beats)-2):
                self.pages[i] = R.PageShot(Path(root),dict(shot, quote=b["evidence"]["quote"]))
            else:
                number = re.search(r"(?<![\w.-])\d+(?:[.,]\d+)*(?:%|x| (?:seconds?|minutes?|hours?|days?|years?|times|points|attempts|percentage points))(?![\w.-])", b["evidence"]["quote"])
                if number:
                    self.details[i] = feature(number[0], "From the study" if story.get("preprint") else publisher, 115)
        self.end = R.end_layer(story)
        self.cover = self.frame(0)

    def frame(self, n):
        t = n / FPS
        i = sum(t >= c for c in self.cuts)
        f = self.motion.frame(t,i)
        if i == len(self.beats):
            R.blend(f, self.end, 0, 0)
            return f
        b = self.beats[i]
        elapsed, dur = max(0.,t-b["_start"]), b["_dur"]
        raw = self.clip.read(t) if self.clip else None
        if raw is not None:
            f = R.cover(raw)
        if i in self.pages:
            f = self.pages[i].frame(elapsed,dur,background=f)
        elif not i or i in self.details:
            layer = self.details.get(i,self.lead)
            R.blend(f,layer,0,302+round(28*(1-R.out_expo(elapsed/.44))))
        # Keep the picture and music rolling through the question.
        if b.get("question"):
            R.blend(f,self.lead,0,302)
        groups = self.clips[i]
        if groups:
            c = next((c for c in reversed(groups) if t >= c[0][1]),groups[0])
            current = max(0,sum(t>=w[1] for w in c)-1)
            lang = "en" if b.get("caption_en") else self.lang
            layer = ribbons(tuple(w[0] for w in c),lang,current)
            R.blend(f,layer,0,1336-layer.shape[0]//2)
        R.blend(f,self.badges[int(bool(b.get("question")))],0,1472)
        R.blend(f,R.logo_layer(78),W-139,145,.92)
        if raw is not None:
            R.blend(f,R.credit_layer(self.credit),0,1124)
        return f

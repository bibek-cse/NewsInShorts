"""Local neural narration (Kokoro) with word timings for captions."""
import re
from functools import lru_cache
import numpy as np
import soundfile as sf
import yaml
from . import ROOT, DATA

BLEND = {"af_sweet": [("af_heart", .62), ("af_bella", .38)], "hf_sweet": [("hf_alpha", .6), ("hf_beta", .25), ("af_heart", .15)]}     # softer than any single voice
SR = 24000
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
VOICES = {  # voice id -> (label, language)
    "af_sweet": ("Asha, sweet and warm female", "en-us"),
    "hf_sweet": ("Asha, sweet and warm female, Hindi", "hi"),
    "af_heart": ("Heart, warm female (US)", "en-us"),
    "am_michael": ("Michael, steady male (US)", "en-us"),
    "bm_george": ("George, documentary male (UK)", "en-gb"),
    "bf_emma": ("Emma, clear female (UK)", "en-gb"),
    "hf_alpha": ("Alpha, Hindi female", "hi"),
    "hm_omega": ("Omega, Hindi male", "hi"),
}


def _models():
    import os
    d = __import__("pathlib").Path(os.environ.get("KOKORO_DIR", DATA / "models"))
    d.mkdir(parents=True, exist_ok=True)
    for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        if not (d / name).exists():
            import httpx
            print(f"Downloading {name} (first run only)")
            tmp = d / (name + ".part")
            with httpx.stream("GET", BASE + name, follow_redirects=True, timeout=600) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_bytes(1 << 20):
                        f.write(chunk)
            tmp.rename(d / name)
    return str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin")


@lru_cache(1)
def _kokoro():
    from kokoro_onnx import Kokoro
    return Kokoro(*_models())


@lru_cache(8)
def style(voice):
    if voice not in BLEND:
        return voice
    return sum(_kokoro().get_voice_style(v) * w for v, w in BLEND[voice]).astype(np.float32)


@lru_cache(4)
def lexicon(hindi=False):
    p = ROOT / "config" / ("pronounce_hi.yaml" if hindi else "pronounce.yaml")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def spoken(word, hindi=False):
    """Spoken form of one written word, keeping its punctuation and possessive."""
    m = re.match(r"^(\W*)(.*?)((?:['’]s)?[^\w\u0900-\u097f]*)$", word, re.S)
    pre, core, post = m.groups()
    if "₹" in pre:
        return core.replace(",", "") + (" रुपये" if hindi else " rupees") + post
    return pre + str(lexicon(hindi).get(core, core)) + post


def _trim(a, thr=0.006, pad=0.03):
    idx = np.flatnonzero(np.abs(a) > thr)
    if not len(idx):
        return a
    p = int(pad * SR)
    return a[max(0, idx[0] - p): idx[-1] + p]


def narrate(text, voice, speed=1.0, gap=0.28):
    """Return (audio, [(word, start, end)]). Sentences are voiced whole, so intonation
    stays natural; each sentence start is exact and words inside are spaced by phoneme length."""
    lang = VOICES[voice][1]
    k = _kokoro()
    out, words, t = [], [], 0.0
    sents = [s for s in re.split(r"(?<=[.!?।])\s+", text.strip()) if s]
    for i, s in enumerate(sents):
        toks = s.split()
        hindi = lang == "hi"
        ph = re.sub(r"\([a-z\-]+\)", "", k.tokenizer.phonemize(" ".join(spoken(w, hindi) for w in toks), lang))     # drop language tags, or they are read aloud
        audio, _ = k.create(ph, voice=style(voice), speed=speed, lang=lang, is_phonemes=True)
        audio = _trim(np.asarray(audio, np.float32))
        weights = []
        for w in toks:
            n = len(re.sub(r"\([a-z\-]+\)| ", "", k.tokenizer.phonemize(spoken(w, hindi), lang))) + 0.8
            if re.search(r"[,;:–—]$", w):
                n += 4.5
            weights.append(n)
        dur = len(audio) / SR
        edges = np.concatenate([[0], np.cumsum(weights)]) / sum(weights) * dur
        words += [(w, t + edges[j], t + edges[j + 1]) for j, w in enumerate(toks)]
        out.append(audio)
        t += dur
        if i < len(sents) - 1:
            out.append(np.zeros(int(gap * SR), np.float32))
            t += gap
    return np.concatenate(out), words


def save(path, audio):
    sf.write(path, audio, SR)

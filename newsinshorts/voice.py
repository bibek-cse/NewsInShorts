"""Indian broadcast narration and local Kokoro voices with word timings for captions."""
import os
import re
from functools import lru_cache
import numpy as np
import soundfile as sf
import yaml
from . import ROOT, DATA

BLEND = {"af_sweet": [("af_heart", .62), ("af_bella", .38)], "hf_sweet": [("hf_alpha", .6), ("hf_beta", .25), ("af_heart", .15)]}     # softer than any single voice
SR = 24000
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
VOICES = {
    "en-IN-NeerjaNeural": ("Neerja, Indian English", "en-IN"),
    "hi-IN-SwaraNeural": ("Swara, Hindi", "hi"),
    "bn-IN-TanishaaNeural": ("Tanishaa, Bengali", "bn"),
    "bn-BD-NabanitaNeural": ("Nabanita, Bengali backup", "bn"),
    "en-IN-PrabhatNeural": ("Prabhat, Indian English", "en-IN"),
    "hi-IN-MadhurNeural": ("Madhur, Hindi", "hi"),
    "bn-BD-PradeepNeural": ("Pradeep, Bengali backup", "bn"),
    "bn-IN-BashkarNeural": ("Bashkar, Bengali", "bn"),  # voice id -> (label, language)
    "bf_emma": ("Emma, British English female", "en-gb"),
    "hf_beta": ("Diya, Hindi female", "hi"),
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
def narrator(lang):
    """The name in the credits: Emma speaks English, Diya speaks Hindi and Bengali."""
    return "Emma" if lang == "en" else "Diya"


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


def pause(sentence, base):
    """Small, repeatable differences between a question, a short line and a long one."""
    return base + (.09 if sentence.endswith("?") else .04 if len(sentence.split()) > 13 else 0) + (len(sentence) % 7 - 3) * .014


def delivery(text):
    """Phrase-level variation, with slower readings for dates and figures."""
    import hashlib
    a, b = hashlib.blake2s(text.encode(), digest_size=2).digest()
    pace = 1 + (a / 255 - .5) * .055
    if re.search(r"\d", text):
        pace -= .035
    pitch = (b / 255 - .5) * .68 + (.32 if text.endswith("?") else 0)
    return pace, pitch


def broadcast(text, voice, speed, gap):
    import edge_tts
    import subprocess
    import tempfile
    from pathlib import Path
    audio, words = [], []
    offset = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "speech.mp3"
        for i, sentence in enumerate(re.split(r"(?<=[.!?।])\s+", text.strip())):
            if i:
                silence = np.zeros(round(pause(previous, gap) * SR), np.float32)
                audio.append(silence)
                offset += len(silence)
            previous = sentence
            pace, semitones = delivery(sentence)
            rate = round(100 * (speed * pace - 1))
            pitch = round(205 * (2 ** (semitones / 12) - 1))
            if voice == "local-bn":
                path = Path(tmp) / "speech.wav"
                subprocess.run(["espeak-ng", "-v", "bn+f3", "-p", str(48 + pitch),
                                "-s", str(round(155 * (1 + rate / 100))), "-w", str(path), "--stdin"],
                               input=sentence.encode("utf-8"), check=True, timeout=25)
            else:
                edge_tts.Communicate(sentence, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz",
                                     connect_timeout=8, receive_timeout=20).save_sync(str(path))
            raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(path),
                                           "-ar", str(SR), "-ac", "1", "-f", "f32le", "-"])
            a = _trim(np.frombuffer(raw, dtype="<f4"))
            if not len(a):
                raise ValueError("Empty voice track")
            tokens = sentence.split()
            weights = [len(w) + 2 + (4 if w.endswith((",", ":", ";")) else 0) for w in tokens]
            edges = (offset + np.cumsum([0] + weights) / sum(weights) * len(a)) / SR
            words.extend(zip(tokens, edges, edges[1:]))
            audio.append(a)
            offset += len(a)
    return np.concatenate(audio), words


def narrate(text, voice, speed=1.0, gap=0.28):
    """Return (audio, [(word, start, end)]). Sentences are voiced whole, so intonation
    stays natural; each sentence start is exact and words inside are spaced by phoneme length."""
    if voice.endswith("Neural"):
        if os.environ.get("NIS_ONLINE_SPEECH") == "1":
            return broadcast(text, voice, speed, gap)
        if voice.startswith("bn-"):
            return broadcast(text, "local-bn", speed, gap)
        voice = {"hi-IN-SwaraNeural": "hf_beta", "en-IN-NeerjaNeural": "bf_emma"}.get(
            voice, "hm_omega" if voice.startswith("hi-") else "bm_george")
    lang = VOICES[voice][1]
    k = _kokoro()
    out, words, t = [], [], 0.0
    sents = [s for s in re.split(r"(?<=[.!?।])\s+", text.strip()) if s]
    for i, s in enumerate(sents):
        toks = s.split()
        hindi = lang == "hi"
        ph = re.sub(r"\([a-z\-]+\)", "", k.tokenizer.phonemize(" ".join(spoken(w, hindi) for w in toks), lang))     # drop language tags, or they are read aloud
        pace, semitones = delivery(s)
        # Small phrase-level pitch offsets preserve the neural voice's own contour.
        ratio = 2 ** (semitones / 12)
        audio, _ = k.create(ph, voice=style(voice), speed=speed * pace / ratio, lang=lang, is_phonemes=True)
        audio = np.interp(np.arange(0, len(audio), ratio), np.arange(len(audio)), audio)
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
            out.append(np.zeros(round(pause(s, gap) * SR), np.float32))
            t += len(out[-1]) / SR
    return np.concatenate(out), words


def save(path, audio):
    sf.write(path, audio, SR)

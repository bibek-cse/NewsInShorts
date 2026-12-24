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
    "en-US-EmmaMultilingualNeural": ("Emma, natural documentary English", "en-us"),
    "en-US-AndrewMultilingualNeural": ("Andrew, natural documentary English, male", "en-us"),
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
    """Channel narrator credit, independent of the speech engine."""
    return "Diya"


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
    """Hold a question or a short statement. Connect clauses without a hard stop."""
    line = sentence.rstrip(' ”’"')
    if line.endswith((",", ":", "—", "–")):
        return min(.22, base)
    if line.endswith(("?", "？")):
        return base + .13
    return base + (.07 if len(line.split()) <= 5 else 0)


def delivery(text):
    """Steady register. Slow down for figures and let the engine shape intonation."""
    pace = .96 if re.search(r"\d", text) else .98 if len(text.split()) <= 5 else 1.
    if text.rstrip().endswith(("?", "？")):
        pace = .95
    return pace, 0.


def sentences(text):
    # Avoid resetting the voice inside names, initials or common abbreviations.
    out = []
    for line in re.split(r"(?<=[.!?।])\s+", text.strip()):
        if out and re.search(r"(?:\b(?:Dr|Mr|Mrs|Ms|Prof|St|No|Rs)|\b[A-Z]|(?:[A-Z]\.)+[A-Z])\.$", out[-1]):
            out[-1] += " " + line
        elif line:
            out.append(line)
    if not out:
        raise ValueError("Empty narration")
    return out


def beat_timing(index, count):
    """A measured lead, connected middle and a deliberate close."""
    if index == 0:
        return .96, .62
    if index == count - 1:
        return .95, .58
    return 1., .38


def offline(voice):
    if voice.startswith("bn-"):
        return "local-bn"
    return {"hi-IN-SwaraNeural": "hf_beta", "en-IN-NeerjaNeural": "bf_emma", "en-US-EmmaMultilingualNeural": "bf_emma"}.get(
        voice, "hm_omega" if voice.startswith("hi-") else "bm_george")


def align(tokens, marks, total, lead):
    """Word times from the engine's own word marks. Its words are cut differently ("5.2", "GPT-6"), so both
    are laid along the letters of the sentence. None when they do not cover the same letters."""
    plain = lambda x: len(re.sub(r"[\W_]+", "", x)) or 1
    have, want = sum(plain(m[0]) for m in marks), sum(plain(t) for t in tokens)
    if not marks or abs(have - want) > max(2, .12 * want):
        return None
    at, xs, ts = 0, [], []
    for word, start, length in marks:
        xs += [at / have, (at + plain(word)) / have - 1e-6]
        ts += [start - lead, start + length - lead]
        at += plain(word)
    edges = np.cumsum([0] + [plain(t) for t in tokens]) / want
    starts = np.clip(np.interp(edges[:-1] + 1e-6, xs, ts), 0, total)
    ends = np.clip(np.interp(edges[1:] - 2e-6, xs, ts), 0, total)
    return list(zip(starts.tolist(), np.maximum(ends, starts + .02).tolist()))


def broadcast(text, voice, speed, gap):
    if voice != "local-bn":
        import edge_tts
    import subprocess
    import tempfile
    from pathlib import Path
    audio, words = [], []
    offset = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "speech.mp3"
        for i, sentence in enumerate(sentences(text)):
            marks = []
            if i:
                silence = np.zeros(round(pause(previous, gap) * SR), np.float32)
                audio.append(silence)
                offset += len(silence)
            previous = sentence
            pace, _ = delivery(sentence)
            rate = round(100 * (speed * pace - 1))
            pitch = -4 if voice in {"en-IN-NeerjaNeural", "hi-IN-SwaraNeural", "bn-IN-TanishaaNeural"} else 0
            if voice == "local-bn":
                path = Path(tmp) / "speech.wav"
                subprocess.run(["espeak-ng", "-v", "bn+f3", "-p", str(48 + pitch),
                                "-s", str(round(155 * (1 + rate / 100))), "-w", str(path), "--stdin"],
                               input=sentence.encode("utf-8"), check=True, timeout=25)
            else:
                import time
                for attempt in range(2):
                    try:
                        marks = []
                        with open(path, "wb") as out:
                            for part in edge_tts.Communicate(sentence, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz", boundary="WordBoundary",
                                                             connect_timeout=8, receive_timeout=20).stream_sync():
                                if part["type"] == "audio":
                                    out.write(part["data"])
                                elif part["type"] == "WordBoundary":
                                    marks.append((part["text"], part["offset"] / 1e7, part["duration"] / 1e7))
                        break
                    except Exception:
                        if attempt:
                            raise
                        time.sleep(1)
            raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(path),
                                           "-ar", str(SR), "-ac", "1", "-f", "f32le", "-"])
            whole = np.frombuffer(raw, dtype="<f4")
            loud = np.flatnonzero(np.abs(whole) > .006)
            lead = max(0, loud[0] / SR - .03) if len(loud) else 0
            a = _trim(whole)
            if not len(a):
                raise ValueError("Empty voice track")
            tokens = sentence.split()
            weights = [len(w) + 2 + (4 if w.endswith((",", ":", ";")) else 0) for w in tokens]
            edges = (offset + np.cumsum([0] + weights) / sum(weights) * len(a)) / SR
            exact = align(tokens, marks, len(a) / SR, lead)
            words.extend([(w, offset / SR + s, offset / SR + e) for w, (s, e) in zip(tokens, exact)] if exact else zip(tokens, edges, edges[1:]))
            audio.append(a)
            offset += len(a)
    return np.concatenate(audio), words


def narrate(text, voice, speed=1.0, gap=0.34):
    """Return (audio, [(word, start, end)]). Sentences are voiced whole, so intonation
    stays natural; each sentence start is exact and words inside are spaced by phoneme length."""
    if voice.endswith("Neural"):
        if os.environ.get("NIS_ONLINE_SPEECH") == "1":
            return broadcast(text, voice, speed, gap)
        voice = offline(voice)
    if voice == "local-bn":
        return broadcast(text, voice, speed, gap)
    lang = VOICES[voice][1]
    k = _kokoro()
    out, words, t = [], [], 0.0
    sents = sentences(text)
    hindi = lang == "hi"
    for i, s in enumerate(sents):
        pace, _ = delivery(s)
        toks = s.split()
        ph = re.sub(r"\([a-z\-]+\)", "", k.tokenizer.phonemize(" ".join(spoken(w, hindi) for w in toks), lang))     # drop language tags, or they are read aloud
        audio, _ = k.create(ph, voice=style(voice), speed=speed * pace, lang=lang, is_phonemes=True)
        audio = _trim(np.asarray(audio, np.float32))
        weights = [len(re.sub(r"\([a-z\-]+\)| ", "", k.tokenizer.phonemize(spoken(w, hindi), lang))) + 0.8 for w in toks]
        dur = len(audio) / SR
        edges = np.concatenate([[0], np.cumsum(weights)]) / sum(weights) * dur
        words += [(w, t + edges[q], t + edges[q + 1]) for q, w in enumerate(toks)]
        out.append(audio)
        t += dur
        if i < len(sents) - 1:
            out.append(np.zeros(round(pause(s, gap) * SR), np.float32))
            t += len(out[-1]) / SR
    return np.concatenate(out), words


def save(path, audio):
    sf.write(path, audio, SR)

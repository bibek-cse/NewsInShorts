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


# The channel has one narrator, Diya. Every reel uses her voice for its language, whatever it is about.
DIYA = {"en": "en-US-EmmaMultilingualNeural", "hi": "hi-IN-SwaraNeural", "bn": "bn-IN-TanishaaNeural"}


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


# The delivery: a measured pace, breaths inside long sentences, and silences that are never all the same.
TURN = {"but", "however", "yet", "still", "instead", "meanwhile", "now", "then", "लेकिन", "मगर", "हालांकि", "वहीं", "अब", "फिर", "কিন্তু", "তবে", "এখন", "তারপর"}
BEFORE = {"but": 3, "because": 3, "while": 3, "although": 3, "unless": 3, "which": 2, "where": 2, "when": 2, "until": 2, "despite": 2, "and": 2,
          "लेकिन": 3, "क्योंकि": 3, "जबकि": 3, "ताकि": 3, "जिससे": 3, "जिसमें": 3, "जिसका": 2, "जिसे": 2, "जिसके": 2, "और": 2,
          "কিন্তু": 3, "কারণ": 3, "যাতে": 3, "যখন": 2, "যেখানে": 2, "যার": 2, "যা": 2, "এবং": 2}
LIGHT = {"after", "before", "with", "during", "following", "against", "through", "without", "under", "since"}      # only in a very long phrase
HELD = {"a", "an", "the", "of", "in", "for", "to", "with", "by", "from", "on", "at", "as", "is", "are", "was", "were", "be", "been", "and", "or", "not",
        "both", "between", "than", "even", "just", "only", "those", "people", "और", "एवं", "এবং"}                                        # never cut off from the next word


def wobble(text, spread):
    """A small steady difference between lines: the same line always gets the same one."""
    import zlib
    return ((zlib.crc32(text.encode("utf-8")) % 1000) / 999 * 2 - 1) * spread


def bare(word):
    return word.strip(" ,.;:!?।\"'“”‘’()").lower()


def pause(sentence, base, following=""):
    """The silence after a line. Longer after a question, a figure or a short statement, and before a turn in the story."""
    line = sentence.rstrip(' ”’"')
    if line.endswith((",", ":", "—", "–")):
        return min(.3, base)
    if line.endswith(("?", "？")):
        base += .24
    elif len(line.split()) <= 5:
        base += .12
    elif re.search(r"\d", line):
        base += .1                                     # a number needs a moment to land
    if following and bare(following.split()[0]) in TURN:
        base += .16
    return base * (1 + wobble(sentence, .17))


def delivery(text):
    """Slower for figures, long names and long sentences. Never two lines at exactly one speed."""
    words = text.split()
    pace = .955 if re.search(r"\d", text) else 1.
    if text.rstrip().endswith(("?", "？")):
        pace = .95
    if len(words) > 13:
        pace -= .02
    if words and re.search(r"[A-Za-z]", text) and sum(map(len, words)) / len(words) > 6.4:      # heavy words need more time
        pace -= .02
    return pace + wobble(text, .012), 0.


def breaths(tokens):
    """The words after which a speaker would take a short breath, where the sentence has no comma of its own."""
    out = set()
    def cut(a, z):
        size = z - a
        if size < 9:
            return
        best = None
        for i in range(a + 3, z - 2):                       # at least three words on both sides
            word, prev = bare(tokens[i]), bare(tokens[i - 1])
            weight = BEFORE.get(word, 1 if size >= 12 and word in LIGHT else 0)
            if not weight or prev in HELD or word in ("and", "और", "এবং") and (i - a < 4 or z - i < 4):
                continue
            if word in ("and", "और", "এবং"):                   # "between A and B" and two names belong together
                near = {bare(w) for w in tokens[max(a, i - 6):i]}
                after = [bare(w) for w in tokens[i + 1:i + 6]]
                if near & {"between", "both"} or {"बीच", "मध्य", "মধ্যে", "মধ্যকার"} & set(after) or tokens[i - 1][:1].isupper() and tokens[i + 1][:1].isupper():
                    continue
            score = weight - 3 * abs((i - a) / size - .5)
            if best is None or score > best[0]:
                best = (score, i)
        if best:
            out.add(best[1] - 1)
            cut(a, best[1])
            cut(best[1], z)
    a = 0
    for i, w in enumerate(tokens):
        if w[-1] in ",;:—–" or w in ("-", "—", "–") or i == len(tokens) - 1:
            cut(a, i + 1)
            a = i + 1
    return out


def settle(audio, words, stops):
    """Lengthen the quiet moments a sentence already has at its commas, by different amounts. The voice itself is never cut."""
    frame = SR // 100
    level = np.sqrt((audio[: len(audio) // frame * frame].reshape(-1, frame) ** 2).mean(axis=1)) if len(audio) >= frame else np.zeros(0)
    if not len(level):
        return audio, words
    quiet = level < max(.004, .06 * float(np.percentile(level, 90)))
    words = [list(w) for w in words]
    last = -9
    for i in sorted(stops, reverse=True):
        if i + 1 >= len(words):
            continue
        a, z = int(max(0, words[i][2] - .16) * 100), int((words[i + 1][1] + .16) * 100) + 1
        run, best = 0, (0, 0)
        for k in range(a, min(z, len(quiet))):
            run = run + 1 if quiet[k] else 0
            best = max(best, (run, k))
        if best[0] < 4:                                      # no real gap here: leave the phrase alone
            continue
        list_item = last - i <= 3 if last > 0 else False      # "rapid, blitz and classic" stays connected
        last = i
        want = (.2 if list_item else .34) * (1 + wobble(" ".join(w[0] for w in words[: i + 2]), .25))
        extra = want - best[0] / 100
        if extra <= .02:
            continue
        at = (best[1] - best[0] // 2) * frame
        audio = np.concatenate([audio[:at], np.zeros(round(extra * SR), np.float32), audio[at:]])
        for k, w in enumerate(words):
            if k > i:
                w[1] += extra
                w[2] += extra
    return audio, [tuple(w) for w in words]


def sentences(text):
    # Avoid resetting the voice inside names, initials or common abbreviations.
    out = []
    for line in re.split(r"(?<=[.!?।])\s+|(?<=[.!?।][\"”’])\s+(?![a-z])", text.strip()):
        if out and re.search(r"(?:\b(?:Dr|Mr|Mrs|Ms|Prof|St|No|Rs)|\b[A-Z]|(?:[A-Z]\.)+[A-Z])\.$", out[-1]):
            out[-1] += " " + line
        elif line:
            out.append(line)
    if not out:
        raise ValueError("Empty narration")
    return out


def beat_timing(index, count):
    """(pace, silence after the line). The middle carries the facts, so it is as slow as the opening and closing lines."""
    if index == 0:
        return .92, .8
    if index == count - 1:
        return .89, .62
    if index == count - 2:
        return .9, .82                                   # a held breath before the last line
    return (.9, .56) if index % 2 else (.885, .7)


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


def broadcast(text, voice, speed, gap, old=None):
    if voice != "local-bn":
        import edge_tts
    import subprocess
    import tempfile
    from pathlib import Path
    audio, words = [], []
    offset = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "speech.mp3"
        lines = sentences(text)
        for i, sentence in enumerate(lines):
            marks = []
            if i:
                silence = np.zeros(round((old or HERE).pause(previous, gap, sentence) * SR), np.float32)
                audio.append(silence)
                offset += len(silence)
            previous = sentence
            pace, _ = (old or HERE).delivery(sentence)
            tokens = sentence.split()
            rest = set() if old else breaths(tokens)
            said = " ".join(w + "," if k in rest else w for k, w in enumerate(tokens))
            rate = round(100 * (speed * pace - 1))
            pitch = -4 if voice in {"en-IN-NeerjaNeural", "hi-IN-SwaraNeural", "bn-IN-TanishaaNeural"} else 0
            if voice == "local-bn":
                path = Path(tmp) / "speech.wav"
                subprocess.run(["espeak-ng", "-v", "bn+f3", "-p", str(48 + pitch),
                                "-s", str(round(155 * (1 + rate / 100))), "-w", str(path), "--stdin"],
                               input=said.encode("utf-8"), check=True, timeout=25)
            else:
                import time
                for wait in (1, 5, 15, 40, None):          # Diya's own voice is worth a minute: the spare voice sounds like someone else
                    try:
                        marks = []
                        with open(path, "wb") as out:
                            for part in edge_tts.Communicate(said, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz", boundary="WordBoundary",
                                                             connect_timeout=8, receive_timeout=20).stream_sync():
                                if part["type"] == "audio":
                                    out.write(part["data"])
                                elif part["type"] == "WordBoundary":
                                    marks.append((part["text"], part["offset"] / 1e7, part["duration"] / 1e7))
                        break
                    except Exception:
                        if wait is None:
                            raise
                        time.sleep(wait)
            raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(path),
                                           "-ar", str(SR), "-ac", "1", "-f", "f32le", "-"])
            whole = np.frombuffer(raw, dtype="<f4")
            loud = np.flatnonzero(np.abs(whole) > .006)
            lead = max(0, loud[0] / SR - .03) if len(loud) else 0
            a = _trim(whole)
            if not len(a):
                raise ValueError("Empty voice track")
            weights = [len(w) + 2 + (4 if w.endswith((",", ":", ";")) else 0) for w in tokens]
            edges = np.cumsum([0] + weights) / sum(weights) * len(a) / SR
            exact = align(tokens, marks, len(a) / SR, lead)
            timed = [(w, s, e) for w, (s, e) in zip(tokens, exact)] if exact else list(zip(tokens, edges, edges[1:]))
            if not old:
                a, timed = settle(a, timed, rest | commas(tokens))
            words.extend((w, offset / SR + s, offset / SR + e) for w, s, e in timed)
            audio.append(a)
            offset += len(a)
    return np.concatenate(audio), words


def commas(tokens):
    return {i for i, w in enumerate(tokens[:-1]) if w[-1] in ",;:—–"}


def narrate(text, voice, speed=1.0, gap=0.42, old=None):
    """Return (audio, [(word, start, end)]). Sentences are voiced whole, so intonation
    stays natural; each sentence start is exact and words inside are spaced by phoneme length."""
    if voice.endswith("Neural"):
        if os.environ.get("NIS_ONLINE_SPEECH") == "1":
            return broadcast(text, voice, speed, gap, old)
        voice = offline(voice)
    if voice == "local-bn":
        return broadcast(text, voice, speed, gap, old)
    lang = VOICES[voice][1]
    k = _kokoro()
    out, words, t = [], [], 0.0
    sents = sentences(text)
    hindi = lang == "hi"
    for i, s in enumerate(sents):
        pace, _ = delivery(s)
        toks = s.split()
        rest = breaths(toks)
        ph = re.sub(r"\([a-z\-]+\)", "", k.tokenizer.phonemize(" ".join(spoken(w, hindi) + ("," if q in rest else "") for q, w in enumerate(toks)), lang))     # drop language tags, or they are read aloud
        audio, _ = k.create(ph, voice=style(voice), speed=speed * pace, lang=lang, is_phonemes=True)
        audio = _trim(np.asarray(audio, np.float32))
        weights = [len(re.sub(r"\([a-z\-]+\)| ", "", k.tokenizer.phonemize(spoken(w, hindi), lang))) + 0.8 for w in toks]
        dur = len(audio) / SR
        edges = np.concatenate([[0], np.cumsum(weights)]) / sum(weights) * dur
        audio, timed = settle(audio, [(w, edges[q], edges[q + 1]) for q, w in enumerate(toks)], rest | commas(toks))
        words += [(w, t + a, t + e) for w, a, e in timed]
        out.append(audio)
        t += len(audio) / SR
        if i < len(sents) - 1:
            out.append(np.zeros(round(pause(s, gap, sents[i + 1]) * SR), np.float32))
            t += len(out[-1]) / SR
    return np.concatenate(out), words


def save(path, audio):
    sf.write(path, audio, SR)


HERE = __import__("sys").modules[__name__]

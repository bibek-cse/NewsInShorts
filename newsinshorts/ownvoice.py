"""The owner's own voice for some Shorts, alone or sharing the lines with Diya. How it is set up: docs/MY-VOICE.md.

The cloning model lives in its own Python environment and gets nothing but the sentences and the sample: no upload
keys and no tokens. Every line comes back watermarked and checked. A line that fails a check is read by Diya."""
import json
import os
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
import numpy as np
import soundfile as sf
import yaml
from . import ROOT, spell

SAMPLE = os.environ.pop("VOICE_REFERENCE", "").strip()      # taken out at once, so no browser or other program started later can see it
PROBLEM = ""


def unpack(text):
    """(sample, problem). The pasted text is "NIS1:<length>:<sample>", so a paste that was cut short is noticed at once."""
    text = "".join(text.split())
    if not text.startswith("NIS1:"):
        return text, ""
    _, size, sample = (text.split(":", 2) + ["", ""])[:3]
    if size.isdigit() and len(sample) == int(size):
        return sample, ""
    return "", f"The VOICE_REFERENCE secret holds {len(sample)} of {size or '?'} characters. Copy the whole text again and replace the secret."


SAMPLE, PROBLEM = unpack(SAMPLE)
if PROBLEM:
    print("::error::" + PROBLEM)
WORKER = ROOT / "tools" / "clone_voice.py"
DONE = {}                                                   # (sentence, language, speed): audio, for when the other voice has to be made again


@lru_cache(1)
def settings():
    return yaml.safe_load((ROOT / "config" / "my_voice.yaml").read_text(encoding="utf-8"))


def mode():
    return (os.environ.get("NIS_MY_VOICE") or settings()["mode"]).strip().lower()


def python():
    return Path(os.environ.get("NIS_CLONE_PYTHON") or Path.home() / "voice-env" / "bin" / "python")


def ready(lang):
    return bool(SAMPLE) and mode() in ("auto", "solo", "mix") and lang in settings()["languages"] and python().exists()


def choose(story):
    """solo, mix or None. The same story always gets the same answer, in every language."""
    from .render import story_seed
    if mode() in ("solo", "mix"):
        return mode()
    roll = story_seed(story) // 7 % 100
    return "solo" if roll < settings()["solo"] else "mix" if roll < settings()["solo"] + settings()["mix"] else None


def lines_for(kind, count):
    """Which lines are his. In a mix he opens and closes, and the middle changes hands every two lines."""
    if kind == "solo":
        return set(range(count))
    return {i for i in range(count) if i in (0, count - 1) or (i - 1) // 2 % 2} if kind == "mix" else set()


def clone(jobs, log=print):
    """{key: result with its audio} for jobs of (sentence, language, speed). Lines that fail are left out."""
    todo = [j for j in dict.fromkeys(jobs) if j not in DONE]
    if todo:
        s = settings()
        with tempfile.TemporaryDirectory() as tmp:
            order = dict(reference=SAMPLE, out=tmp, minutes=s["minutes"], likeness=s["likeness"], heard=s["heard"],
                         lines=[dict(id=i, text=t, lang=l, speed=v) for i, (t, l, v) in enumerate(todo)])
            clean = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "HF_HOME", "SSL_CERT_FILE", "HTTPS_PROXY") if k in os.environ}
            p = subprocess.run([str(python()), "-I", str(WORKER)], input=json.dumps(order), text=True, env=clean, cwd=tmp,
                               stdout=subprocess.PIPE, timeout=s["minutes"] * 60 + 600)
            report = Path(tmp) / "report.json"
            if p.returncode or not report.exists():
                raise RuntimeError("The cloning model stopped")
            for r in json.loads(report.read_text(encoding="utf-8")):
                log(f"My voice, line {r['id'] + 1}: {'ok' if r['ok'] else 'left to Diya'} (like him {r['likeness']:.2f}, heard {r['heard']:.2f}, {r['tries']} tries, {r['took']:.0f} s)")
                if r["ok"]:
                    audio, rate = sf.read(Path(tmp) / f"{r['id']}.wav", dtype="float32")
                    assert rate == 24000
                    DONE[todo[r["id"]]] = audio
    return {j: DONE[j] for j in jobs if j in DONE}


def level(audio):
    """Loudness of the spoken parts only."""
    frame = np.sqrt((audio[: len(audio) // 480 * 480].reshape(-1, 480) ** 2).mean(1)) if len(audio) >= 480 else np.zeros(1)
    loud = frame[frame > .01]
    return float(np.sqrt((loud ** 2).mean())) if len(loud) else 0.


def cast(story, paces):
    """{line: (audio, word times)} for the lines he reads. Empty when this Short belongs to Diya or anything goes wrong."""
    lang = story.get("lang", "en")
    try:
        mine = lines_for(choose(story), len(story["beats"])) if ready(lang) else set()
        if not mine:
            return {}
        from . import voice as V
        plans = {}
        for i in sorted(mine):
            rows = []
            for sentence in V.sentences(story["beats"][i]["text"]):
                tokens = sentence.split()
                rest = V.breaths(tokens)
                said = " ".join(V.spoken(w, lang == "hi") + ("," if k in rest else "") for k, w in enumerate(tokens))
                rows.append((sentence, tokens, rest, (spell.words(said, lang), lang, round(min(1., max(.88, paces[i] * V.delivery(sentence)[0])), 3))))
            plans[i] = rows
        made, out = clone([r[3] for rows in plans.values() for r in rows]), {}
        for i, rows in plans.items():
            if any(r[3] not in made for r in rows):
                continue
            audio, timed, at, before = [], [], 0, None
            for sentence, tokens, rest, job in rows:
                if before:
                    audio.append(np.zeros(round(V.pause(before, .42, sentence) * V.SR), np.float32))
                    at += len(audio[-1])
                a = V._trim(made[job])
                edges = np.cumsum([0] + [len(w) + 2 + (4 if w.endswith((",", ":", ";")) else 0) for w in tokens])
                edges = edges / edges[-1] * len(a) / V.SR
                a, words = V.settle(a, list(zip(tokens, edges, edges[1:])), rest | V.commas(tokens))
                timed += [(w, at / V.SR + s, at / V.SR + e) for w, s, e in words]
                audio.append(a)
                at, before = at + len(a), sentence
            out[i] = (np.concatenate(audio), timed)
        return out
    except Exception as exc:
        print("::warning::My voice was not used:", type(exc).__name__, str(exc)[:160])
        return {}


def credit(own, count):
    """The name in "Voice by ..." for what was really used."""
    name = settings()["credit"]
    return "Diya" if not own else name if len(own) == count else f"Diya and {name}"

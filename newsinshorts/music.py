"""Which instrumental runs under a reel. A story with a strong mood gets a licensed track that fits it, some of them
slowed down; every other story keeps the original score. The choice is made once per story, so all languages share it."""
import random
import re
import subprocess
from functools import lru_cache
import numpy as np
import yaml
from . import ROOT
SR = 48000
W = lambda s: re.compile(r"\b(?:" + s + r")\b", re.I)
# Checked in this order. People come first: a story about deaths never gets exciting music.
SOMBRE = W(r"kill\w*|dead|dies|died|deaths?|death toll|funeral|mourn\w*|tragedy|famine|massacre|victims?|casualt\w+|wounded|earthquake|flood\w*|cyclone|crash(?:es|ed)?")
DANGER = W(r"cyber\w*|hack\w*|malware|ransomware|phishing|breach\w*|spy\w*|espionage|surveillance|deepfakes?|scams?|fraud|leak\w*|vulnerabilit\w+|jailbreak\w*|"
           r"missiles?|nuclear (?:weapon|test|threat)s?|warships?|military|troops|sanctions?|invasion|threat\w*|warns?|crackdown|rogue")
AURA = W(r"champions?|championship|wins?|won|title|gold medal|record|undefeated|dominat\w+|beats?|outperform\w*|surpass\w*|overtak\w*|race|rivals?|"
         r"most powerful|flagship|top spot|number one|no\. ?1|world.?s (?:first|fastest|largest|most)")


def mood(story):
    """danger, aura, sport, curious, sombre, or None for the usual uplifting score."""
    topics = story.get("topics") or []
    head = " ".join([story.get("title", ""), story["hook"]])
    body = " ".join(b["text"] for b in story["beats"])
    if topics[:1] == ["learn"]:
        return "danger" if DANGER.search(head) else "curious"
    if topics[:1] == ["ranking"]:
        return "aura"
    if SOMBRE.search(head) or len(SOMBRE.findall(body)) >= 2:
        return "sombre"
    if "sports" in topics:
        return "aura" if AURA.search(head) else "sport"
    if DANGER.search(head) or len(DANGER.findall(body)) >= 3:
        return "danger"
    return "aura" if story.get("domain") != "World" and AURA.search(head) else None


@lru_cache(1)
def library():
    return yaml.safe_load((ROOT / "config" / "music.yaml").read_text(encoding="utf-8"))


def choose(story, seed):
    """The credit entry for the story, or None."""
    name = mood(story)
    if not name:
        return None
    lib = library()
    track = random.Random(seed).choice(lib["moods"][name])
    return dict(title=track["title"], speed=track["speed"], mood=name, artist=lib["artist"], licence=lib["licence"], link=lib["link"])


def credit(m):
    return f'Music: "{m["title"]}" by {m["artist"]}{", slowed" if m.get("speed", 1) < 1 else ""}. {m["licence"]} {m["link"]}'


def bed(m, seconds):
    """The track as a stereo bed of the wanted length, at the same loudness as the original score or a little above."""
    path = ROOT / "assets" / "music" / (m["title"].replace(" ", "_") + ".ogg")
    fx = "anull"
    if m.get("speed", 1) < 1:                    # slower and lower together, with a short echo: the "slowed" sound
        fx = f"asetrate={round(SR * m['speed'])},aresample={SR},aecho=0.85:0.75:70|130:0.24|0.16"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-stream_loop", "1", "-i", str(path), "-t", f"{seconds + .5:.2f}", "-af", fx, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2)
    n = int(seconds * SR)
    if len(x) < n:
        x = np.pad(x, ((0, n - len(x)), (0, 0)))
    x = x[:n].copy()
    t = np.arange(n) / SR
    level = .085 if m["mood"] in ("sombre", "curious") else .11
    x *= level / max(1e-6, float(np.sqrt((x ** 2).mean())))
    x = np.tanh(x * 1.4) / 1.4
    return (x * (np.clip(t / .25, 0, 1) * np.clip((seconds - t) / 1.5, 0, 1))[:, None]).astype(np.float32)

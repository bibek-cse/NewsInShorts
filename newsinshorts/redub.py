"""Regenerate only the December archive. No script rewriting or new source claims."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import numpy as np
from . import voice, sound
from .preview import track

IDS = [
    "how-we-built-intelligent-ui-in-chatgpt-44630e",
    "how-we-built-intelligent-ui-in-chatgpt-44630e-hi",
    "how-we-built-intelligent-ui-in-chatgpt-44630e-bn",
    "durga-puja-2c5c90",
    "durga-puja-2c5c90-hi",
    "durga-puja-2c5c90-bn",
    "living-root-bridge-33beaa",
    "living-root-bridge-33beaa-hi",
    "federal-reserve-board-invites-comment-on-13eb67",
    "federal-reserve-board-invites-comment-on-13eb67-bn",
    "federal-reserve-board-invites-comment-on-13eb67-hi",
    "navic-is-back",
    "navic-is-back-hi",
    "300-million-stars",
    "300-million-stars-hi"
]
VOICES = {"en":"en-IN-NeerjaNeural", "hi":"hi-IN-SwaraNeural", "bn":"bn-IN-TanishaaNeural"}
OUT = Path("dub")
SITE = Path("public")


def lines(s):
    body = voice.sentences(s["text"])
    if len(body) == len(s["proof"]) + 1:
        i = 3 if s["id"] == "300-million-stars" else 4
        body[i:i+2] = [" ".join(body[i:i+2])]
    assert len(body) == len(s["proof"])
    return [s["hook"], *body]


def timings(src, count):
    # The progress strip fills left to right in equal sections, one per beat.
    raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(src),"-an","-vf",
        "scale=720:1280,fps=15,crop=566:4:32:182,format=rgb24","-f","rawvideo","-"])
    pix = np.frombuffer(raw,np.uint8).reshape(-1,4,566,3).astype(float).mean(axis=1)
    chroma = np.ptp(pix,axis=2)
    cuts = [0.]
    confidence = []
    for j in range(1,count):
        x = round(566*j/count)
        curve = np.median(chroma[:,x+1:x+6],axis=1)
        start = np.argmax(np.convolve((curve>55).astype(int),np.ones(4),mode="valid") >= 4)
        cuts.append(round(max(0,start/15-.13),3))
        confidence.append(round(float(np.mean(curve[start:-63]>55)),2))
    cuts.extend([round(len(pix)/15-4,3),round(len(pix)/15,3)])
    return cuts,confidence


def prepare(s):
    sid = s["id"]
    src = SITE/"media"/(sid+".mp4")
    script = lines(s)
    cuts, quality = timings(src,len(script))
    print(sid, cuts, quality,flush=True)
    primary = VOICES[s["lang"]]
    chunks = [np.zeros(round(.12*voice.SR),np.float32)]
    new = [0.]
    for i,line in enumerate(script):
        speed, gap = voice.beat_timing(i,len(script))
        audio,words = voice.narrate(line,primary,speed)
        assert words and np.isfinite(audio).all() and np.max(np.abs(audio))>.01
        chunks.extend([audio,np.zeros(round(voice.pause(line,gap)*voice.SR),np.float32)])
        new.append(sum(map(len,chunks))/voice.SR)
    chunks.append(np.zeros(4*voice.SR,np.float32))
    new.append(new[-1]+4)
    voice.save(OUT/(sid+".wav"),np.concatenate(chunks))
    data = dict(id=sid,source=hashlib.sha256(src.read_bytes()).hexdigest(),cuts=cuts,quality=quality,new=new,voice=primary)
    (OUT/(sid+".json")).write_text(json.dumps(data))
    print(sid,primary,"new",np.round(new,2),flush=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    feed = json.loads((SITE/"feed.json").read_text())["shorts"]
    for sid in IDS[int(sys.argv[1])::5]:
        prepare(next(s for s in feed if s["id"]==sid))

"""Give published reels the current delivery: a slower voice and natural pauses. Words, facts and pictures stay as they are.

The old narration is made again first, which gives the exact time of every word in the finished video. The video is then
stretched word by word to the new narration, so the typed captions stay in step with the voice."""
import json
import os
import re
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import soundfile as sf
from . import music as M, sound, voice as V
from .render import END, story_seed

PACE = 2                                               # raise this when the delivery changes again
VOICES = {"en": ["en-US-EmmaMultilingualNeural", "en-IN-NeerjaNeural"], "hi": ["hi-IN-SwaraNeural"], "bn": ["bn-IN-TanishaaNeural"]}
FPS = 30


def _old_pause(sentence, base, following=""):
    line = sentence.rstrip(' ”’"')
    if line.endswith((",", ":", "—", "–")):
        return min(.22, base)
    if line.endswith(("?", "？")):
        return base + .13
    return base + (.07 if len(line.split()) <= 5 else 0)


def _old_delivery(text):
    pace = .96 if re.search(r"\d", text) else .98 if len(text.split()) <= 5 else 1.
    return (.95 if text.rstrip().endswith(("?", "？")) else pace), 0.


def _old_timing(index, count):
    return (.96, .62) if index == 0 else (.95, .58) if index == count - 1 else (1., .38)


BEFORE = SimpleNamespace(pause=_old_pause, delivery=_old_delivery)      # the delivery until 25 December 2026


def lines(s):
    """The headline and one line for each source quote. The closing question comes after them."""
    body = V.sentences(s["text"])
    if len(body) != len(s["proof"]):
        raise ValueError("the lines cannot be told apart")
    return [s["hook"], *body]


def match(s, have):
    """The script and voice whose old narration is as long as the video: (script, voice, old narration)."""
    from .reel import closing
    base, usual, near = lines(s), closing(s), []
    for speaker in VOICES[s["lang"]]:
        for last in dict.fromkeys([usual, closing(dict(s, topics=[]))]):
            old = speak(base + [last], speaker, old=True)
            off = abs(old[3] - have)
            if off <= .08:
                return base + [last], speaker, old
            near.append(off)
            if speaker == VOICES[s["lang"]][0] and last == usual and off <= .4:      # the voice service varies by a few hundredths a line
                k = (have - END) / (old[3] - END)
                return base + [last], speaker, (old[0], [x * k for x in old[1]], [[(w, a * k, b * k) for w, a, b in line] for line in old[2]], have)
    raise ValueError(f"the old narration is {min(near):.2f} s off, so the words cannot be placed")


def speak(script, speaker, old=False):
    """The narration as the renderer lays it out: audio, line starts, word times, whole length."""
    t, audio, starts, words = .12, [np.zeros(int(.12 * V.SR), np.float32)], [], []
    for i, line in enumerate(script):
        pace, hold = (_old_timing if old else V.beat_timing)(i, len(script))
        a, timed = V.narrate(line, speaker, pace, gap=.34 if old else .42, old=BEFORE if old else None)
        g = (_old_pause if old else V.pause)(line, hold, script[i + 1] if i + 1 < len(script) else "")
        starts.append(t)
        words.append([(w, t + s, t + e) for w, s, e in timed])
        audio += [a, np.zeros(int(g * V.SR), np.float32)]
        t += len(a) / V.SR + g
    audio.append(np.zeros(int(END * V.SR), np.float32))
    return np.concatenate(audio), starts, words, t + END


def knots(old, new):
    """Matching moments in the old and the new reel, always moving forward."""
    pairs = [(0., 0.)]
    def put(a, b):
        if a - pairs[-1][0] > .05 and b - pairs[-1][1] > .05:
            pairs.append((a, b))
    for i in range(len(old[1])):
        put(old[1][i], new[1][i])                          # the picture changes with the line
        for w, x in zip(old[2][i], new[2][i]):
            put(w[1], x[1])
            put(w[2], x[2])
    a, b = old[3] - END, new[3] - END
    while len(pairs) > 1 and (a - pairs[-1][0] < .1 or b - pairs[-1][1] < .1):
        pairs.pop()
    return pairs + [(a, b), (old[3], new[3])]              # the source card keeps its own speed


def stretch(src, dst, pairs, total):
    """Show each old frame at its new time, and blend between frames so slow moments stay smooth."""
    import cv2
    cap = cv2.VideoCapture(str(src))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or FPS
    out = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                            "-i", str(dst) + ".wav", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-maxrate", "2400k", "-bufsize", "4800k",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)], stdin=subprocess.PIPE)
    n = int(total * FPS)
    at = np.interp(np.arange(n) / FPS, [b for _, b in pairs], [a for a, _ in pairs]) * fps
    ok, now = cap.read()
    ok2, then = cap.read()
    k = 0
    for x in at:
        while k + 1 <= int(x) and ok2:
            now, k = then, k + 1
            ok2, new = cap.read()
            then = new if ok2 else then
        mix = min(1., max(0., x - k))
        cut = mix and np.abs(now[::16, ::16].astype(np.int16) - then[::16, ::16]).mean() > 14        # never blend across a cut
        f = now if mix < .08 or cut and mix < .5 else then if mix > .92 or cut else cv2.addWeighted(now, 1 - mix, then, mix, 0)
        out.stdin.write(f.tobytes())
    out.stdin.close()
    if out.wait():
        raise RuntimeError("ffmpeg failed")


def soundtrack(s, voiced, starts, total, path):
    """The same mix as a new reel: voice, music that makes room for it, and the soft cut sounds."""
    from .cinema import track
    seed, cuts = story_seed(s), starts[1:] + [total - END]
    try:
        bed = M.bed(s["music"], total) if s.get("music") else None
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError):
        bed = None
    if bed is None:
        bed = sound.score(total, cuts, seed=seed, mood={"AI": "ai", "World": "news", "Trending": "tech"}.get(s.get("domain"), "ai"))
    fx = track([(.17, "impact")] + [(t, "whoosh") for t in starts[1:]], total, seed)
    fx = np.pad(fx, (0, max(0, len(bed) - len(fx))))[:len(bed)]
    bed = bed + (fx[:, None] if bed.ndim == 2 else fx) / .28
    v, m = str(path) + ".voice.wav", str(path) + ".music.wav"
    V.save(v, voiced)
    sf.write(m, bed, sound.SR)
    from .render import MIX
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", v, "-i", v, "-i", m, "-filter_complex", MIX, "-map", "[a]", "-t", f"{total:.3f}", str(path) + ".wav"], check=True)
    os.unlink(v), os.unlink(m)


def length(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(path)]))


def one(site, s, log=print):
    src = Path(site) / "media" / (s["id"] + ".mp4")
    have = length(src)
    script, speaker, old = match(s, have)
    new = speak(script, speaker)
    if any(len(a) != len(b) for a, b in zip(old[2], new[2])):
        raise ValueError("the words do not match")
    dst = src.with_suffix(".slow.mp4")
    try:
        soundtrack(s, new[0], new[1], new[3], dst)
        stretch(src, dst, knots(old, new), new[3])
        if abs(length(dst) - new[3]) > .15:
            raise ValueError("the new video has the wrong length")
        dst.replace(src)
    finally:
        for f in (dst, Path(str(dst) + ".wav")):
            f.unlink(missing_ok=True)
    s["duration"], s["pace"] = round(new[3]), PACE
    count = sum(len(x.split()) for x in script)
    log(f"{s['id']}: {have:.0f} s -> {new[3]:.0f} s, {count / (have - END) * 60:.0f} -> {count / (new[3] - END) * 60:.0f} words a minute")


def run(site, only=None, minutes=60, log=print):
    """Reels that still wait for YouTube come first; the rest follow for the app. YouTube cannot swap a video that is already there."""
    from . import publish
    site, stop, done, notes = Path(site), time.time() + minutes * 60, 0, []
    feed = publish.load(site)
    todo = [s for s in feed["shorts"] if s.get("pace") != PACE and not s.get("narrator") and (not only or s["id"] in only)]
    todo.sort(key=lambda s: s.get("youtube") != "queued")
    for s in todo:
        if time.time() > stop:
            notes.append("Time is up. Run it again for the rest.")
            break
        try:
            one(site, s, log)
            done += 1
        except Exception as e:
            notes.append(f"{s['id']} keeps its old pace: {type(e).__name__} {e}"[:260])
            log(notes[-1])
            continue
        publish.save(site, feed)
        if done % 6 == 0:
            publish.put_online(site, log)
    publish.save(site, feed)
    if done:
        publish.put_online(site, log)
    log(f"{done} of {len(todo)} reels have the new pace\n" + "\n".join("- " + n for n in notes))
    return done

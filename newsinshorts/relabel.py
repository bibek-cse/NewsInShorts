"""Take the words "(AI voice)" off the end card of reels made before 27 December 2026, just before they go to YouTube.

New reels never have them. The words always sit in the same place, on a dark blurred background, so that small patch
is filled from its surroundings. Picture, sound and everything else stay the same."""
import os
import subprocess
import cv2
import numpy as np

SINCE = 1798347442                 # 27 Dec 2026, 04:57 UTC: reels made from here on have a clean end card


def patch(w):
    """x, y, width and height of the words in a video that is w pixels wide."""
    from .render import font
    f, k = font("text", 37), w / 1080
    a, b = 124 + f.getlength("Voice by Diya "), 124 + f.getlength("Voice by Diya (AI voice)")
    x0, x1, y0, y1 = (a - 4) * k, (b + 6) * k, 1514 * k, 1570 * k
    return int(x0), int(y0), int(x1 - x0) + 1, int(y1 - y0) + 1


def lettering(img, box):
    """Where that patch has bright letters."""
    x, y, w, h = box
    return cv2.cvtColor(img[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY) > 150


def look(path, seconds=9):
    """(when the words appear, or None; the patch)"""
    v = cv2.VideoCapture(str(path))
    fps, n = v.get(cv2.CAP_PROP_FPS) or 30, int(v.get(cv2.CAP_PROP_FRAME_COUNT))
    box = patch(int(v.get(cv2.CAP_PROP_FRAME_WIDTH)))
    first = max(0, n - int(seconds * fps))
    v.set(cv2.CAP_PROP_POS_FRAMES, first)
    seen = []
    while True:
        ok, img = v.read()
        if not ok:
            break
        seen.append(lettering(img, box))
    v.release()
    if not seen or seen[-1].mean() < .02:
        return None, box
    last, k = seen[-1], len(seen) - 1
    while k and (seen[k - 1] & last).sum() > .5 * last.sum():
        k -= 1
    return max(0., (first + k) / fps - .4), box           # the card fades in for a moment before the letters are bright


def clean(path):
    """Fix the file in place. True when something was removed."""
    at, (x, y, w, h) = look(path)
    if at is None:
        return False
    out = str(path) + ".part.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-vf", f"delogo=x={x}:y={y}:w={w}:h={h}:enable='gte(t,{at:.3f})'",
                    "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out], check=True)
    if look(out)[0] is not None:
        os.unlink(out)
        raise ValueError("The old end card could not be cleaned")
    os.replace(out, path)
    return True

"""Rehearsal: a real script, and a stand-in voice in place of the presenter. Publishes nothing."""
import json, time, subprocess, zipfile, shutil
from pathlib import Path
import numpy as np
from newsinshorts import weekly as K, voice as V
pack = K.prepare("pack", json.loads(Path("feed.json").read_text()))
Path("out").mkdir(exist_ok=True); Path("out/note.md").write_text(K.note(pack, "bibek-cse/NewsInShorts")); shutil.copy("pack/current.json", "out")
parts = []
with zipfile.ZipFile("rec.zip", "w") as z:
    for s in pack["sections"]:
        a, marks = [np.zeros(V.SR // 2, np.float32)], []
        for c in s["cards"]:
            marks.append(int(sum(map(len, a)) / V.SR * 1000))
            for wait in (0, 3, 8, 20, 40):
                time.sleep(wait)
                try:
                    x, _ = V.narrate(c.get("say") or "This is where the presenter gives his own view. He says what he would look at first, and why.", "en-US-EmmaMultilingualNeural", .95); break
                except Exception as e: print("voice again", type(e).__name__)
            a += [x, np.zeros(int(.5 * V.SR), np.float32)]
        V.save("p.wav", np.concatenate(a)); fn = s["id"] + ".webm"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "p.wav", "-c:a", "libopus", fn], check=True); z.write(fn); parts.append(dict(id=s["id"], file=fn, marks=marks))
    z.writestr("recording.json", json.dumps(dict(week=pack["week"], parts=parts)))
K.build("pack", "rec.zip", "made")
for f in ("video.mp4", "thumbnail.jpg", "meta.json"): shutil.copy("made/" + f, "out/" + f)

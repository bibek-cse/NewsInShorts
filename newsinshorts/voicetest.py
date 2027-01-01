"""Hear the cloned voice before any Short uses it: English, Hindi and a mix with Diya. Nothing is published."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from . import ownvoice as own           # takes the sample out of the environment
import numpy as np
from . import voice as V, render, music as M

TEXT = {
    "en": ["Trump raises tariffs on Canadian auto parts to 35%.", "The rate goes up from 25% to 35%.", "The move has reopened a trade fight between the two countries.",
           "Canada's Prime Minister calls the tariffs unjustified.", "Should Canada answer with tariffs of its own?"],
    "hi": ["क्या AI अब केमिस्ट्री भी समझता है?", "एक नई परीक्षा में 1,200 से ज़्यादा सवाल हैं।", "बड़े मॉडल कोडिंग में तेज़ हैं, लेकिन यहाँ अटक जाते हैं।", "यानी असली विज्ञान अभी भी इंसान के हाथ में है।", "आपको क्या लगता है?"],
}


def main(out="voice-test"):
    out = Path(out)
    out.mkdir(exist_ok=True)
    if own.PROBLEM:
        sys.exit(own.PROBLEM)
    real, rows = bool(own.SAMPLE), []
    os.environ["NIS_CLONE_PYTHON"] = str(own.python())
    if not real:                                    # no sample yet: measure with an open audiobook clip and keep none of the sound
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([str(own.python()), str(own.ROOT / "tools" / "voice_scale.py"), tmp + "/clip.txt"], check=True)
            own.SAMPLE = Path(tmp, "clip.txt").read_text()
    for lang, kind in (("en", "solo"), ("hi", "solo"), ("en", "mix")) if real else (("en", "mix"),):
        os.environ["NIS_MY_VOICE"] = kind
        story = dict(id="test-" + lang, lang=lang, voice=V.DIYA[lang], beats=[dict(text=t) for t in TEXT[lang]])
        t = time.time()
        audio, cuts, total = render.plan(story)
        wav, music, mp3 = out / "v.wav", out / "m.wav", out / f"my-voice-{lang}-{kind}.mp3"
        V.save(wav, audio)
        from . import sound
        import soundfile as sf
        sf.write(music, sound.score(total, cuts, seed=3, mood="news"), sound.SR)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc", "-i", str(wav), "-i", str(music), "-filter_complex", render.MIX, "-map", "[a]",
                        "-t", f"{total:.2f}", "-c:a", "aac", "-b:a", "128k", str(out / "mix.m4a")], check=True)      # the same mix and compression as a Short
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out / "mix.m4a"), "-b:a", "128k", str(mp3)], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", "16000", str(out / "check.wav")], check=True)
        code = ("import sys, json, runpy, soundfile as sf; m = runpy.run_path(sys.argv[1]); a, r = sf.read(sys.argv[2], dtype='float32'); print(json.dumps(m['Seal']().find(a, r)))")
        found = json.loads(subprocess.run([str(own.python()), "-c", code, str(own.WORKER), str(out / "check.wav")], stdout=subprocess.PIPE, text=True, check=True).stdout.splitlines()[-1])
        rows.append(f"| {mp3.name} | {story['narrator']} | {total:.0f} s | {time.time() - t:.0f} s | {found[0]:.2f} | {found[1]}/16 |")
        print(rows[-1], flush=True)
        for x in ("v.wav", "m.wav", "mix.m4a", "check.wav"):
            (out / x).unlink()
        if not real:
            mp3.unlink()
    text = ("" if real else "The VOICE_REFERENCE secret is not set, so this was a technical test with an open audiobook clip. There is nothing to listen to yet.\n\n") + "| File | Credit | Length | Time to make | Watermark found after mixing | Channel number |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(text, encoding="utf-8")
    if real and all("| Diya |" in r for r in rows):
        sys.exit("The voice was not used in any clip. The reason is above.")


if __name__ == "__main__":
    main(*sys.argv[1:])

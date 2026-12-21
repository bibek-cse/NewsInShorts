"""Audition the production narrator without editing any videos or contacting YouTube."""
import os
import subprocess
import numpy as np
from . import voice as v

SAMPLES = {
    "en-IN-NeerjaNeural": ["What if the answer isn't a paragraph?", "Ask ChatGPT a question, and it can build an interface around the answer.", "The idea is simple.", "Sometimes, it's easier to see than to read."],
    "hi-IN-SwaraNeural": ["क्या हर जवाब शब्दों में देना ज़रूरी है?", "अब चैट जीपीटी आपके सवाल के हिसाब से जवाब दिखा सकता है।", "बात सीधी है।", "कभी-कभी पढ़ने से ज़्यादा आसान होता है देखना।"],
    "bn-IN-TanishaaNeural": ["সব উত্তর কি লিখে দিতে হয়?", "এখন আপনার প্রশ্ন অনুযায়ী উত্তর সাজিয়ে দেখাতে পারে চ্যাট জিপিটি।", "ভাবনাটা খুব সহজ।", "কখনও কখনও পড়ার চেয়ে দেখে বোঝা সহজ।"],
}


def track(speaker, lines):
    chunks = []
    for i, line in enumerate(lines):
        pace, hold = v.beat_timing(i, len(lines))
        audio, words = v.narrate(line, speaker, pace)
        assert len(audio) and np.isfinite(audio).all() and words
        chunks.extend([audio, np.zeros(round(v.pause(line, hold) * v.SR), np.float32)])
    return np.concatenate(chunks)


if __name__ == "__main__":
    for primary, lines in SAMPLES.items():
        speaker = primary if os.getenv("NIS_ONLINE_SPEECH") == "1" else v.offline(primary)
        try:
            audio = track(speaker, lines)
        except Exception as exc:
            print(primary, type(exc).__name__, "using offline backup")
            speaker = v.offline(primary)
            audio = track(speaker, lines)
        print("Narration", speaker, round(len(audio)/v.SR, 2), "seconds")
        v.save("demo.wav", audio)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "demo.wav", "-af",
                        "highpass=f=75,loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "44100",
                        "-b:a", "96k", f"Diya-{primary[:2]}-{speaker}.mp3"], check=True)

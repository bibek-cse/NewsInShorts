"""What the likeness number means. An open audiobook clip (LibriSpeech, CC BY 4.0) goes through the same steps as the
owner's sample: a watermark, compression, cloning. Prints scores and leaves the prepared clip for the test; no cloned audio is kept."""
import base64
import runpy
import subprocess
import sys
from pathlib import Path
import librosa
import numpy as np
import perth

m = runpy.run_path(str(Path(__file__).with_name("clone_voice.py")))
SR = m["SR"]
reader, _ = librosa.load(librosa.ex("libri1"), sr=SR)
marked = np.asarray(perth.PerthImplicitWatermarker().apply_watermark(reader[:10 * SR], sample_rate=SR), np.float32)
opus = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "libopus", "-b:a", "23k", "-vbr", "off", "-f", "ogg", "-"],
                      input=marked.astype("<f4").tobytes(), stdout=subprocess.PIPE, check=True).stdout
Path(sys.argv[1]).write_text(base64.b64encode(opus).decode())
v = m["Voice"](Path(sys.argv[1]).read_text())
print(f"SCALE same person, rest of the recording: {v.like(reader[10 * SR:]):.2f}", flush=True)
for k in ("libri2", "libri3"):
    print(f"SCALE another person ({k}): {v.like(librosa.load(librosa.ex(k), sr=SR, duration=8)[0]):.2f}", flush=True)
for lang, text in (("en", "The rate goes up from twenty-five percent to thirty-five percent."), ("en", "The move has reopened a trade fight between the two countries."),
                   ("hi", "बड़े मॉडल कोडिंग में तेज़ हैं, लेकिन यहाँ अटक जाते हैं।"), ("hi", "यानी असली विज्ञान अभी भी इंसान के हाथ में है।")):
    r = v.say(text, lang, .92, 0, 0, 1e12, tries=1)
    print(f"SCALE clone {lang}: like {r['likeness']:.2f}, heard {r['heard']:.2f}, {len(r['audio']) / SR:.1f} s of speech in {r['took']:.0f} s, mark {v.seal.find(r['audio'])}", flush=True)

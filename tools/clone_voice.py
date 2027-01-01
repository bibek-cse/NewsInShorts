"""Speaks sentences in a cloned voice. Started by newsinshorts/ownvoice.py inside its own environment (.github/setup_voice.sh).

Chatterbox Multilingual V3 (MIT) makes the voice and puts Resemble's Perth watermark in it. AudioSeal (MIT, Meta) adds
a second one that carries the channel's number. A recogniser listens to every line, and a line that is unlike the
sample, says something else or runs on is made again. The order comes on standard input, so the sample is never an
argument, a variable or a file that stays behind."""
import base64
import difflib
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path
import librosa
import numpy as np
import perth
import soundfile as sf
import torch

CHANNEL = 0xA15E            # the 16 bits AudioSeal carries: News In Shorts
SR = 24000
spec = importlib.util.spec_from_file_location("spell", Path(__file__).resolve().parent.parent / "newsinshorts" / "spell.py")
spell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spell)


def bits():
    return torch.tensor([[CHANNEL >> i & 1 for i in range(15, -1, -1)]], dtype=torch.int32)


def resample(a, src, dst):
    return librosa.resample(np.asarray(a, np.float32), orig_sr=src, target_sr=dst)


class Seal:
    """AudioSeal works at 16 kHz. Its mark is made there and added to the full recording."""
    def __init__(self):
        from audioseal import AudioSeal
        self.gen, self.det = AudioSeal.load_generator("audioseal_wm_16bits").eval(), AudioSeal.load_detector("audioseal_detector_16bits").eval()

    def mark(self, a):
        x = torch.from_numpy(resample(a, SR, 16000))[None, None]
        with torch.inference_mode():
            w = self.gen.get_watermark(x, message=bits())[0, 0].numpy()
        w = resample(w, 16000, SR)[: len(a)]
        return np.clip(a + np.pad(w, (0, len(a) - len(w))), -1, 1).astype(np.float32)

    def find(self, a, rate=SR):
        """(how sure, how many of the 16 bits are the channel's)"""
        x = torch.from_numpy(resample(a, rate, 16000))[None, None]
        with torch.inference_mode():
            sure, msg = self.det.detect_watermark(x)
        return float(sure), int((msg.int() == bits()).sum())


class Voice:
    def __init__(self, reference, log=lambda *a: print(*a, file=sys.stderr, flush=True)):
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        from faster_whisper import WhisperModel
        t = time.time()
        self.tts, self.log = ChatterboxMultilingualTTS.from_pretrained("cpu", t3_model="v3"), log
        if reference:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-ar", str(SR), "-ac", "1", "-f", "f32le", "-"], input=base64.b64decode(reference, validate=True), stdout=subprocess.PIPE, check=True).stdout
            a = np.frombuffer(raw, "<f4").copy()
            if not 6 <= len(a) / SR <= 30:
                raise SystemExit("The sample must be 6 to 30 seconds long")
            if perth.PerthImplicitWatermarker().get_watermark(a, sample_rate=SR) < .5:
                raise SystemExit("The sample has no watermark. Protect it first: docs/MY-VOICE.md")
            path = Path("sample.wav")                      # inside the caller's temporary folder
            try:
                sf.write(path, a, SR)
                self.tts.prepare_conditionals(str(path), exaggeration=.5)
            finally:
                path.unlink(missing_ok=True)
        else:
            log("No sample: using the model's own test voice")
        self.me = self.tts.conds.t3.speaker_emb.flatten().numpy()
        self.ear, self.seal = WhisperModel("small", device="cpu", compute_type="int8"), Seal()
        log(f"Ready in {time.time() - t:.0f} s")

    def like(self, a):
        e = self.tts.ve.embeds_from_wavs([resample(a, SR, 16000)], sample_rate=16000).mean(0)
        return float(e @ self.me / np.linalg.norm(e) / np.linalg.norm(self.me))

    def heard(self, a, text, lang):
        said = "".join(s.text for s in self.ear.transcribe(resample(a, SR, 16000), language=lang, beam_size=2)[0])
        return difflib.SequenceMatcher(None, spell.letters(text, lang), spell.letters(said, lang), autojunk=False).ratio(), said.strip()

    def say(self, text, lang, speed, likeness, need, stop, tries=3):
        best, t = None, time.time()
        for k in range(tries):
            if k and time.time() > stop:
                break
            torch.manual_seed(7 + 101 * k)
            a = self.tts.generate(text, language_id=lang, exaggeration=.5, cfg_weight=.5 if lang == "en" else .3, temperature=.7 if k else .8)[0].numpy().astype(np.float32)
            like, (match, said) = self.like(a), self.heard(a, text, lang)
            length = len(a) / SR / max(1, len(spell.letters(text, lang)))             # seconds a letter: catches lines that run on
            ok = like >= likeness and match >= need and .03 < length < (.14 if lang == "en" else .2)
            if best is None or (ok, match + like) > (best["ok"], best["heard"] + best["likeness"]):
                best = dict(ok=ok, likeness=like, heard=match, said=said, audio=a)
            best["tries"] = k + 1
            if ok:
                break
        if speed < .995:
            p = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", f"atempo={speed}", "-f", "f32le", "-"],
                               input=best["audio"].astype("<f4").tobytes(), stdout=subprocess.PIPE, check=True)
            best["audio"] = np.frombuffer(p.stdout, "<f4").copy()
        best["audio"] = self.seal.mark(best["audio"] / max(1, np.abs(best["audio"]).max() / .95))      # last, so nothing after it weakens the mark
        best["took"] = time.time() - t
        return best


def main():
    order = json.load(sys.stdin)
    torch.set_num_threads(max(1, torch.get_num_threads()))
    out, report = Path(order["out"]), []
    voice = Voice(order.pop("reference"))
    stop = time.time() + order["minutes"] * 60
    for line in order["lines"]:
        if time.time() > stop:
            r = dict(ok=False, likeness=0, heard=0, tries=0, took=0)
        else:
            r = voice.say(line["text"], line["lang"], line["speed"], order["likeness"], order["heard"][line["lang"]], stop)
            sf.write(out / f"{line['id']}.wav", r.pop("audio"), SR, subtype="FLOAT")
            r.pop("said")
        report.append(dict(r, id=line["id"]))
    (out / "report.json").write_text(json.dumps(report))


if __name__ == "__main__":
    main()

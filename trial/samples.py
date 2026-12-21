"""Voice samples for choosing by ear. Same two lines for every voice."""
import os, sys, subprocess, numpy as np, soundfile as sf
EN = "On December third, India's new satellite NVS-03 went into service. ISRO says the navigation system is restored with four satellites."
HI = "तीन दिसंबर को भारत का नया उपग्रह एनवीएस-03 सेवा में आ गया। इसरो के अनुसार अब चार उपग्रहों के साथ नेविगेशन सेवा फिर से चालू है।"
who, out = sys.argv[1], "out"
os.makedirs(out, exist_ok=True)
def save(name, audio, sr):
    sf.write(f"{out}/{name}.wav", np.asarray(audio, np.float32).squeeze(), sr)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{out}/{name}.wav", "-af", "loudnorm=I=-16", "-b:a", "128k", f"{out}/{name}.mp3"], check=True)
    os.remove(f"{out}/{name}.wav")
if who == "current":
    from newsinshorts import voice
    for lang, t, v in (("en", EN, "en-IN-NeerjaNeural"), ("hi", HI, "hi-IN-SwaraNeural")):
        save(f"1-now-{lang}", voice.narrate(t, v)[0], voice.SR)
elif who == "microsoft":
    import edge_tts
    for lang, t, v in (("en", EN, "en-IN-NeerjaExpressiveNeural"), ("hi", HI, "hi-IN-SwaraNeural")):
        edge_tts.Communicate(t, v, rate="-4%").save_sync(f"{out}/x.mp3")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{out}/x.mp3", "-af", "loudnorm=I=-16", "-b:a", "128k", f"{out}/2-microsoft-{lang}.mp3"], check=True)
    os.remove(f"{out}/x.mp3")
elif who == "chatterbox":
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    for lang, t in (("en", EN), ("hi", HI)):
        save(f"3-chatterbox-{lang}", m.generate(t, language_id=lang, exaggeration=0.45, cfg_weight=0.5).numpy(), m.sr)
elif who == "parler":
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    name = "ai4bharat/indic-parler-tts"
    m = ParlerTTSForConditionalGeneration.from_pretrained(name)
    tok, dtok = AutoTokenizer.from_pretrained(name), AutoTokenizer.from_pretrained(m.config.text_encoder._name_or_path)
    for lang, t, sp in (("en", EN, "Mary"), ("hi", HI, "Divya")):
        d = f"{sp} speaks with a warm, clear and natural voice at a moderate pace, like a friendly news presenter. Very close recording, no background noise."
        torch.manual_seed(7)
        g = m.generate(input_ids=dtok(d, return_tensors="pt").input_ids, prompt_input_ids=tok(t, return_tensors="pt").input_ids)
        save(f"4-indicparler-{lang}", g.cpu().numpy(), m.config.sampling_rate)

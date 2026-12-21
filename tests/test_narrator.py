from newsinshorts import voice as v


def test_intonation():
    assert v.sentences("Dr. Rao spoke. The U.S. team agreed.") == ["Dr. Rao spoke.", "The U.S. team agreed."]
    assert v.sentences("कैसे? अब देखिए।") == ["कैसे?", "अब देखिए।"]
    assert v.pause("Why?", .4) > v.pause("Now.", .4)
    assert v.delivery("There are 24 hours.")[0] < v.delivery("There are several hours.")[0]
    assert v.beat_timing(0, 5)[1] > v.beat_timing(1, 5)[1]
    assert v.offline("bn-IN-TanishaaNeural") == "local-bn"


def test_offline_whole_sentence(monkeypatch):
    from unittest.mock import MagicMock
    import numpy as np
    k = MagicMock()
    k.tokenizer.phonemize.side_effect = lambda x, lang: x
    k.create.return_value = (np.ones(v.SR), v.SR)
    monkeypatch.setattr(v, "_kokoro", lambda: k)
    monkeypatch.setenv("NIS_ONLINE_SPEECH", "0")
    text = "Look at the chart, and notice the difference."
    audio, timings = v.narrate(text, "en-IN-NeerjaNeural")
    assert k.create.call_count == 1
    assert [t[0] for t in timings] == text.split()
    assert abs(timings[-1][2] - len(audio)/v.SR) < .001

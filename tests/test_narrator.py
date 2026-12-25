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


def test_breaths_fall_between_phrases():
    def cut(s):
        t = s.split()
        return [" ".join(t[: i + 1]) for i in sorted(v.breaths(t))]
    assert cut("Our engineers finished the long repair because the storm had already passed the coast.") == ["Our engineers finished the long repair"]
    assert "The deal between Washington" not in cut("The deal between Washington and Beijing covers trade in farm goods and rare metals.")
    assert not cut("He won two Six Nations titles.")
    assert cut("चीन ने इन प्रतिबंधों को गैरकानूनी बताया और वाशिंगटन पर आरोप लगाया।") == ["चीन ने इन प्रतिबंधों को गैरकानूनी बताया"]


def test_pauses_are_uneven_and_the_middle_is_slow():
    lines = ["China confirmed the longer deal through its ministry.", "Both sides will keep their trade talks open.", "Exports rose by 12 percent in the last year alone.", "But the tariffs on steel stay where they are."]
    holds = [v.pause(l, .6, n) for l, n in zip(lines, lines[1:] + [""])]
    assert len({round(h, 2) for h in holds}) == 4 and all(.4 < h < 1.2 for h in holds)
    assert v.pause(lines[0], .6, "But no.") > v.pause(lines[0], .6, "It is.")
    assert all(v.beat_timing(i, 7)[0] <= .92 for i in range(7))


def test_quiet_moments_grow_and_word_times_follow():
    import numpy as np
    tone = np.sin(np.arange(v.SR) * .1).astype(np.float32) * .3
    audio = np.concatenate([tone, np.zeros(int(.1 * v.SR), np.float32), tone])
    out, words = v.settle(audio, [("one,", 0, 1.), ("two", 1.1, 2.1)], {0})
    extra = (len(out) - len(audio)) / v.SR
    assert .1 < extra < .4 and abs(words[1][1] - 1.1 - extra) < .01 and words[0] == ("one,", 0, 1.)
    assert len(v.settle(np.concatenate([tone, tone]), [("one,", 0, 1.), ("two", 1., 2.)], {0})[0]) == 2 * v.SR        # no gap, no cut

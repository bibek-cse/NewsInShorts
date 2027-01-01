import json, os, subprocess, sys
import numpy as np
import pytest
from newsinshorts import ownvoice as own, render, spell, voice as V


@pytest.fixture
def on(monkeypatch, tmp_path):
    """The voice is set up, and the cloning model is a tone of the right length."""
    py = tmp_path / "python"; py.touch()
    monkeypatch.setattr(own, "SAMPLE", "c2FtcGxl")
    monkeypatch.setenv("NIS_CLONE_PYTHON", str(py))
    monkeypatch.setenv("NIS_MY_VOICE", "solo")
    tone = lambda amp: (np.sin(np.arange(V.SR * 2) * .1) * amp).astype(np.float32)
    monkeypatch.setattr(own, "clone", lambda jobs: {j: tone(.1) for j in jobs})
    monkeypatch.setattr(V, "narrate", lambda text, *a, **k: (tone(.4), [(w, i * .1, i * .1 + .1) for i, w in enumerate(text.split())]))


def story(n=6, lang="en", sid="a"):
    return dict(id=sid, lang=lang, voice=V.DIYA[lang], beats=[dict(text=f"This is line {i} of the story.") for i in range(n)])


@pytest.mark.parametrize("text, said", [
    ("Tariffs rise from 25% to 35%.", "Tariffs rise from twenty-five percent to thirty-five percent."),
    ("It has over 1,200 problems.", "It has over one thousand, two hundred problems."),
    ("A $1.5 billion deal in 2026.", "A one point five billion dollars deal in twenty twenty-six."),
    ("They won 2-1 on the 3rd day, in 2026, again.", "They won two one on the third day, in twenty twenty-six, again."),
    ("It costs $40 now.", "It costs forty dollars now."),
])
def test_numbers_are_said_as_words(text, said):
    assert spell.words(text) == said


def test_hindi_numbers():
    assert len(spell.HI) == 100
    assert spell.words("इसमें 1,200 सवाल हैं।", "hi") == "इसमें एक हज़ार दो सौ सवाल हैं।"
    assert spell.words("दर 35% हुई।", "hi") == "दर पैंतीस प्रतिशत हुई।"
    assert not any(c.isdigit() for c in spell.words("2026 में 12,34,567 और 5.2", "hi"))


def test_who_reads_which_line():
    assert own.lines_for("solo", 5) == {0, 1, 2, 3, 4} and not own.lines_for(None, 5)
    for n in range(3, 10):
        mine = own.lines_for("mix", n)
        assert {0, n - 1} <= mine and 0 < n - len(mine)
    assert own.credit({}, 5) == "Diya" and own.credit({0: 1}, 1) == "NewsInShorts" and own.credit({0: 1}, 2) == "Diya and NewsInShorts"


def test_auto_is_shared_out_and_steady(monkeypatch):
    monkeypatch.setenv("NIS_MY_VOICE", "auto")
    kinds = [own.choose(dict(id=f"story-{i}")) for i in range(600)]
    assert .4 < kinds.count("solo") / 600 < .6 and .25 < kinds.count("mix") / 600 < .45
    assert own.choose(dict(id="x")) == own.choose(dict(id="x-hi", pair="x"))


def test_switched_off_by_default_or_without_the_sample(monkeypatch, on):
    monkeypatch.setattr(own, "SAMPLE", "")
    assert not own.ready("en")
    monkeypatch.setattr(own, "SAMPLE", "x")
    assert own.ready("en") and not own.ready("bn")
    monkeypatch.setenv("NIS_MY_VOICE", "off")
    assert not own.ready("en")


def test_solo_and_mix_reach_the_timeline(monkeypatch, on):
    s = story()
    audio, cuts, total = render.plan(s)
    assert s["narrator"] == "NewsInShorts" and len(cuts) == 6 and all(b["_words"] for b in s["beats"])
    monkeypatch.setenv("NIS_MY_VOICE", "mix")
    s = story()
    audio, _, _ = render.plan(s)
    assert s["narrator"] == "Diya and NewsInShorts"
    at = lambda b: own.level(audio[int(b["_words"][0][1] * V.SR): int(b["_words"][-1][2] * V.SR)])
    levels = [at(b) for b in s["beats"]]
    assert max(levels) / min(levels) < 1.1                                  # nobody is louder than the other


def test_a_failed_line_or_a_broken_model_goes_to_diya(monkeypatch, on):
    half = own.clone
    monkeypatch.setattr(own, "clone", lambda jobs: dict(list(half(jobs).items())[1:]))
    s = story(); render.plan(s)
    assert s["narrator"] == "Diya and NewsInShorts"
    def broken(jobs): raise RuntimeError("no memory")
    monkeypatch.setattr(own, "clone", broken)
    s = story(); render.plan(s)
    assert s["narrator"] == "Diya"


def test_the_sample_leaves_the_environment_and_keys_stay_out(monkeypatch, tmp_path):
    code = "import os, newsinshorts.ownvoice as o; print(o.SAMPLE, 'VOICE_REFERENCE' in os.environ)"
    assert subprocess.run([sys.executable, "-c", code], env=dict(os.environ, VOICE_REFERENCE="abc"), capture_output=True, text=True).stdout.split() == ["abc", "False"]
    seen = {}
    def run(cmd, input, env, **k):
        seen.update(cmd=cmd, env=env, order=json.loads(input))
        return type("P", (), dict(returncode=1))
    monkeypatch.setattr(own.subprocess, "run", run)
    monkeypatch.setattr(own, "SAMPLE", "secret-sample")
    monkeypatch.setenv("GH_TOKEN", "t"); monkeypatch.setenv("YT_REFRESH_TOKEN", "t")
    with pytest.raises(RuntimeError):
        own.clone([("Hello.", "en", 1.)])
    assert seen["order"]["reference"] == "secret-sample" and "secret-sample" not in " ".join(seen["cmd"])
    assert not {"GH_TOKEN", "YT_REFRESH_TOKEN", "VOICE_REFERENCE"} & set(seen["env"])


def test_awkward_figures():
    assert spell.words("₹500 crore for 3D at 12:30") == "five hundred crore rupees for three D at twelve thirty"
    assert spell.words("v2.5.1 runs 24/7") == "v two point five point one runs twenty-four seven"
    assert spell.words("$250m in the 1990s") == "two hundred and fifty million dollars in the nineteen nineties"


def test_a_paste_that_was_cut_short_is_noticed():
    assert own.unpack("NIS1:4:abcd") == ("abcd", "") == own.unpack("NIS1:4:ab\ncd ") and own.unpack("abcd") == ("abcd", "")
    for cut in ("NIS1:4:ab", "NIS1:4", "NIS1:", "NIS1:4:abcdabcd"):
        sample, problem = own.unpack(cut)
        assert not sample and "Copy the whole text again" in problem

import copy, json, shutil, subprocess
import pytest
from newsinshorts import ROOT, bangla, hindi, mirror, pages, pipeline, reader

SRC = [dict(publisher="OpenAI", title="ChatGPT update", url="https://openai.com/news", date="1 Jan 2027")]
WORDS = ("synthetic", "AI voice", "cloned", "narration")


def short(narrator=None, lang="en"):
    return dict(id="a", pair="a", hook="A new model is out today", lang=lang, text="It is faster. It is cheaper.", sources=SRC, group="AI", domain="AI",
                added=1798800000, **({"narrator": narrator} if narrator else {}))


@pytest.mark.parametrize("narrator, lang, his", [("NewsInShorts", "en", True), ("Diya and NewsInShorts", "en", True), ("NewsInShorts", "hi", True),
                                                 ("NewsInShorts", "bn", False), ("Diya", "en", False), (None, "en", False)])
def test_ai_wording_only_where_diya_reads_alone(narrator, lang, his):
    s = short(narrator, lang)
    assert reader.owner(s) == his
    body = mirror.metadata(s, "public")
    page = pages.story_page(s, [s], [])
    story = dict(s, beats=[dict(text="One."), dict(text="Two.")])
    for text in (body["snippet"]["description"], pipeline.meta(story)["description"], page.split("<footer")[1]):
        assert any(w.lower() in text.lower() for w in WORDS) != his
    if his:
        assert f"Voice by {narrator}." in body["snippet"]["description"]
    assert body["status"]["containsSyntheticMedia"] is True          # the setting on YouTube stays on for every upload


def test_a_translation_does_not_keep_the_english_reader():
    st = dict(id="a", hook="12 people", narrator="NewsInShorts", beats=[dict(text="12 people", text_hi="12 लोग")])
    answers = iter([{"lines": ["১২ জন"]}, {"supported": [True]}])
    assert "narrator" not in bangla.edition(copy.deepcopy(st), lambda _: next(answers))
    assert "narrator" not in hindi.edition(copy.deepcopy(st), None)
    assert st["narrator"] == "NewsInShorts"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_app_says_the_same():
    app = (ROOT / "web/site/app.js").read_text(encoding="utf-8")
    line = next(l for l in app.splitlines() if "Narrated by an AI voice" in l)
    def shown(s):
        code = "const esc=x=>x,s=" + json.dumps(s) + ";let html='';" + line + "console.log(html)"
        return subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
    assert "Voice by NewsInShorts" in shown(short("NewsInShorts")) and "AI voice" not in shown(short("NewsInShorts"))
    for s in (short(), short("Diya"), short("NewsInShorts", "bn")):
        assert "Narrated by an AI voice" in shown(s)

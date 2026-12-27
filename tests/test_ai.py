"""Regression coverage for both AI feeds and the YouTube release boundary."""
import json
import time
from unittest.mock import MagicMock

import pytest

from newsinshorts import ai, mirror, pipeline, publish, reel, sources, watch


def story(**overrides):
    data = dict(domain="AI", group="AI", id="model-version", added=int(time.time()), lang="en",
                hook="The new model can analyze a radiograph.", text="The authors evaluated a medical VLM.",
                sources=[dict(publisher="arXiv", title="A medical VLM benchmark", url="https://arxiv.org/abs/2612.29955")])
    return data | overrides


def test_subject_and_source_are_both_required():
    assert ai.allowed(story())
    for change in [dict(paid=True), dict(domain="Space"), dict(group="Shop"), dict(outlet=True),
                   dict(sources=[dict(url="https://openai.com/news", publisher="Anthropic", title="GPT news")]),
                   dict(sources=[dict(url="https://fake.invalid", publisher="OpenAI", title="GPT news")])]:
        assert not ai.allowed(story(**change))
    assert not ai.relevant("Board of directors appoints a new CEO", "AI company")
    assert not ai.relevant("A new clinical trial", "New treatment for patients")
    assert not ai.relevant("Latest satellite launch", "Astronomers mapped the galaxy")
    assert ai.relevant("Mathematical proof discovery with Gemini")
    assert "medicine" in ai.topics("Medical VLM model for radiology")
    assert "science" in ai.topics("AI for physics")
    assert "technology" in ai.topics("Robot policy learning for agents")


def test_only_new_ai_papers_survive():
    src = next(s for s in sources.all_sources() if s["name"]=="arXiv")
    def entry(num, name, status):
        return f"""<item><title>{name}</title><link>https://arxiv.org/abs/{num}</link>
        <arxiv:announce_type>{status}</arxiv:announce_type>
        <pubDate>Mon, 21 Dec 2026 00:00:00 GMT</pubDate></item>"""
    rss = '<rss version="2.0" xmlns:arxiv="http://arxiv.org/schemas/atom"><channel>'
    rss += entry("2612.12345","Neural networks for clinical imaging","new")
    rss += entry("2612.12345v2","Neural networks for clinical imaging","new")
    rss += entry("2612.12346","A machine learning paper","replace")
    rss += entry("2612.12347","Artifact removal with standard tomography","new")
    rss += entry("2612.12348","Diffusion models for video","cross")
    items = sources.read_source(src, (rss+"</channel></rss>").encode(), src["feed"])
    assert [x["url"].split("/")[-1] for x in items] == ["2612.12345", "2612.12348"]
    assert watch.key(items[0]["url"]) == watch.key(items[0]["url"]+"v1?ref=share")
    assert "papers" in ai.topics(items[0]["title"], "", items[0]["url"])


def test_sources_and_mirror_drop_a_stale_queue(tmp_path):
    old = story(id="old-general", domain="News", youtube="queued", ytAuto=True)
    feed = dict(shorts=[old, story()], seen=["https://example.org/x"])
    api = MagicMock()
    api.channels().list().execute.return_value = {"items":[{"id":"target"}]}
    mirror.sync(tmp_path,api,"private",MagicMock(),MagicMock(),feed)
    api.videos().insert.assert_not_called()
    publish.save(tmp_path,feed)
    updated = json.loads((tmp_path / "feed.json").read_text())
    assert [s["id"] for s in updated["shorts"]] == ["model-version"]
    assert not updated["seen"]
    assert "medicine" in updated["shorts"][0]["topics"]


def test_abstract_is_the_only_evidence(monkeypatch):
    body = """<html><head><title>Medical AI</title><meta property="article:published_time" content="2026-12-18">
    </head><body><blockquote class="abstract">Abstract: A medical AI benchmark. %s</blockquote>
    <a>Another model and its surprising result</a></body></html>""" % ("Reported measurements are preliminary. " * 12)
    monkeypatch.setattr(sources,"fetch",lambda url:(url, body.encode()))
    article = pipeline.read_article("https://arxiv.org/abs/2612.12345")
    assert article["text"].startswith("A medical AI")
    assert "surprising" not in article["text"]


def test_caption_clock_and_question(monkeypatch):
    monkeypatch.setattr(reel.R, "plan", lambda x: (b"",[],12.5))
    s = story(preprint=True, lang="hi", beats=[dict(text="एक पेपर", caption_en="A new paper")])
    work,*_ = reel.timed(s)
    assert len(s["beats"]) == 1 and work["beats"][-1]["question"]
    assert "evidence" not in work["beats"][-1]
    words = reel.words(dict(s["beats"][0],_words=[("एक",0,1),("पेपर",1,2)]))
    assert words[0][1] == 0 and words[-1][2] == pytest.approx(2)
    assert [w[0] for w in words] == ["A","new","paper"]

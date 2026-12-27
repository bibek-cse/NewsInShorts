from datetime import datetime
from unittest.mock import MagicMock
from newsinshorts import growth
from newsinshorts.discovery import IST
from newsinshorts.performance import choose

NOW = datetime(2026, 12, 28, 9, tzinfo=IST)


def reel(sid, domain="AI", lang="en", **more):
    return dict(dict(id=sid, pair=sid.split("-")[0], domain=domain, group=domain, lang=lang, hook="A new tool for everyone.", text="OpenAI announced it.", added=int(NOW.timestamp()) - 600,
                     sources=[dict(publisher="OpenAI", title="ChatGPT updates", date="27 Dec 2026", url="https://openai.com/")], youtube="queued", ytAuto=True), **more)


def test_one_language_per_story(monkeypatch):
    monkeypatch.delenv("YT_LANGS", raising=False)
    first = reel("a", youtube="ABCDEFGHIJK", ytAt=int(NOW.timestamp()) - 90000)
    hindi, other = reel("a-hi", lang="hi"), reel("b-hi", lang="hi")
    feed = dict(shorts=[first, hindi, other])
    assert growth.spent(hindi, feed) and not growth.spent(other, feed)
    assert choose(feed, NOW, [], {})[0]["id"] == "b-hi"
    first["ytSamples"] = {"1": dict(views=growth.WINNER)}            # a hit earns its translation
    assert not growth.spent(hindi, feed)
    first["ytSamples"] = {"1": dict(views=20)}
    assert growth.spent(hindi, feed)


def test_languages(monkeypatch):
    monkeypatch.setenv("YT_LANGS", "")
    assert growth.languages() == ["en", "hi"] and growth.spent(reel("a-bn", lang="bn"), dict(shorts=[]))
    monkeypatch.setenv("YT_LANGS", "hi")
    assert growth.spent(reel("a"), dict(shorts=[])) and not growth.spent(reel("a-hi", lang="hi"), dict(shorts=[]))
    monkeypatch.setenv("YT_LANGS", "klingon")
    assert growth.languages() == ["en", "hi"]


def test_daily_mix(monkeypatch):
    monkeypatch.setenv("YT_LANGS", "en")
    news = dict(sources=[dict(publisher="BBC", title="World", date="27 Dec 2026", url="https://www.bbc.com/news/1")], topics=["india"])
    pool = [reel(f"w{i}", "World", **news) for i in range(5)] + [reel(f"l{i}", topics=["learn"]) for i in range(5)] + [reel(f"n{i}") for i in range(5)] + [reel(f"t{i}", "Trending") for i in range(5)]
    monkeypatch.setattr("newsinshorts.performance.fresh", lambda s, when: True)
    feed, taken, got = dict(shorts=pool), [], []
    for _ in range(5):
        s, at = choose(feed, NOW, taken, {})
        if not s:
            break
        taken.append(at); s.update(youtube="ABCDEFGHIJK", ytAt=int(at.timestamp())); got.append(growth.lane(s))
    assert len(got) >= 4 and got.count("World") <= 1 and got.count("lesson") == 2 and len(set(got)) >= 3


def test_progress():
    api = MagicMock()
    api.channels().list().execute.return_value = {"items": [{"statistics": {"subscriberCount": "94", "viewCount": "2100"}}]}
    assert growth.progress(api) == "Subscribers: 94 of 1,000. All views: 2,100."
    api.channels().list().execute.return_value = {}
    assert growth.progress(api) == ""

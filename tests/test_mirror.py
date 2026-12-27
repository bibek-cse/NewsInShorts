import json
from unittest.mock import MagicMock
import pytest
from newsinshorts import bangla, mirror, voice


def test_bengali_numbers_and_proof():
    source = dict(id="story1", hook="12 people", beats=[dict(text="12 people", evidence={"source": 0})])
    answers = iter([{"lines": ["১২ জন"]}, {"supported": [True]}])
    result = bangla.edition(source, lambda _: next(answers))
    assert result["lang"] == "bn" and result["beats"][0]["evidence"] == {"source": 0}
    assert source["beats"][0]["text"] == "12 people"
    with pytest.raises(ValueError):
        bangla.edition(source, lambda _: {"lines": ["১৩ জন"]})
    assert voice.pause("কেন?", .3) > voice.pause("আজ।", .3)


def test_wrong_channel():
    api = MagicMock()
    api.channels().list().execute.side_effect = [{"items": [{"id": i}]} for i in ["target", "wrong"]]
    with pytest.raises(RuntimeError):
        mirror.verify(api)
    api.videos.assert_not_called()


@pytest.mark.parametrize("interrupted", [False, True])
def test_mirror(tmp_path, interrupted):
    api = MagicMock()
    api.channels().list().execute.return_value = {"items": [{"id": "target"}]}
    insert = api.videos().insert
    insert.return_value.execute.return_value = {"id": "vid", "status": {"privacyStatus": "public"}}
    feed = tmp_path / "feed.json"
    (tmp_path / "media").mkdir()
    (tmp_path / "media" / "story-bn.mp4").write_bytes(b"video")
    item = dict(id="story-bn", youtube="queued", hook="আজকের খবর", lang="bn",
                text="সংবাদ", sources=[dict(publisher="OpenAI", title="ChatGPT update", url="https://openai.com/news")],
                group="AI", domain="AI")
    feed.write_text(json.dumps(dict(shorts=[dict(id="old"), item])))
    def run():
        mirror.sync(tmp_path, api, "public", lambda f: feed.write_text(json.dumps(f)), MagicMock())
    if interrupted:
        insert.return_value.execute.side_effect = TimeoutError
        with pytest.raises(TimeoutError):
            run()
    else:
        run()
    run()
    assert insert.call_count == 1
    body = insert.call_args.kwargs["body"]
    assert body["snippet"]["defaultAudioLanguage"] == "bn"
    assert "https://openai.com/news" in body["snippet"]["description"]
    assert body["status"]["privacyStatus"] == "public" and "#Shorts" in body["snippet"]["description"] and body["snippet"]["tags"]
    assert json.loads(feed.read_text())["shorts"][1]["youtube"] == ("sending" if interrupted else "vid")


def test_daily_limit_puts_the_reel_back(tmp_path):
    api = MagicMock()
    api.channels().list().execute.return_value = {"items": [{"id": "target"}]}
    api.videos().insert.return_value.execute.side_effect = RuntimeError("The user has exceeded the number of videos they may upload.")
    (tmp_path / "media").mkdir()
    (tmp_path / "media" / "a.mp4").write_bytes(b"video")
    feed = dict(shorts=[dict(id="a", youtube="queued", hook="News today", lang="en", text="News.", domain="AI",
                             sources=[dict(publisher="OpenAI", title="ChatGPT update", url="https://openai.com/news")])])
    mirror.sync(tmp_path, api, "public", lambda f: None, MagicMock(), feed)
    assert feed["shorts"][0]["youtube"] == "queued" and "ytTry" not in feed["shorts"][0]


def test_default_voice_is_offline(monkeypatch):
    monkeypatch.delenv("NIS_ONLINE_SPEECH", raising=False)
    monkeypatch.setattr(voice, "broadcast", lambda text, v, *args: v)
    assert voice.narrate("খবর", "bn-IN-BashkarNeural") == "local-bn"


def test_titles_tags_and_hashtags_stay_true():
    s = dict(id="new-model", hook="The new model builds an interface.", lang="en", text="ChatGPT answers.", group="AI", domain="AI",
             sources=[dict(publisher="OpenAI", url="https://openai.com/x", title="New ChatGPT interface")])
    b = mirror.metadata(s, "public")["snippet"]
    assert b["title"] == "ChatGPT — The new model builds an interface."
    assert "OpenAI" in b["tags"] and "AI news" in b["tags"] and len(",".join(b["tags"])) <= 500
    assert b["description"].splitlines()[-1] == "#Shorts #AINews #ChatGPT #OpenAI #NewsInShorts"
    assert mirror.title_of(dict(s, hook="OpenAI updates ChatGPT")) == "OpenAI updates ChatGPT"


def test_long_headline_and_odd_story_do_not_stop_uploads(tmp_path):
    long = "अमेरिका और चीन ने मौजूदा तनावों के बावजूद व्यापारिक समझौते में अस्थायी विराम को आगे बढ़ाने का फैसला किया है।"
    src = [dict(publisher="BBC News", title="US and China extend truce", url="https://bbc.co.uk/a"),
           dict(publisher="DW", title="US, China extend truce", url="https://dw.com/a")]
    s = dict(id="b", hook=long, lang="hi", text="खबर।", group="World", domain="World", sources=src, youtube="queued")
    title = mirror.metadata(s, "public")["snippet"]["title"]
    assert len(title) <= 100 and title.split("…")[0] and long.startswith(title.split("…")[0]) and "…" in title
    api = MagicMock()
    api.channels().list().execute.return_value = dict(items=[dict(id="x", contentDetails=dict(relatedPlaylists=dict(uploads="u")))])
    api.playlistItems().list().execute.return_value = dict(items=[])
    api.playlistItems().list_next.return_value = None
    api.videos().insert().execute.return_value = dict(id="abcdefghijk", status=dict(privacyStatus="public"))
    (tmp_path / "media").mkdir()
    for n in "ab":
        (tmp_path / "media" / (n + ".mp4")).write_bytes(b"video")
    odd = dict(s, id="a", hook="")
    feed = dict(shorts=[s, odd])                     # the odd one is reached first
    mirror.sync(tmp_path, api, "public", lambda f: None, MagicMock(), feed)
    assert odd["youtube"] == "held" and s["youtube"] == "abcdefghijk"


def test_a_name_that_changed_in_bengali_is_refused():
    from newsinshorts import hindi as H
    en = "Chennai to host Total Chess World Championship Tour"
    assert H.lost(en, "Chennai will host the Motel Chess World Championship Tour.") == ["Total"]
    assert not H.lost(en, "Chennai will organise the Total Chess World Championship Tour.")
    assert not H.lost("The writer uses ChatGPT, says Kjell Madland on Thursday", "Kel Madland says the author uses Chat GPT")
    assert not H.lost("England prop Sinckler returns to French side", "England's prop Sinclair is going back to a France side")
    assert not H.lost("China's Guo Jiakun called for calm", "Guo Ziyakun called for calm")
    st = dict(id="c", hook=en, beats=[dict(text=en)])
    def tr(text, a, b):
        return "চেন্নাই মোটেল দাবা ট্যুর আয়োজন করবে।" if b.startswith("Bengali") else ("Chennai will host the Motel Chess World Championship Tour" if "মোটেল" in text else "Chennai will host the Total Chess World Championship Tour")
    ask = lambda fixed: lambda p: dict(lines=[dict(id=0, bengali=fixed)]) if "were refused" in p else dict(verdicts=[dict(id=0, same=True)])
    with pytest.raises(ValueError, match="Total"):
        bangla.edition(st, ask("চেন্নাই মোটেল দাবা ট্যুর আয়োজন করবে।"), tr)
    good = "চেন্নাই টোটাল চেস ট্যুর আয়োজন করবে।"
    assert bangla.edition(st, ask(good), tr)["hook"] == good
    assert not H.sound("4 billion people, three cities", "৪০০ কোটি মানুষ, তিনটি শহর", "bn")
    assert H.sound("13 people", "১২ জন মানুষ", "bn") == "the numbers changed"


def test_scarce_uploads_go_to_the_strongest_reels(monkeypatch):
    from datetime import datetime
    from newsinshorts import performance
    from newsinshorts.discovery import IST
    monkeypatch.setattr(performance, "fresh", lambda s, now: True)
    now = datetime.now(IST)
    base = dict(lang="en", text="Text.", youtube="queued", ytAuto=True, added=now.timestamp() - 3600, sources=[dict(publisher="X", title="T", url="https://x.com", date=now.date().isoformat())])
    feed = dict(shorts=[dict(base, id="repo", hook="A repository", domain="Trending", group="Trending"),
                        dict(base, id="paper", hook="A paper", domain="AI", group="AI", preprint=True),
                        dict(base, id="lesson", hook="How chips work", domain="AI", group="AI", topics=["learn"], added=now.timestamp() - 5 * 86400),
                        dict(base, id="world", hook="World story", domain="World", group="World")])
    order = []
    while (s := performance.choose(feed, now, [], {})[0]):
        order.append(s["id"])
        s["youtube"] = "done"
    assert order[0] == "lesson" and order[-1] == "paper", order            # growth.MIX: lessons first; a preprint last


def test_the_owners_name_never_reaches_youtube():
    s = dict(id="chips-abc123", hook="How chips work", lang="en", text="A chip has layers.", group="AI", domain="AI", topics=["learn"],
             sources=[dict(publisher="ASML", title="T", url="https://www.asml.com/a")], photos=[dict(credit="Photo: Bibek", url="https://x.org/y")])
    text = json.dumps(mirror.metadata(s, "public"), ensure_ascii=False)
    assert "bibek" not in text.lower() and mirror.story_ids(mirror.metadata(s, "public")["snippet"]["description"]) == ["chips-abc123"]
    old = "Hook\n\nRead with sources: https://bibek-cse.github.io/NewsInShorts/news/abc.html\nWatch with the original source: https://bibek-cse.github.io/NewsInShorts/#abc\n\nSources\nBBC"
    assert mirror.story_ids(old) == ["abc"] and mirror.nameless(old) == "Hook\n\nSources\nBBC"
    api = MagicMock()
    api.channels().list().execute.return_value = dict(items=[dict(contentDetails=dict(relatedPlaylists=dict(uploads="u")), snippet=dict(title="NewsInShorts"))])
    api.playlistItems().list().execute.return_value = dict(items=[dict(contentDetails=dict(videoId="v1")), dict(contentDetails=dict(videoId="v2"))])
    api.videos().list().execute.return_value = dict(items=[dict(id="v1", snippet=dict(title="T", description=old, categoryId="25", tags=["a"])), dict(id="v2", snippet=dict(title="T", description="clean", categoryId="25"))])
    api.playlists().list().execute.return_value = dict(items=[])
    assert mirror.take_name_out(api, lambda *a: None) == 1
    body = api.videos().update.call_args.kwargs["body"]
    assert body["snippet"]["description"] == "Hook\n\nSources\nBBC\n\nStory reference: abc" and body["snippet"]["title"] == "T" and "status" not in body


def test_the_weekly_video_has_no_personal_name():
    from newsinshorts import sources
    assert "bibek" not in json.dumps(sources.weekly()).lower()

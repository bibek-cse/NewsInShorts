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
                text="সংবাদ", sources=[dict(publisher="Example", url="https://example.org")],
                group="Tech", domain="Space")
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
    assert "https://example.org" in body["snippet"]["description"]
    assert body["status"]["privacyStatus"] == "public" and "#Shorts" in body["snippet"]["description"] and body["snippet"]["tags"]
    assert json.loads(feed.read_text())["shorts"][1]["youtube"] == ("sending" if interrupted else "vid")


def test_default_voice_is_offline(monkeypatch):
    monkeypatch.delenv("NIS_ONLINE_SPEECH", raising=False)
    monkeypatch.setattr(voice, "broadcast", lambda text, v, *args: v)
    assert voice.narrate("খবর", "bn-IN-BashkarNeural") == "local-bn"


def test_titles_tags_and_hashtags_stay_true():
    s = dict(id="navic", hook="India's answer to GPS is back.", lang="en", text="NVS-03 went into service.", group="Tech", domain="Space",
             sources=[dict(publisher="ISRO", url="https://isro.gov.in/x", title="Update on GSLV-F18/NVS-03 Mission")])
    b = mirror.metadata(s, "public")["snippet"]
    assert b["title"] == "ISRO: India's answer to GPS is back. #Shorts"
    assert "ISRO" in b["tags"] and "Space" in b["tags"] and len(",".join(b["tags"])) <= 500
    assert b["description"].splitlines()[-1] == "#Shorts #Space #Isro #News #NewsInShorts"
    assert mirror.title_of(dict(s, hook="ISRO restores India's GPS")) == "ISRO restores India's GPS #Shorts"

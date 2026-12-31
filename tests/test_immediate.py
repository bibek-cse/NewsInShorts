import time
from unittest.mock import MagicMock
from newsinshorts import mirror, performance


def test_public_upload_is_immediate(tmp_path, monkeypatch):
    monkeypatch.setenv("YT_LANGS", "en")
    monkeypatch.delenv("YT_TRIAL_END", raising=False)
    monkeypatch.setattr(mirror, "allowed", lambda s: True)
    monkeypatch.setattr(mirror, "on_channel", lambda api: {"older": "previous"})
    monkeypatch.setattr(performance, "fresh", lambda s, now: True)
    monkeypatch.setattr(performance, "playlist", MagicMock())
    monkeypatch.setattr(performance, "choose", MagicMock(side_effect=AssertionError("waited for a slot")))
    api = MagicMock()
    api.channels().list().execute.return_value = {"items": [{"id": "target"}]}
    insert = api.videos().insert
    insert.return_value.execute.return_value = {"id": "abcdefghijk", "status": {"privacyStatus": "public"}}
    item = dict(id="new", lang="en", domain="AI", hook="ChatGPT update", text="OpenAI released an update.",
                added=int(time.time()), youtube="queued", ytAuto=True,
                sources=[dict(publisher="OpenAI", title="ChatGPT update", url="https://openai.com/news")])
    feed = dict(shorts=[dict(item, id="waiting"), item])
    (tmp_path / "media").mkdir()
    (tmp_path / "media/new.mp4").write_bytes(b"video")
    states = []
    for _ in range(2):
        mirror.sync(tmp_path, api, "public", lambda data: states.append(item["youtube"]),
                    MagicMock(), feed, automatic=True, ready_ids={"new"})
    assert states == ["sending", "abcdefghijk"]
    assert insert.call_count == 1 and insert.call_args.kwargs["notifySubscribers"]
    status = insert.call_args.kwargs["body"]["status"]
    assert status["privacyStatus"] == "public" and "publishAt" not in status
    assert item["added"] <= item["ytAt"] <= time.time()
    assert feed["shorts"][0]["youtube"] == "queued"


def test_ready_queue_respects_controls(monkeypatch):
    monkeypatch.setenv("YT_LANGS", "en")
    monkeypatch.delenv("YT_TRIAL_END", raising=False)
    monkeypatch.setattr(performance, "fresh", lambda s, now: s["id"] != "stale")
    base = dict(domain="AI", lang="en", ytAuto=True, youtube="queued", added=1)
    feed = dict(shorts=[dict(base, id="first"), dict(base, id="new", added=2),
                        dict(base, id="stale"), dict(base, id="draft", ytAuto=False),
                        dict(base, id="held", youtube="held"), dict(base, id="retry", youtube="sending")])
    assert [s["id"] for s in mirror.ready_queue(feed)] == ["new", "first"]
    monkeypatch.setenv("YT_TRIAL_END", "2020-01-01")
    assert not list(mirror.ready_queue(feed))

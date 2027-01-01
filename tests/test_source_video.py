import json
from types import SimpleNamespace

import pytest

from newsinshorts import broll, source_video as video

# Synthetic metadata, not a claim about the licence of any real DW material.
SOURCE = dict(url="https://www.dw.com/en/example", publisher="DW")
VIDEO = {"@type": "VideoObject", "name": "Example", "creator": {"name": "Camera team"},
         "contentUrl": "https://static.dw.com/example.mp4", "license": "https://creativecommons.org/licenses/by/4.0/"}


def document(**changes):
    return json.dumps({"@graph": [{"@type": "NewsArticle", "url": SOURCE["url"], "video": VIDEO | changes}]})


@pytest.mark.parametrize("changes", [
    {"license": None}, {"license": "https://creativecommons.org/licenses/by-nc/4.0/"},
    {"license": "https://creativecommons.org/licenses/by-nd/4.0/"},
    {"contentUrl": "https://dw.com.bad.example/video.mp4"},
    {"contentUrl": "https://localhost/video.mp4"}, {"creator": None},
])
def test_reject_unknown_rights_and_hosts(changes):
    assert not list(video.candidates([document(**changes)], SOURCE))


def test_wrong_article_or_unrelated_player():
    assert not list(video.candidates([document()], dict(SOURCE, url=SOURCE["url"]+"2")))
    assert not list(video.candidates([json.dumps(VIDEO)], SOURCE))


def test_publisher_clip_credit_and_cleanup(tmp_path, monkeypatch):
    camera = SimpleNamespace(page=SimpleNamespace(eval_on_selector_all=lambda *args: [document()]))
    video.capture_video(camera, SOURCE, tmp_path, 0)
    story = dict(domain="World", sources=[SOURCE], beats=[dict(text="Report", scenes=["office"], evidence=dict(source=0))],
                 photos=[dict(url=SOURCE["url"], credit="Photo")])
    monkeypatch.setattr(video, "fetch", lambda media, path: path.touch())
    monkeypatch.setattr(broll, "best_parts", lambda *args, **kw: [2.])
    monkeypatch.setattr(broll, "cut", lambda raw, at, out: out.touch())
    monkeypatch.setattr(video.cv2, "VideoCapture", lambda path: SimpleNamespace(
        get=lambda key: 180, read=lambda: (True, None), release=lambda: None))
    monkeypatch.setattr(broll, "footage", lambda *args: [dict(file="broll1.mp4", credit="Test", url="", term="office")])
    monkeypatch.delenv("NIS_STOCK", raising=False)
    broll.prepare(story, tmp_path)
    clip = story["broll"][0]
    assert clip["publisher_video"] and "media" not in clip and not clip.get("event")
    assert clip["credit"] == "Camera team via DW"
    assert "CC BY 4.0" in story["photos"][-1]["credit"]
    assert (tmp_path / "broll0.mp4").exists() and not list(tmp_path.rglob("original*"))

import json
import numpy as np
from newsinshorts import ROOT, footage, voice


def test_matching_and_motion():
    for name in ("navic", "roman"):
        folder = ROOT / "examples" / name
        story = json.loads((folder / "story.json").read_text())
        footage.prepare(story, folder)
        assert story["footage"]["credit"] in story["photos"][-1]["credit"]
        clip, credit = footage.open_clip(story, folder)
        assert credit.startswith("Archive")
        first, second = clip.read(0), clip.read(2)
        assert first is not None and second is not None and not np.array_equal(first, second)
        assert np.array_equal(clip.read(0), first)
        assert clip.read(999) is None
        clip.cap.release()
        assert not footage.match(dict(story, paid=True))
        assert not footage.match(dict(story, template="shop"))
    assert not footage.match(dict(title="Science", hook="A new discovery", sources=[]))


def test_reject_unrelated_restricted_or_untrusted():
    info = dict(mime="video/webm", height=900, size=10000,
                extmetadata={"LicenseShortName": {"value": "CC0"}},
                descriptionurl="https://commons.wikimedia.org/wiki/File:Wind_turbines.webm",
                url="https://upload.wikimedia.org/test.webm")
    page = dict(title="File:Wind_turbines.webm", imageinfo=[info])
    assert list(footage.candidates([page], "wind turbines"))
    assert not list(footage.candidates([page], "solar panels"))
    info["url"] = "https://example.org/video.webm"
    assert not list(footage.candidates([page], "wind turbines"))
    info["url"] = "https://upload.wikimedia.org/test.webm"
    info["extmetadata"]["LicenseShortName"]["value"] = "All rights reserved"
    assert not list(footage.candidates([page], "wind turbines"))


def test_phrase_delivery():
    phrases = ["The telescope is ready.", "How does it work?", "There are 12 cameras."]
    styles = {voice.delivery(text) for text in phrases}
    assert len(styles) == 3
    assert all(.93 < speed < 1.04 and abs(pitch) < .7 for speed, pitch in styles)


def test_bounded_zoom_and_photo(tmp_path):
    import cv2
    from newsinshorts import render
    for height, width in [(120, 520), (520, 120)]:
        cv2.imwrite(str(tmp_path / "frame.png"), np.full((height, width, 3), 255, np.uint8))
        for cls in (render.PageShot, render.ImageShot):
            shot = cls(tmp_path, dict(file="frame.png", width=1800, push=.6, y=100))
            last = 0
            for t in (0, .5, 1, 1.2):
                frame = shot.frame(t, 1)
                y, x = np.where(frame[:, :, 0] > 220)
                assert x.min() >= 19 and x.max() < render.W - 18
                assert y.min() >= 295 and y.max() <= 1181
                assert len(x) >= last
                last = len(x)


def test_wire_archive(monkeypatch):
    items = [dict(title="wind turbines"), dict(title="NavIC"), dict(title="Shop", paid=True)]
    monkeypatch.setattr(footage, "discover", lambda story: {"title": story["hook"]})
    footage.enrich_wire(items, float("inf"))
    assert items[0]["archive_clip"]["title"] == "wind turbines"
    assert all("archive_clip" not in x for x in items[1:])

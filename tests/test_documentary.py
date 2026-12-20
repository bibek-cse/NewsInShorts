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

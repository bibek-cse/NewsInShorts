from types import SimpleNamespace
import pytest
import numpy as np
from newsinshorts import documentary as doc, pipeline, capture, broll


def test_outlet_capture_and_rotation(tmp_path, monkeypatch):
    class Camera:
        def __init__(self, root, setup):
            self.root = root

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def open(self, url):
            self.found = "blocked" not in url

        def headline(self, name, title, strict):
            assert strict
            return name + ".png"

        def full(self, name):
            return None

        def quote(self, name, quote):
            assert self.found
            return name + ".png", [[10, 10, 400, 60]]

        def save_log(self):
            pass

    monkeypatch.setattr(capture, "Camera", Camera)
    monkeypatch.setattr(pipeline, "folder", lambda sid: tmp_path)
    monkeypatch.setattr(pipeline.sources, "source_for", lambda url: {})
    sources = [dict(publisher=x, url=f"https://{x}.example/", outlet=True) for x in ("one", "two", "blocked")]
    beats = [dict(evidence=dict(source=0, quote=str(i), also=dict(source=1, quote="other " + str(i))),
                  _dur=4) for i in range(5)]
    beats.append(dict(evidence=dict(source=2, quote="unmatched"), _dur=4))
    story = pipeline.shoot("sample", dict(domain="World", sources=sources, beats=beats))
    assert "captures" not in beats[-1]
    assert beats[3]["captures"]["also"]["file"] == "shots/also_3.png"
    monkeypatch.setattr(doc, "Post", lambda root, data: data["publisher"])
    monkeypatch.setattr(doc, "heading", lambda data: data["sources"][0]["publisher"])
    pixels = np.full((80, 420, 3), 255, np.uint8)
    pixels[::10] = 0
    monkeypatch.setattr(doc.R, "PageShot", lambda root, data: SimpleNamespace(page=pixels, rects=True))
    cards, proofs = doc.Documentary._evidence(SimpleNamespace(beats=beats + [{}]), story, tmp_path)
    assert cards == {1: "one", 2: "two"}
    assert {i: pair[1] for i, pair in proofs.items()} == {3: "one", 4: "two"}


def test_no_duplicate_or_blank_passages(tmp_path, monkeypatch):
    shot = dict(file="test.png", highlights=[[1, 1, 120, 25]])
    beat = dict(_dur=4, evidence=dict(source=0, quote="Repeated text"), shot=shot)
    film = SimpleNamespace(beats=[{}, beat, beat, {}])
    story = dict(sources=[dict(publisher="one")])
    pixels = np.full((80, 420, 3), 255, np.uint8)
    monkeypatch.setattr(doc.R, "PageShot", lambda root, data: SimpleNamespace(page=pixels, rects=True))
    monkeypatch.setattr(doc, "heading", lambda data: "one")
    assert doc.Documentary._evidence(film, story, tmp_path) == ({}, {})
    pixels[::10] = 0
    assert list(doc.Documentary._evidence(film, story, tmp_path)[1]) == [1]


def test_specific_scene_before_repeated_scene(tmp_path, monkeypatch):
    monkeypatch.delenv("NIS_STOCK", raising=False)
    for key in ("PEXELS", "PIXABAY", "COVERR"):
        monkeypatch.delenv(key + "_API_KEY", raising=False)
    monkeypatch.setattr(broll.sport, "setting", lambda story: None)
    monkeypatch.setattr(broll, "own", lambda text: [])
    monkeypatch.setattr(broll, "by_words", lambda text: ["chip factory"] if "chips" in text else [])

    def local(name, folder, k, seen, rng):
        return [dict(file=f"broll{k}.jpg", term=name, url="", credit="test")]

    for method in ("footage", "picture"):
        monkeypatch.setattr(broll, method, local)
    story = dict(domain="AI", beats=[dict(text="a", scenes=["office"]),
        dict(text="b", scenes=["office"], evidence=dict(quote="chips"))])
    broll.prepare(story, tmp_path)
    assert story["broll"][1]["term"] == "chip factory"


def test_event_only_for_approved_citation(tmp_path, monkeypatch):
    import yaml
    media = tmp_path / "events"
    media.mkdir()
    (media / "demo.mp4").touch()
    url = "https://example.org/report"
    item = dict(file="demo.mp4", credit="Reporter", rights="Owned", approved=False)
    story = dict(sources=[dict(url=url)], beats=[dict(evidence=dict(source=0))])
    for approved, source in [(False, 0), (True, 1)]:
        item["approved"] = approved
        story["beats"][0]["evidence"]["source"] = source
        (media / "sources.yaml").write_text(yaml.safe_dump({url: item}))
        assert not broll.event_clip(story, tmp_path, media)
    story["beats"][0]["evidence"]["source"] = 0
    monkeypatch.setattr(broll, "cut", lambda *args: None)
    monkeypatch.setattr(broll.cv2, "VideoCapture", lambda path: SimpleNamespace(
        get=lambda key: 180, read=lambda: (True, None), release=lambda: None))
    clip, = broll.event_clip(story, tmp_path, media)
    assert clip["event"] and clip["url"] == url and clip["beat"] == 0


def test_reviewed_motion_before_stills(tmp_path, monkeypatch):
    monkeypatch.delenv("NIS_STOCK", raising=False)
    monkeypatch.setattr(broll, "subject_clip", lambda *args: [])
    monkeypatch.setattr(broll, "own", lambda text: [])
    monkeypatch.setattr(broll, "footage", lambda name, folder, k, *args: [
        dict(file=f"broll{k}.mp4", term=name, url="", credit="Archive")])
    monkeypatch.setattr(broll, "picture", lambda *args: pytest.fail("unexpected still"))
    story = dict(domain="AI", beats=[dict(text="Robot arm", scenes=["office", "robot arm"])])
    broll.prepare(story, tmp_path)
    assert story["broll"][0]["term"] == "robot arm"


def test_event_does_not_repeat_on_other_lines(tmp_path, monkeypatch):
    class Video:
        def __init__(self, *args):
            self.length = 6
            self.clip = SimpleNamespace(read=lambda t: True)
    monkeypatch.setattr(doc, "Moving", Video)
    clips = [dict(file=f"broll{i}.mp4", beat=0, event=i == 1, credit=str(i)) for i in range(2)]
    for clip in clips:
        (tmp_path / clip["file"]).touch()
    film = SimpleNamespace(beats=[dict(_start=i*4, _dur=4) for i in range(2)])
    doc.Documentary._shots(film, dict(broll=clips), tmp_path)
    assert [item[1] for _, _, item in film.edit] == ["Event footage · 1", "File footage · 0"]


def test_literal_subject_stays_archive(tmp_path, monkeypatch):
    from newsinshorts import footage

    def discover(query, folder):
        assert query["place"] == "humanoid robots"
        return dict(title="Robots", credit="Commons", terms="PD", url="https://example.org/clip")

    monkeypatch.setattr(footage, "discover", discover)
    monkeypatch.setattr(broll, "best_parts", lambda *args, **kwargs: [1.])
    monkeypatch.setattr(broll, "cut", lambda *args: None)
    clip, = broll.subject_clip(dict(beats=[dict(text="New humanoid robots arrive")]), tmp_path)
    assert clip["rights"] == "PD" and not clip.get("event")

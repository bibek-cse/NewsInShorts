import json
import cv2
import numpy as np
import pytest
from newsinshorts import anime, documentary, performance


def story(n=0, **more):
    return dict(dict(id=f"story-{n}", domain="AI", lang="en", title="A new chip", hook="This chip is fast.", beats=[dict(text="It runs a large model on one computer.")]), **more)


def test_choice(monkeypatch):
    monkeypatch.delenv("NIS_ANIME", raising=False)
    picks = [anime.choose(story(n)) for n in range(200)]
    assert 70 < sum(picks) < 130                                   # about every second one
    assert picks == [anime.choose(story(n)) for n in range(200)]   # and always the same ones
    assert not any(anime.choose(story(n, domain="World")) for n in range(40))
    monkeypatch.setenv("NIS_ANIME", "all")
    assert anime.choose(story()) and anime.choose(story(domain="World"))
    monkeypatch.setenv("NIS_ANIME", "off")
    assert not any(anime.choose(story(n)) for n in range(40))
    monkeypatch.setenv("NIS_ANIME", "")                            # an unset GitHub variable
    assert any(anime.choose(story(n)) for n in range(40))


@pytest.mark.parametrize("hook", ["Two people were killed in the crash.", "Voters go to the polls: the election is close.", "Missile strikes hit the port.",
                                  "The court ruled on the case.", "A flood reached the city.", "Hackers attacked a hospital."])
def test_serious_news_stays_real(monkeypatch, hook):
    monkeypatch.setenv("NIS_ANIME", "all")
    assert not anime.choose(story(domain="World", title=hook, hook=hook))
    assert not anime.choose(story(beats=[dict(text=hook)]))


def test_paint():
    y, x = np.mgrid[0:320, 0:180]
    img = np.dstack([x, y // 2, 255 - x]).astype(np.uint8)
    img = cv2.add(img, np.random.default_rng(1).integers(0, 30, img.shape, dtype=np.uint8))
    cv2.rectangle(img, (40, 80), (140, 240), (20, 20, 20), -1)
    out = anime.paint(img)
    assert out.shape == img.shape and out.dtype == np.uint8
    grain = lambda a: (a.astype(np.float32) - cv2.GaussianBlur(a.astype(np.float32), (0, 0), 4))[260:310, 40:140].std()
    assert grain(out) < .5 * grain(img)                            # texture is gone
    assert int(out[60, 90].sum()) - int(out[160, 90].sum()) > 150  # the shape is not
    assert anime.paint(img, (360, 640)).shape == (640, 360, 3)
    assert anime.paint(np.zeros((64, 64, 3), np.uint8)).max() < 60
    assert np.ptp(anime.paint(np.full((64, 64, 3), 128, np.uint8)).astype(int), axis=2).max() < 30     # grey stays close to grey


def test_only_library_pictures_are_drawn(tmp_path, monkeypatch):
    monkeypatch.setenv("NIS_DEPTH", "off")
    img = np.random.default_rng(2).integers(0, 255, (640, 360, 3), dtype=np.uint8)
    for k in range(2):
        cv2.imwrite(str(tmp_path / f"broll{k}.jpg"), img)
    film = documentary.Documentary.__new__(documentary.Documentary)
    film.beats, film.seed = [dict(_start=0., _dur=3.), dict(_start=3., _dur=3.)], 1
    film._shots(story(anime=True, broll=[dict(file="broll0.jpg", credit="A", beat=0), dict(file="broll1.jpg", credit="Owner", beat=1, own=True)]), tmp_path)
    assert film.picture(1.)[1:] == ("A", True) and film.picture(5.)[1:] == ("Owner", False)
    film._shots(story(broll=[dict(file="broll0.jpg", credit="A", beat=0)]), tmp_path)
    assert film.picture(1.)[1:] == ("A", False)


def test_no_ai_or_anime_wording_on_screen(monkeypatch):
    seen = []
    real = documentary.R.fit_copy
    monkeypatch.setattr(documentary.R, "fit_copy", lambda text, *a: seen.append(text) or real(text, *a))
    documentary.file_label.cache_clear()
    documentary.file_label("NASA", True)
    documentary.file_label("NASA")
    assert seen == ["Footage: NASA", "File footage: NASA"]
    assert "AI voice" not in (documentary.Path(documentary.R.__file__)).read_text(encoding="utf-8")


def test_drawings_are_held(tmp_path):
    path = tmp_path / "broll0.mp4"
    v = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (108, 192))
    for n in range(150):
        v.write(np.full((192, 108, 3), 40 + n, np.uint8))
    v.release()
    shot, calls = documentary.Moving(path, True), []
    real = anime.paint
    try:
        anime.paint = lambda *a: calls.append(1) or real(*a)
        for n in range(60):
            assert shot.frame(n / 30, 2, 0).shape == (documentary.H, documentary.W, 3)
    finally:
        anime.paint = real
    assert len(calls) == 2 * anime.STEP


def test_comparison():
    row = lambda drawn, views: dict(domain="AI", ytSamples={"1": dict(domain="AI", anime=drawn, views=views)})
    assert performance.looks(dict(shorts=[row(True, 10)])) == ""
    line = performance.looks(dict(shorts=[row(True, 10), row(True, 30), row(False, 5), dict(domain="AI")]))
    assert "Anime: 2 reels, median 20 views" in line and "Real footage: 1 reels" in line and "Too few" in line

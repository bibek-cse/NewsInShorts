import shutil
import subprocess
import numpy as np
import pytest
from newsinshorts import repace, voice as V


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_old_video_follows_the_new_words(tmp_path):
    import cv2
    src, dst = tmp_path / "a.mp4", tmp_path / "b.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=30:d=4,geq=lum='if(gte(T,2),230,20)':cb=128:cr=128", str(src)], check=True)
    V.save(str(dst) + ".wav", np.zeros(6 * V.SR, np.float32))
    repace.stretch(src, dst, [(0, 0), (2, 3), (4, 6)], 6)
    assert abs(repace.length(dst) - 6) < .05
    cap, light = cv2.VideoCapture(str(dst)), []
    while (f := cap.read())[0]:
        light.append(f[1].mean())
    assert abs(next(i for i, x in enumerate(light) if x > 120) / 30 - 3) < .1


def test_moments_always_move_forward():
    old = (None, [.12, 2.], [[("a", .12, 1.), ("b", 1., 1.6)], [("c", 2., 3.)]], 7.5)
    new = (None, [.12, 2.6], [[("a", .12, 1.2), ("b", 1.5, 2.)], [("c", 2.6, 3.8)]], 8.4)
    k = repace.knots(old, new)
    assert all(b[0] > a[0] and b[1] > a[1] for a, b in zip(k, k[1:])) and k[-1] == (7.5, 8.4) and (2., 2.6) in k


def test_the_card_shows_the_right_article():
    from newsinshorts.capture import same_heading
    page = [["Israeli PM speaks with top Democrats to reset ties", 5000, 5080, "H1"], ["China says US should ‘cease threats of force’ against Cuba", 120, 200, "H1"], ["Most read", 900, 920, "H2"]]
    assert same_heading(page, "China says US should 'cease threats of force' against Cuba") == [120, 200]
    assert same_heading(page[:1], "China says US should 'cease threats of force' against Cuba") is None

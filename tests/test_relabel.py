import subprocess
import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw
from newsinshorts import relabel
from newsinshorts.render import font


def film(path, words, width=720):
    k, h = width / 1080, width * 16 // 9
    card = Image.new("RGB", (1080, 1920), (14, 17, 26))
    ImageDraw.Draw(card).text((124, 1520), words, font=font("text", 37), fill=(250, 250, 252))
    card = cv2.resize(np.array(card)[:, :, ::-1], (width, h), interpolation=cv2.INTER_AREA)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{h}", "-r", "30", "-i", "-",
                          "-f", "lavfi", "-i", "sine=440:d=5", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)], stdin=subprocess.PIPE)
    for n in range(150):
        p.stdin.write((card if n >= 90 else np.full_like(card, 90)).tobytes())
    p.stdin.close()
    assert p.wait() == 0


@pytest.mark.parametrize("width", [720, 1080])
def test_old_end_card(tmp_path, width):
    path = tmp_path / "a.mp4"
    film(path, "Voice by Diya (AI voice)", width)
    at, box = relabel.look(path)
    assert 2.4 < at < 3.05
    assert relabel.clean(path) and relabel.look(path)[0] is None
    v = cv2.VideoCapture(str(path)); v.set(cv2.CAP_PROP_POS_FRAMES, 140); img = v.read()[1]
    name = cv2.cvtColor(img[box[1]:box[1] + box[3], int(124 * width / 1080):box[0]], cv2.COLOR_BGR2GRAY)
    assert (name > 150).mean() > .03                       # "Voice by Diya" is still there
    assert int(v.get(cv2.CAP_PROP_FRAME_COUNT)) == 150
    assert not relabel.clean(path)                         # nothing left to do


def test_new_end_card_is_left_alone(tmp_path):
    path = tmp_path / "a.mp4"
    film(path, "Voice by Diya")
    before = path.read_bytes()
    assert not relabel.clean(path) and path.read_bytes() == before

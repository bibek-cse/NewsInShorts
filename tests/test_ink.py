import cv2
import numpy as np
from newsinshorts.render import PageShot, margin_note, ink_phase


def test_excerpt_is_from_the_source():
    assert margin_note("NVS-03 is operationalised from December 03, 2026.") == "December 03, 2026"
    assert margin_note("a 10-gigapixel image") == "10-gigapixel"
    assert margin_note("ordinary prose") == "Key passage"


def test_marker_follows_the_camera_and_keeps_paint():
    assert ink_phase(0) == (0, 0)
    assert ink_phase(1) == (0, 1)
    assert ink_phase(.4)[0] == 1
    assert all(ink_phase(i/100)[1] <= ink_phase((i+1)/100)[1] for i in range(100))


def test_two_line_excerpt_on_tall_page(tmp_path):
    cv2.imwrite(str(tmp_path / "paper.png"), np.full((1900, 820, 3), 255, np.uint8))
    shot = PageShot(tmp_path, dict(file="paper.png", highlights=[[90,1620,620,32],[90,1680,290,32]]))
    def paint(p):
        frame = shot.frame(p, 1)[452:1148]
        return (frame[:,:,0]<133)&(frame[:,:,1]>180)&(frame[:,:,2]>200)
    assert not paint(0).any()
    assert 0 < paint(.4).sum() < paint(.8).sum()
    rows = np.where(paint(.8).any(axis=1))[0]
    assert rows.min()>0 and rows.max()<695 and (np.diff(rows)>1).sum()==1
    assert paint(1).any()


def test_cutout_drops_surrounding_text_and_preserves_pixels():
    from newsinshorts.render import quote_cutout
    source = np.full((200,400,3),255,np.uint8)
    source[:20] = (15,20,45)
    source[-20:] = (20,30,50)
    source[70:80,105:175] = (0,0,0)
    paper, boxes = quote_cutout(source, [[100,60,80,30]])
    assert len(boxes)==1 and paper.shape[0]<110 and paper.shape[1]<180
    x,y,w,h=boxes[0]
    assert np.array_equal(paper[y:y+h,x:x+w],source[58:92,98:182])
    assert not (paper[:,:,0]==15).any() and not (paper[:,:,0]==20).any()


def test_compact_paper_stays_small(tmp_path):
    cv2.imwrite(str(tmp_path / "paper.png"),np.full((500,1300,3),255,np.uint8))
    shot=PageShot(tmp_path,dict(file="paper.png",highlights=[[30,300,1210,28]]))
    for t in [0,.25,.5,.95,1]:
        frame=shot.frame(t,1)[452:1148]
        rows,cols=np.where(frame[:,:,2]>200)
        assert np.ptp(cols)<=820 and np.ptp(rows)<=460

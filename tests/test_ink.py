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


def test_whole_source_page_is_the_background_when_there_is_no_photo(tmp_path):
    page = np.full((1920,1080,3),255,np.uint8)
    page[60:120] = (20,31,67)                          # a dark band far outside the quote's crop
    cv2.imwrite(str(tmp_path / "page.png"),page)
    data = dict(file="page.png",crop=[0,500,1080,1300],highlights=[[170,760,480,42]])
    shot = PageShot(tmp_path,data)
    first = shot.frame(0,1)
    assert np.abs(first[700,540].astype(int) - (198,156,133)).max() <= 3      # white paper, mixed 50% with the blue
    band = first[150:300,540]                           # the band from the top of the page shows behind the quote
    assert (band.max(1) < 120).any()
    assert first[700,30].max() < 80                     # dark desk around the cut-out
    assert shot.strip.shape[0] > 1920 and not np.array_equal(first, shot.frame(1,1))    # it moves down the page
    assert (shot.page == 255).all()
    video = np.full_like(page,100)
    assert tuple(shot.frame(.5,1,video)[80,10]) == (74,74,74)
    cv2.imwrite(str(tmp_path / "photo.png"),video)
    photo = PageShot(tmp_path,dict(data,bg="photo.png",bg_credit="Example"))
    assert tuple(photo.bg[80,10]) == (67,67,67) and photo.strip is None
    assert photo.bg_credit == "Example"
    broken = PageShot(tmp_path,dict(data,bg="missing.png",bg_credit="Example"))
    assert broken.bg_credit is None and np.array_equal(broken.bg,shot.bg)
    whole = np.full((6000,1080,3),255,np.uint8); whole[5000:5100] = 0
    cv2.imwrite(str(tmp_path / "full.jpg"),whole)
    long = PageShot(tmp_path,dict(data,full="full.jpg"))
    assert long.strip.shape[0] <= 3 * 1920 + 300        # long pages are shrunk, not raced past

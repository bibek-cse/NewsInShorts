import json
import shutil
import subprocess
import time
import zipfile
import numpy as np
import pytest
from newsinshorts import sources, weekly as K

NOW = time.time()


def entry(title, pub="BOOM", age=1, summary=""):
    return dict(title=title, publisher=pub, url="https://www.boomlive.in/" + str(abs(hash(title))), summary=summary, published=NOW - age * 86400)


def test_only_suitable_checked_fakes_are_chosen():
    rows = [entry("Video Of Piyush Goyal Claiming US Rejected F-35 Deal Is A Deepfake"), entry("Viral Clip Showing Irfan Pathan Criticising IPL Is Manipulated", "Newschecker"),
            entry("Piyush Goyal clip is AI-generated", "Factly", 2), entry("Obituary of a woman is an AI fake", "Snopes"), entry("Video of children is AI-generated"),
            entry("NO Evidence Video Shows Pope Needing Help, Tools Estimate Clip Is AI-Generated", "Lead Stories"), entry("Old flood video shared as new"), entry("Deepfake of a singer", age=20)]
    got = K.candidates(rows, NOW)
    assert [g["publisher"] for g in got] == ["BOOM", "Newschecker"]
    assert K.verdict(rows[0]["title"]) == "DEEPFAKE" and K.verdict(rows[1]["title"]) == "MANIPULATED" and K.verdict("Clip is AI-generated") == "AI-GENERATED"
    assert K.medium("Audio clip of a minister", "") == "audio" and K.medium("Clip is fake", "") == "video" and K.medium("Photo is fake", "") == "image"


def pack():
    cfg = sources.weekly()
    case = lambda n: dict(id=f"weekly-2026-w52-case-{n}", hook=f"Clip number {n} was made with AI", medium="video", verdict="DEEPFAKE", sources=[dict(publisher="BOOM", title="T", url="https://www.boomlive.in/a", date="24 Dec 2026")],
                          beats=[dict(text=f"Line {i} of the check.", evidence=dict(quote="q")) for i in range(5)])
    secs = K.assemble("2026-W52", 1, [case(1), case(2), case(3)], cfg["lessons"][0], [], cfg)
    return dict(week="2026-W52", number=1, show=cfg["show"], presenter=cfg["presenter"], minutes=K.minutes(secs), sections=secs)


def test_script_leaves_room_for_the_presenter():
    p = pack()
    assert [s["id"] for s in p["sections"]] == ["open", "case-1", "case-2", "case-3", "lesson", "close"]
    asks = [c["ask"] for s in p["sections"] for c in s["cards"] if "ask" in c]
    assert len(asks) == 7 and 5 < p["minutes"] < 12
    for s in p["sections"]:
        if s["id"].startswith("case"):
            two = [c["ask"] for c in s["cards"] if "ask" in c]
            assert len(set(two)) == 2
    text = K.note(p, "bibek-cse/NewsInShorts")
    assert "record.html" in text and "upload/main/my-voice" in text and asks[0] in text
    for lesson in sources.weekly()["lessons"]:
        from newsinshorts import broll
        assert len(lesson["points"]) == 3 and all(x in broll.library()[0] for x in lesson["scenes"])


def test_chapters_and_title():
    p, t, secs = pack(), 0, []
    for s in p["sections"]:
        secs.append(dict(s, at=t, till=t + 40.)); t += 40.
    m = K.words_for(p, secs)
    assert len(m["title"]) <= 100 and "Real or Fake?" in m["title"]
    assert "0:00 Real or fake? This week" in m["description"] and "0:40 Case 1: Clip number 1" in m["description"] and "https://www.boomlive.in/a" in m["description"]
    assert len(m["description"].encode()) < 5000


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_recording_sets_the_times(tmp_path):
    import soundfile as sf
    p, sr = pack(), 24000
    tone = lambda d: (np.sin(np.arange(int(d * sr)) * .05) * .3).astype(np.float32)
    quiet = lambda d: np.zeros(int(d * sr), np.float32)
    sf.write(tmp_path / "x.wav", np.concatenate([quiet(1), tone(3), quiet(.5), tone(3), quiet(2)]), sr)
    with zipfile.ZipFile(tmp_path / "r.zip", "w") as z:
        parts = []
        for sid in ("open", "case-1"):
            z.write(tmp_path / "x.wav", sid + ".wav")
            parts.append(dict(id=sid, file=sid + ".wav", marks=[0, 4500]))
        z.writestr("recording.json", json.dumps(dict(week=p["week"], parts=parts)))
    info = K.unpack(tmp_path / "r.zip", tmp_path / "v")
    secs, sound, total = K.timeline(p, info, tmp_path / "v")
    assert [s["id"] for s in secs] == ["open", "case-1"] and all(len(s["cards"]) == 2 for s in secs)
    assert abs(secs[0]["cards"][1]["at"] - (.4 + 4.5 - .7)) < .1          # the silence before the first word is cut
    assert abs(len(sound) / 24000 - total) < .05
    with zipfile.ZipFile(tmp_path / "bad.zip", "w") as z:
        z.writestr("recording.json", json.dumps(dict(week="x", parts=[dict(id="open", file="../a.webm", marks=[0])])))
    with pytest.raises(ValueError):
        K.unpack(tmp_path / "bad.zip", tmp_path / "w")


def test_public_time_leaves_hours_to_check():
    from datetime import datetime
    noon = datetime(2026, 12, 26, 12, 0, tzinfo=K.IST)
    late = datetime(2026, 12, 26, 17, 0, tzinfo=K.IST)
    assert K.next_evening(noon.timestamp()).day == 26 and K.next_evening(late.timestamp()).day == 27


def test_upload_is_scheduled_once(tmp_path, monkeypatch):
    pytest.importorskip("googleapiclient")
    from unittest.mock import MagicMock
    import googleapiclient.discovery
    import google.oauth2.credentials
    from newsinshorts import mirror
    api = MagicMock()
    api.videos().insert().execute.return_value = dict(id="abcdefghijk")
    api.thumbnails().set().execute.side_effect = RuntimeError("needs a verified phone number")
    monkeypatch.setattr(googleapiclient.discovery, "build", lambda *a, **k: api)
    monkeypatch.setattr(google.oauth2.credentials.Credentials, "from_authorized_user_info", lambda *a: None)
    monkeypatch.setattr(mirror, "login", lambda: {})
    monkeypatch.setattr(mirror, "verify", lambda a: None)
    out = tmp_path / "out"; out.mkdir(); pk = tmp_path / "pack"; pk.mkdir()
    (out / "video.mp4").write_bytes(b"video"); (out / "thumbnail.jpg").write_bytes(b"jpg")
    (out / "meta.json").write_text(json.dumps(dict(title="T", description="D", tags=[], week="2026-W52", number=1)))
    item = K.upload(pk, out)
    body = api.videos().insert.call_args.kwargs["body"]
    assert body["status"]["privacyStatus"] == "private" and body["status"]["publishAt"].endswith("Z") and item["at"] > time.time() + 3 * 3600 - 60
    with pytest.raises(RuntimeError):
        K.upload(pk, out)                      # the same week never goes up twice

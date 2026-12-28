"""A sport reel shows its own sport, and Diya reads it like every other reel."""
import random

import pytest

from newsinshorts import ai, bangla, broll, hindi, pipeline, sport, voice


def story(title, url="https://www.bbc.co.uk/news/x", text="", **k):
    return dict(dict(title=title, domain="World", topics=["world", "sports"], sources=[dict(title=title, url=url)], beats=[dict(text=title), dict(text=text or title)]), **k)


@pytest.mark.parametrize("title,url,scene", [
    ("Man Utd beat Forest to climb out of Premier League relegation zone", "https://www.aljazeera.com/sports/2026/12/27/man-utd", "football pitch"),
    ("Sinckler eligible for England at 2027 World Cup after joining Saracens", "https://www.bbc.co.uk/sport/rugby-union/articles/c1", "rugby pitch"),
    ("India win the third Test after late wickets", "https://www.thehindu.com/sport/cricket/x", "cricket ground"),
    ("Australia out for 210 on Boxing Day Test", "https://www.theguardian.com/sport/2026/dec/26/ashes", "cricket ground"),
    ("Beau Greaves is first woman to reach PDC World Championship last 16", "https://www.skysports.com/watch/video/1", "dartboard"),
    ("Tiger Woods makes shaky return for Jupiter Links Golf Club", "https://www.skysports.com/golf/news/1", "golf course"),
    ("Sinner through to Australian Open final", "https://www.france24.com/en/sport/x", "tennis court"),
    ("Chennai to host Total Chess World Championship Tour round", "https://www.fide.com/x", "chess board"),
    ("Norris wins season-opening Grand Prix", "https://www.skysports.com/f1/news/1", "racing circuit"),
    ("Sindhu reaches semi-final in Malaysia", "https://www.thehindu.com/sport/badminton/x", "badminton court"),
    ("Seahawks clinch playoff place with late touchdown", "https://www.skysports.com/nfl/news/1", "american football field"),
    ("Oilers lose in overtime", "https://www.cbc.ca/sports/hockey/nhl/x", "ice hockey rink"),
    ("India beat Germany in the FIH Pro League", "https://www.thehindu.com/sport/hockey/x", "hockey pitch"),
    ("South African sprinter Clarence Munyai dies at 28", "https://www.theguardian.com/sport/x", "runners"),
    ("Brisbane presents its Olympic Games plan", "https://rss.dw.com/x", sport.ANY)])
def test_the_right_sport(title, url, scene):
    assert sport.setting(story(title, url)) == scene


def test_other_stories_have_no_sport():
    for title in ("Trump won't sign chip bill", "Boxing Day sales rise in Britain", "Leaders race to agree a climate deal"):
        assert sport.setting(story(title, topics=["world", "economy"])) is None or ai.sport(title)
    assert sport.setting(story("AI beats a chess grandmaster", domain="AI", topics=["models"])) is None


def test_every_sport_has_enough_reviewed_pictures():
    lib = broll.library()[0]
    for scene in [*sport.SPORTS, sport.ANY]:
        entry = lib[scene]
        thin = scene in ("kabaddi mat", "dartboard", "gymnastics hall")          # few free pictures exist; neutral sport pictures fill up
        assert len(entry.get("pictures", [])) + len(entry.get("clips", [])) >= (1 if thin else 3), scene
    files = {}
    for scene in [*sport.SPORTS, sport.ANY]:
        for x in lib[scene].get("pictures", []):
            assert files.setdefault(x["file"], scene) == scene, x["file"]            # one picture, one sport


@pytest.mark.parametrize("have", (1, 4))
def test_nothing_from_outside_the_sport_is_shown(tmp_path, monkeypatch, have):
    asked = []
    def give(name, folder, k, seen, rng):
        asked.append(name)
        return [dict(file=f"broll{k}.jpg", term=name, credit="x", url=f"https://x/{k}")] if name == sport.ANY or asked.count(name) <= have else []
    monkeypatch.setattr(broll, "footage", lambda *a: [])
    monkeypatch.setattr(broll, "picture", give)
    monkeypatch.setattr(broll, "own", lambda *a: [])
    s = story("Man Utd beat Forest in the Premier League", text="The match in London ended 2-0.")
    s["beats"] += [dict(text="Paris and the parliament watched.")] * 4
    broll.scenes(s, lambda p: pytest.fail("the writer is not asked"))
    broll.prepare(s, tmp_path)
    shown = [c["term"] for c in s["broll"]]                 # a thin sport borrows neutral pictures, a well-stocked one repeats its own
    assert shown == ["football pitch"] * have + [sport.ANY] * (4 - have)
    assert s["broll"][0]["term"] == "football pitch"


def test_one_narrator_for_every_reel(monkeypatch):
    monkeypatch.delenv("NIS_VOICE", raising=False)
    monkeypatch.setattr(pipeline.db, "new_short", lambda *a: None)
    import json
    for domain, url in (("World", ["https://www.skysports.com/a", "https://www.bbc.co.uk/sport/a"]), ("World", ["https://www.dw.com/a", "https://www.bbc.co.uk/news/a"]), ("AI", ["https://openai.com/a"])):
        sid = pipeline.create(url, "Story", domain)
        assert json.loads((pipeline.folder(sid) / "request.json").read_text())["voice"] == voice.DIYA["en"]
    assert {voice.narrator(x) for x in voice.DIYA} == {"Diya"} and set(voice.DIYA.values()) <= set(voice.VOICES)


def test_the_voice_service_gets_more_than_one_chance(monkeypatch):
    import sys, time, types
    tries, waits = [], []
    class Busy:
        def __init__(self, *a, **k): tries.append(a[1])
        def stream_sync(self): raise OSError("busy")
    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=Busy))
    monkeypatch.setattr(time, "sleep", waits.append)
    with pytest.raises(OSError):
        voice.broadcast("Hello there.", voice.DIYA["en"], 1, .4)
    assert tries == [voice.DIYA["en"]] * 5 and sum(waits) > 45

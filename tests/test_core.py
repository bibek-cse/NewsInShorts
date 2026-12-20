import json, time
import pytest
from newsinshorts import db, pipeline, script, sources

PAGE = "NVS-03 is operationalised from December 03, 2026. The PNT service is restored with the four satellites. Coverage extends about 1,500 km."
def story(text, quote, hook="It is back."):
    return dict(hook=hook, beats=[dict(text=text, evidence=dict(source=0, quote=quote))])


def test_supported_sentence_passes():
    assert script.check(story("Four satellites now run it.", "restored with the four satellites"), [PAGE]) == []

def test_invented_quote_is_caught():
    assert "word for word" in script.check(story("It works.", "the service was hailed by experts worldwide"), [PAGE])[0][1]

def test_changed_number_is_caught():
    assert "7" in script.check(story("Seven satellites now run it.", "restored with the four satellites"), [PAGE])[0][1]
    assert script.check(story("It reaches 1500 km.", "Coverage extends about 1,500 km"), [PAGE]) == []

def test_curly_quotes_still_match():
    assert script.check(story("Fine.", "India's \"own\" system is here"), ["India’s “own” system\u00a0is here"]) == []

def test_bad_hook_number_is_caught():
    assert script.check(story("Four run it.", "restored with the four satellites", "99 satellites are back."), [PAGE])

def test_model_gets_one_retry_then_bad_beats_are_dropped():
    good = dict(text="Four satellites run it.", source=0, quote="restored with the four satellites")
    calls = []
    def ask(p):
        calls.append(p)
        return dict(hook="It is back.", hook_lines=["nope"], beats=[good, good, good, dict(text="9 more.", source=0, quote="made up words go here")])
    st = script.write([dict(publisher="ISRO", title="t", url="u", date="d", text=PAGE)], ask=ask)
    assert len(calls) == 2 and "failed these checks" in calls[1] and len(st["beats"]) == 3 and " ".join(st["hook_lines"]) == "It is back."

@pytest.mark.parametrize("u", ["http://www.nasa.gov/x", "https://nasa.gov.evil.com/", "https://evilnasa.gov/", "https://127.0.0.1/", "file:///etc/passwd",
                               "https://nasa.gov@evil.com/", "https://www.nasa.gov:8443/", "https://user@www.nasa.gov/"])
def test_only_official_hosts(u):
    assert sources.source_for(u) is None

def test_official_subdomain_allowed():
    assert sources.source_for("https://science.nasa.gov/a")["name"] == "NASA"

def test_same_event_from_two_publishers_is_one_story():
    now = time.time()
    mk = lambda p, t, s="": dict(url=t, domain="Space", publisher=p, title=t, summary=s, published=now)
    c = sources.cluster([mk("ISRO", "Update on GSLV-F18/NVS-03 Mission", "NVS-03 navigation satellite operational NavIC"), mk("PIB", "GSLV-F18/NVS-03 Mission", "NVS-03 navigation satellite NavIC launch"),
                         mk("NASA", "Roman telescope reveals Milky Way heart", "300 million stars")])
    assert sorted(len(x["items"]) for x in c) == [1, 2] and c[0]["publishers"] == ["ISRO", "PIB"]

def test_feed_parsing_drops_foreign_links():
    xml = b"""<rss version="2.0"><channel><title>x</title><item><title>Real &amp; new</title><link>https://www.nasa.gov/a</link><pubDate>Fri, 18 Dec 2026 11:30:00 GMT</pubDate></item>
    <item><title>Elsewhere</title><link>https://example.com/a</link><pubDate>Fri, 18 Dec 2026 11:30:00 GMT</pubDate></item></channel></rss>"""
    out = sources.read_source(dict(name="NASA", domain="Space", feed="f"), xml, "https://www.nasa.gov/feed/")
    assert [o["title"] for o in out] == ["Real & new"]

def test_sample_stories_have_captures_and_sources():
    from newsinshorts import ROOT
    for n in ("navic", "roman"):
        d = ROOT / "examples" / n
        s = json.loads((d / "story.json").read_text())
        for b in s["beats"]:
            assert (d / b["shot"]["file"]).exists() and b["evidence"]["source"] < len(s["sources"])

def test_folder_rejects_path_tricks():
    for bad in ("../../etc", "a/b/c/d/e", ""):
        with pytest.raises(ValueError):
            pipeline.folder(bad)

def test_unofficial_link_cannot_start_a_short():
    with pytest.raises(ValueError):
        pipeline.create(["https://example.com/story"])

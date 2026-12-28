import re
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

def test_bad_lines_are_dropped_and_thin_stories_rewritten():
    good = dict(text="Four satellites run it.", source=0, quote="restored with the four satellites")
    calls = []
    def ask(p):
        if "fact checker" in p:
            return dict(verdicts=[dict(id=i, supported=True) for i in range(9)])
        calls.append(p)
        return dict(hook="It is back.", hook_lines=["nope"], beats=[good, good, good, dict(text="9 more.", source=0, quote="made up words go here")])
    st = script.write([dict(publisher="ISRO", title="t", url="u", date="d", text=PAGE)], ask=ask)
    assert len(calls) == 1 and len(st["beats"]) == 3 and " ".join(st["hook_lines"]) == "It is back."

def test_thin_story_is_rewritten_then_refused():
    calls = []
    def ask(p):
        calls.append(p)
        return dict(hook="It is back.", beats=[dict(text="9 more.", source=0, quote="made up words go here")])
    with pytest.raises(ValueError, match="fact check"):
        script.write([dict(publisher="ISRO", title="t", url="u", date="d", text=PAGE)], ask=ask)
    assert len(calls) == 3 and "failed these checks" in calls[1]

@pytest.mark.parametrize("u", ["http://www.openai.com/x", "https://openai.com.evil.com/", "https://evilesa.int/", "https://127.0.0.1/", "file:///etc/passwd",
                               "https://openai.com@evil.com/", "https://www.openai.com:8443/", "https://user@www.openai.com/"])
def test_only_official_hosts(u):
    assert sources.source_for(u) is None

def test_official_subdomain_allowed():
    assert sources.source_for("https://www.anthropic.com/a")["name"] == "Anthropic"

def test_same_event_from_two_publishers_is_one_story():
    now = time.time()
    mk = lambda p, t, s="": dict(url=t, domain="Space", publisher=p, title=t, summary=s, published=now)
    c = sources.cluster([mk("ISRO", "Update on GSLV-F18/NVS-03 Mission", "NVS-03 navigation satellite operational NavIC"), mk("PIB", "GSLV-F18/NVS-03 Mission", "NVS-03 navigation satellite NavIC launch"),
                         mk("NASA", "Roman telescope reveals Milky Way heart", "300 million stars")])
    assert sorted(len(x["items"]) for x in c) == [1, 2] and c[0]["publishers"] == ["ISRO", "PIB"]

def test_feed_parsing_drops_foreign_links():
    xml = b"""<rss version="2.0"><channel><title>x</title><item><title>AI &amp; new</title><link>https://www.openai.com/a</link><pubDate>Fri, 18 Dec 2026 11:30:00 GMT</pubDate></item>
    <item><title>AI elsewhere</title><link>https://example.com/a</link><pubDate>Fri, 18 Dec 2026 11:30:00 GMT</pubDate></item></channel></rss>"""
    out = sources.read_source(dict(name="OpenAI", domain="AI", feed="f"), xml, "https://www.openai.com/feed/")
    assert [o["title"] for o in out] == ["AI & new"]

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


TWTR = "The isolated prop work was conducted in the Low-Speed Aeroacoustics Wind Tunnel at NASA Langley Research Center in 2026. The rig was tested in 2025."

def test_past_event_told_as_a_plan_is_caught():
    """Regression: the first automatic edition said 2026 tests were planned; the page said they had happened."""
    b = script.check(story("More tests are planned for 2026.", "The isolated prop work was conducted in the Low-Speed Aeroacoustics Wind Tunnel at NASA Langley Research Center in 2026.", "A new rig."), [TWTR])
    assert any("future" in m for _, m in b)

def test_number_must_be_in_the_quote_itself():
    s = story("A new rig.", "The rig was tested in 2025", "A new rig.")
    s["beats"].append(dict(text="It ran in 2026.", evidence=dict(source=0, quote="The rig was tested in 2025")))
    assert "does not contain this number" in script.check(s, [TWTR])[0][1]

def test_dropped_not_is_caught():
    assert script.check(story("The rig was flown.", "the rig was not flown by the team"), ["So far the rig was not flown by the team."])

def test_judge_fails_closed():
    s = story("Four run it.", "restored with the four satellites")
    assert len(script.judge(s, [PAGE], lambda p: dict(verdicts=[]))) == 2
    assert script.judge(s, [PAGE], lambda p: dict(verdicts=[dict(id=0, supported=True), dict(id=1, supported=False, reason="no")]))[0][0] == 0

def test_date_without_time_zone():
    xml = b"<rss version='2.0'><channel><item><title>AI model announcement</title><link>https://openai.com/a</link><pubDate>Sat, 19 Dec 2026 17:25:00</pubDate></item></channel></rss>"
    assert len(sources.read_source(dict(name="OpenAI", domain="AI", feed="f"), xml, "https://openai.com/x")) == 1

def test_ranking_survives_a_bad_answer():
    c = [dict(domain="A", title=str(i), items=[dict(summary="")]) for i in range(3)]
    assert [x["title"] for x in script.choose(c, 2, lambda p: dict(picks=[2, 99, 2]))] == ["2", "0", "1"]
    assert len(script.choose(c, 2, lambda p: {})) == 3


def test_difference_needs_exact_quotes_from_both_sides():
    S = [dict(text="The agency confirmed 42 people were rescued on Friday.", outlet=False), dict(text="Officials rescued 47 people on Friday, reports said.", outlet=True)]
    d = dict(about="rescued", news=dict(source=1, quote="Officials rescued 47 people on Friday"), official=dict(source=0, quote="The agency confirmed 42 people were rescued"))
    assert len(script.real_differences([d], S)) == 1
    assert not script.real_differences([dict(d, news=dict(source=1, quote="Officials rescued 52 people on Friday"))], S)      # invented
    assert not script.real_differences([dict(d, news=d["official"])], S)                                                     # not a channel
    assert not script.real_differences("none", S)

def test_only_open_licences():
    from newsinshorts import explore
    mk = lambda lic, i, **k: dict(index=i, title=f"File:P{i}.jpg", imageinfo=[dict(dict(mime="image/jpeg", width=3000, height=2000, url="u", descriptionurl="d", extmetadata=dict(LicenseShortName=dict(value=lic), Artist=dict(value=f"<a>A{i}</a>"))), **k)])
    ls = ["CC BY-SA 4.0", "CC BY 2.0", "CC0", "Public domain", "CC BY-NC 2.0", "CC BY-ND 4.0", "Fair use", ""]
    got = explore.choose_photos([mk(l, i) for i, l in enumerate(ls)] + [mk("CC0", 20, width=600)], 20)
    assert [g["licence"] for g in got] == ls[:4] and got[0]["credit"] == "Photo: A0, CC BY-SA 4.0"

def test_private_crime_is_never_automated():
    import re
    assert re.search(sources.SENSITIVE, "Man arrested over stabbing", re.I) and not re.search(sources.SENSITIVE, "Central bank cuts rates", re.I)

def test_only_the_three_sections_are_polled():
    assert list(sources.registry()["groups"]) == ["AI", "World", "Trending"]
    for src in sources.all_sources():
        assert src["domain"] in ("AI", "World", "Trending") or src["domain"] == "Check" and src["learn"]        # fact checkers serve the weekly video only
        if src.get("api") != "github":
            assert src.get("learn") or src["name"] in {o["name"] for o in sources.owners(src.get("feed") or src["listing"])}
    assert sources.source_for("https://github.com/owner/repo")["name"] == "GitHub"
    assert not sources.source_for("https://www.example.org/")


def test_github_trending_skips_lists_and_forks(monkeypatch):
    from newsinshorts import ai
    repo = lambda name, desc, **k: dict(dict(name=name, full_name="o/" + name, html_url="https://github.com/o/" + name, description=desc,
                                             created_at="2026-12-20T00:00:00Z", topics=["ai-agent"], fork=False, archived=False), **k)
    items = [repo("agentkit", "An open-source framework to build AI agents that use tools"),
             repo("awesome-agents", "Awesome list of AI agents and LLM tools"),
             repo("fork", "An open-source framework to build AI agents that use tools", fork=True),
             repo("short", "agents")]
    assert ai.relevant(items[0]["description"], "", "Trending")
    import json
    gh = next(x for x in sources.all_sources() if x.get("api") == "github")
    got = sources.read_source(gh, json.dumps(dict(items=items)).encode(), "https://api.github.com/")
    assert [g["url"] for g in got] == ["https://github.com/o/agentkit"]


def test_world_needs_a_public_affairs_topic():
    from newsinshorts import ai
    assert ai.relevant("UN warns of cholera outbreak as Sudan aid stalls", "", "World")
    assert not ai.relevant("Star striker signs record transfer deal", "", "World")
    assert not re.search(sources.SENSITIVE, "UN foreign affairs ministers meet in Geneva", re.I)


def test_cross_checked_line_needs_two_channels():
    T = ["The mine was suspended on Friday after a spill of 300 litres.", "Officials suspended the mine on Friday after 300 litres spilled."]
    s = story("The mine was suspended after a 300 litre spill.", "suspended on Friday after a spill of 300 litres", "A mine is suspended.")
    assert "second" in script.check(s, T, pairs=True)[0][1]
    s["beats"][0]["evidence"]["also"] = dict(source=1, quote="suspended the mine on Friday after 300 litres spilled")
    assert script.check(s, T, pairs=True) == []
    s["beats"][0]["evidence"]["also"]["source"] = 0
    assert script.check(s, T, pairs=True)

def test_explore_must_name_its_subject_first():
    """Regression: a live Sundarbans short opened with 'Most of it is in India'."""
    T = ["The Sundarbans covers 10,000 km of land and water, more than half of it in India."]
    q = "more than half of it in India"
    assert script.check(story("Most of it is in India.", q), T, "Sundarbans")[0][0] == -1
    assert not script.check(story("The Sundarbans lies mostly in India.", q), T, "Sundarbans")


def test_hindi_numbers_compare_by_value():
    from newsinshorts import hindi as H
    assert H.values("over 300 million stars") == H.values("30 करोड़ से ज़्यादा तारे") == {3e8}
    assert H.values("1,500 km") == H.values("१५०० किलोमीटर")
    assert H.sound("It has 300 million stars in it.", "इसमें 3 करोड़ तारे दिखाई देते हैं।") == "the numbers changed"
    assert H.sound("It has 12 stars in view.", "It has 12 stars here.") == "not in Hindi"

def test_hindi_edition_is_refused_when_the_second_reading_disagrees():
    from newsinshorts import hindi as H
    st = dict(id="a", hook="It is back.", beats=[dict(text="It is back."), dict(text="4 satellites run it now.")])
    say = lambda ok: lambda p: dict(verdicts=[dict(id=0, supported=True), dict(id=1, supported=ok)]) if "check Hindi" in p else dict(hook="यह वापस आ गया।", beats=["अब इसे 4 उपग्रह चलाते हैं।"])
    assert H.edition(st, say(True))["id"] == "a-hi"
    with pytest.raises(ValueError):
        H.edition(st, say(False))

def test_price_needs_a_recent_date():
    import datetime as dt
    from newsinshorts import shop
    p = dict(stores=[dict(name="A", url="u", price=4990, checked="2026-12-19"), dict(name="B", url="u", price=4790, checked="2026-12-10"), dict(name="C", url="u", price=4790)])
    assert ["price" in s for s in shop.prices(p, dt.date(2026, 12, 20))] == [True, False, False]
    assert shop.rupees(124999) == "₹1,24,999" and shop.rupees(499) == "₹499" and shop.rupees(12345678) == "₹1,23,45,678"

def test_seasons_wrap_the_new_year():
    import datetime as dt
    from newsinshorts import shop
    assert shop.season(dt.date(2026, 12, 20))["id"] == shop.season(dt.date(2027, 1, 3))["id"] == "newyear"
    assert shop.season(dt.date(2027, 10, 20))["id"] == "diwali"

def test_product_facts_are_checked_against_the_maker():
    import datetime as dt
    from newsinshorts import shop
    p = shop.products()[0]
    page = " . ".join(x["quote"] for x in p["points"])
    st = shop.story(p, dict(url=p["page"]), "x", "af_sweet", dt.date(2026, 12, 20))
    assert script.check(st, [page], shop=True) == []
    assert script.check(st, [page.replace("50 hours", "30 hours")], shop=True)
    assert not sources.source_for(p["page"]) and not sources.source_for("https://www.amazon.in/x")


def test_root_copy_of_the_app_is_current():
    """The app also opens if GitHub Pages serves the main branch. After editing web/site run: cp web/site/* ."""
    from newsinshorts import ROOT
    for f in (ROOT / "web" / "site").iterdir():
        assert (ROOT / f.name).read_bytes() == f.read_bytes(), f.name


def test_edition_rotates_publishers(monkeypatch):
    from newsinshorts import publish
    def item(pub):
        return dict(publisher=pub,title="New AI model",url=f"https://{pub.lower()}.com/news",summary="")
    pool = [dict(title="AI release",score=50,items=[item(name)]) for name in ("OpenAI","Anthropic")]
    monkeypatch.setattr(sources,"topics",lambda *a: {"AI":pool})
    past = dict(lang="en",domain="AI",sources=[item("OpenAI")],topics=["models"])
    assert publish.ai_queue(dict(shorts=[past],seen=[]), signals=([], []))[0]["items"][0]["publisher"] == "Anthropic"


def test_each_short_goes_online_and_a_failed_push_does_not_stop_the_edition(tmp_path, monkeypatch):
    from newsinshorts import publish
    ok, bad, log = tmp_path / "ok.sh", tmp_path / "bad.sh", []
    ok.write_text('echo "Online $1"'); bad.write_text("echo no; exit 1")
    monkeypatch.setenv("NIS_PUSH", str(ok)); publish.put_online("site", log.append)
    monkeypatch.setenv("NIS_PUSH", str(bad)); publish.put_online("site", log.append)
    assert log == ["Online site", "no"]


def test_a_numbered_line_becomes_an_exact_quote():
    """Regression: small models miscopied quotes, so 10 of 11 stories were thrown away."""
    L = [script.lines_of(PAGE)]
    assert len(L[0]) == 3 and all(script.norm(x) in script.norm(PAGE) for x in L[0])
    assert script.cited("[0.1]", L) == dict(source=0, quote="The PNT service is restored with the four satellites.")
    assert script.cited("0.9", L)["source"] == script.cited(None, L)["source"] == script.cited("2.0", L)["source"] == -1
    long = "The team flew the rig in the tunnel for nine days, and it measured the loads on each blade while the wing turned, which had not been tried before at this size; the data is open."
    assert len(script.lines_of(long)) == 2 and " ".join(script.lines_of(long)) == long
    assert script.lines_of("It was built by the U.S. Navy in a small yard.") == ["It was built by the U.S. Navy in a small yard."]


def test_only_the_hook_is_rewritten_and_orphans_are_refused():
    def ask(p):
        if "fact checker" in p:
            return dict(verdicts=[dict(id=i, supported=not (i == 0 and "CLAIM: Amazing news" in p)) for i in range(9)])
        if "Write one eye-catching line" in p:
            return dict(hook="India's satellites are back.")
        return dict(hook="Amazing news", beats=[dict(text=t, cite=c) for t, c in ((first, "0.1"), ("Service began on December 03, 2026.", "0.0"), ("Coverage reaches about 1,500 km.", "0.2"))])
    src = [dict(publisher="ISRO", title="t", url="u", date="d", text=PAGE)]
    first = "The PNT service runs on four satellites."
    assert script.write(src, ask=ask)["hook"] == "India's satellites are back."
    first = "It runs on four satellites."
    with pytest.raises(ValueError, match="does not say who"):
        script.write(src, ask=ask)


def test_broken_hindi_does_not_survive_the_way_back():
    """Regression: a live Hindi short said 'bear' where the English said 'mission'."""
    from newsinshorts import hindi as H
    st = dict(id="a", hook="It is back.", beats=[dict(text="It is back."), dict(text="4 satellites run it now.")])
    tr = lambda t, a="English (en)", b="Hindi (hi)": ("यह 4 भालू वापस आ गया।" if "4" in t else "यह वापस आ गया।") if b.startswith("Hindi") else t
    assert H.edition(st, lambda p: dict(verdicts=[dict(id=0, same=True), dict(id=1, same=True)]), tr)["lang"] == "hi"
    with pytest.raises(ValueError, match="bear"):
        H.edition(st, lambda p: dict(lines=[dict(id=1, hindi="यह 4 भालू है।")]) if "were refused" in p else dict(verdicts=[dict(id=0, same=True), dict(id=1, same=False, reason="satellites became a bear")]), tr)
    fix = lambda p: dict(lines=[dict(id=1, hindi="अब इसे 4 उपग्रह चलाते हैं।")]) if "were refused" in p else dict(verdicts=[dict(id=0, same=True), dict(id=1, same="reason" not in p or "B: अब" in p)])
    assert H.edition(st, fix, tr)["beats"][1]["text"] == "अब इसे 4 उपग्रह चलाते हैं।"
    assert H.sound("It fills two-thirds of the park.", "यह पार्क के दो-तिहाई हिस्से में है।") is None


def test_lines_copied_from_the_page_are_refused():
    q = "Wet alluvial grasslands occupy nearly two-thirds of the park area and are maintained by annual flooding and burning."
    assert script.copied(q, q) and not script.copied("Grasslands cover nearly two-thirds of the park, kept open by yearly floods and fire.", q)


def test_true_lines_that_copy_the_page_are_said_again():
    page = "Wet alluvial grasslands occupy nearly two-thirds of the park area and are maintained by annual flooding and burning. " + PAGE
    def ask(p):
        if "fact checker" in p:
            return dict(verdicts=[dict(id=i, supported=True) for i in range(9)])
        if "word for word" in p:
            return dict(lines=[dict(id=0, text="Grasslands cover nearly two-thirds of the park, kept open by yearly floods and fire.")])
        return dict(hook="Grass rules this park.", beats=[dict(text=page.split(". ")[0] + ".", cite="0.0"), dict(text="Service began on December 03, 2026.", cite="0.1"), dict(text="Coverage reaches about 1,500 km.", cite="0.3")])
    st = script.write([dict(publisher="X", title="t", url="u", date="d", text=page)], ask=ask)
    assert st["beats"][0]["text"].startswith("Grasslands cover")


def test_other_languages_on_the_page_are_never_cited():
    """Regression: an English short about the Great Barrier Reef cited the Russian tab of its UNESCO page."""
    en = "The reef is a place of remarkable variety and beauty on the north-east coast of Australia."
    other = ["Большой Барьерный Риф – исключительно живописная местность у побережья Австралии, самое крупное скопление рифов.",
             "Site d'une variété et d'une beauté remarquables sur la côte nord-est de l'Australie, il contient le plus grand ensemble de récifs."]
    assert script.lines_of("\n".join([other[0], en, other[1]])) == [en]


def test_routine_notices_are_not_news():
    import re
    from newsinshorts import publish
    hit = lambda t: bool(re.search(publish.ROUTINE, t, re.I))
    assert hit("Federal Reserve Board invites comment on a proposal") and hit("CISA Adds 10 Known Exploited Vulnerabilities to Catalog") and not hit("Webb sees the first stars form")


def _post(url, title, hours=1, summary="", **k):
    return dict(url=url, title=title, summary=summary, published=time.time() - hours * 3600, **k)


def test_a_scan_takes_every_site_before_taking_a_second_post():
    from newsinshorts import watch
    now = time.time()
    lab = [_post(f"https://openai.com/{i}", f"GPT model update number {i}", i) for i in range(1, 9)]
    other = [_post("https://www.anthropic.com/a","Claude gains new tools",1.5),
             _post("https://www.anthropic.com/b","Our annual report"),
             _post("https://www.anthropic.com/c","Claude model update",144)]
    found = [(dict(name="OpenAI",domain="AI"), lab, None), (dict(name="Anthropic",domain="AI"), other, None)]
    got = [i["url"][-1] for _, i in watch.pick(found, set(), now)]
    assert got == ["1","a","2","3"]
    assert not watch.pick(found, {watch.key(i["url"]) for _, i in watch.pick(found, set(), now, per=99)}, now)


def test_channels_give_only_their_own_feed_text():
    from newsinshorts import watch
    i = _post("https://www.bbc.com/a", "Leaders meet for climate talks", summary="Leaders meet for climate talks. Ministers from 40 countries arrive on Monday. Talks last two weeks in all. More text that is left out here. Continue reading...")
    assert watch.teaser(dict(outlet=True), i) == ["Ministers from 40 countries arrive on Monday."]


def test_syndicated_news_is_excluded_even_with_an_ai_title():
    from newsinshorts import watch
    assert not watch.wanted(dict(title="AI models",summary=""),dict(domain="AI",outlet=True))


def test_the_phone_agent_picks_the_right_lines():
    import shutil, subprocess
    from newsinshorts import ROOT
    if not shutil.which("node"):
        pytest.skip("needs node")
    js = """import {choose} from './agent.mjs';
      const T=['a b c d','e f g h','i j k l','m n o p'];
      console.log(JSON.stringify(choose([1,0,0],[[.99,.1,0],[.99,.11,0],[.6,.8,0],[0,0,1]],T)))"""
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp()); shutil.copy(ROOT / "web/site/agent.js", d / "agent.mjs"); (d / "t.mjs").write_text(js)
    out = json.loads(subprocess.run(["node", str(d / "t.mjs")], capture_output=True, text=True, check=True).stdout)
    assert out[0] == 0 and 1 not in out and 2 in out         # close to the headline, and never the same thing twice


def test_private_tragedy_in_hindi_is_never_automated():
    import re
    hit = lambda t: bool(re.search(sources.SENSITIVE, t, re.I))
    assert hit("सातवीं मंजिल से गिरी तीन साल की बच्ची, मौके पर हुई मौत") and hit("युवक की हत्या, दो गिरफ्तार") and not hit("भारत ने नया उपग्रह लॉन्च किया")


def test_bulletins_and_other_languages_are_not_shorts():
    from newsinshorts import watch
    ok = lambda t: watch.wanted(dict(title=t, summary=""), dict(name="OpenAI", domain="AI"))
    assert not ok("Afghanistan: Humanitarian Access Snapshot (November 2026)") and not ok("Ecuador: ENOS - Lluvia e inundaciones - Flash Update No. 04")
    assert ok("New machine learning tools for radiology")
    assert not ok("UK secures £1.2 billion in fishing quota deals for 2027")


def test_lines_that_repeat_the_headline_are_dropped():
    from newsinshorts import watch
    t = "Successful Development of Crew Module Up-righting System (CMUS) for Gaganyaan G1"
    assert not watch.says_more("Successful Development of Crew Module Up-righting System (CMUS) for Gaganyaan G1 mission", t)
    assert not watch.says_more("/ Successful Development of CMUS for Gaganyaan G1 mission", t)
    assert watch.says_more("Ensuring up-right position of Crew Module after splashdown in sea is one of the important crew safety requirements.", t)


def test_library_is_complete_and_free():
    from newsinshorts import broll
    scenes, places = broll.library()
    assert len(scenes) > 50 and len(places) > 45 and all(set(broll.USUAL[d]) <= set(scenes) for d in broll.USUAL)
    for x in [*scenes.values(), *places.values()]:
        assert (x["pictures"] or x["clips"]) and all(broll.FREE.match(p["credit"].rsplit(", ", 1)[1]) and p["file"] for p in x["pictures"])
    assert broll.FREE.match("CC0") and broll.FREE.match("CC BY 4.0") and not broll.FREE.match("CC BY-SA 4.0") and not broll.FREE.match("CC BY-NC 2.0")


def test_places_follow_the_story():
    from newsinshorts import broll
    assert broll.places("China and the US extend the truce")[:1] == ["Beijing"] and "Washington" in broll.places("China and the US extend the truce")
    assert broll.places("Tell us more about it") == []
    s = dict(title="US and China extend trade truce", beats=[dict(text="US and China extend trade truce"), dict(text="Tariffs stay where they are."), dict(text="Japan welcomed it.")])
    broll.scenes(s, lambda _: {"scenes": [{"id": 1, "shots": ["container port", "made up scene"]}, {"id": 9, "shots": []}]})
    assert s["beats"][0]["scenes"][0] in ("Washington", "White House") and s["beats"][1]["scenes"] == ["container port"] and s["beats"][2]["scenes"][0] == "Tokyo"
    broll.scenes(s, lambda _: 1 / 0)                               # a broken answer falls back to key words
    assert s["beats"][1]["scenes"] == ["container port"]


def test_sound_effects_track_length():
    from newsinshorts.cinema import track, SR
    fx = track([(0.05, "impact"), (2.4, "whoosh"), (3.1, "pop")], 4.0)
    assert len(fx) == int(4 * SR) + 1 and abs(fx).max() > 0


def test_coverr_results_become_credited_clips(monkeypatch):
    from newsinshorts import broll
    class R:
        def raise_for_status(self): pass
        def json(self): return {"hits": [{"duration": "10.5", "urls": {"mp4_download": "https://storage.coverr.co/v/1.mp4"}, "creator": {"name": "Ana"}, "canonical_url": "https://coverr.co/videos/servers"},
                                         {"duration": 3, "urls": {"mp4_download": "https://storage.coverr.co/v/2.mp4"}}]}
    monkeypatch.setattr(broll.httpx, "get", lambda *a, **k: R())
    got = list(broll.search_coverr("data center servers", "k"))
    assert len(got) == 1 and got[0]["credit"] == "Stock footage: Ana / Coverr" and got[0]["provider"] == "coverr"


def test_backgrounds_are_looked_at():
    import numpy as np, cv2
    from newsinshorts import broll
    assert broll.looks_bad(np.full((720, 405, 3), 255, np.uint8)) == "blank"
    slide = np.full((720, 405, 3), 40, np.uint8)
    for k in range(12):
        cv2.putText(slide, "words on a title slide", (12, 60 + 50 * k), 0, 1.0, (250, 250, 250), 2)
    assert broll.looks_bad(slide) == "text"
    y, x = np.mgrid[0:720, 0:405]
    field = np.stack([60 + 90 * y / 720, 90 + 40 * np.sin(x / 40), 160 - 90 * y / 720], 2).astype(np.uint8)
    assert broll.looks_bad(field) is None


def test_a_single_outlet_claim_names_the_outlet():
    from newsinshorts import script
    src = [dict(publisher="BBC News"), dict(publisher="DW")]
    texts = ["The port reopened on Monday after 2 days of talks.", "Officials said the port reopened on Monday morning."]
    beats = [dict(text="The port reopened on Monday.", evidence=dict(source=0, quote="The port reopened on Monday", also=dict(source=1, quote="the port reopened on Monday morning"))),
             dict(text="Talks lasted 2 days.", evidence=dict(source=0, quote="after 2 days of talks", also=dict(source=1, quote="Officials said the port reopened")))]
    s = dict(hook="Port reopens on Monday", beats=beats)
    script.attribute(s, src, texts)
    script.credit(s)
    assert beats[0]["text"] == "The port reopened on Monday." and "also" in beats[0]["evidence"]
    assert beats[1]["text"] == "Talks lasted 2 days, BBC News reports." and beats[1]["evidence"]["by"] == "BBC News"
    assert script.check(s, texts, pairs=True) == []


def test_breaking_needs_three_outlets_and_is_called_once():
    import time
    from newsinshorts import watch
    now = time.time()
    row = lambda p, u: dict(url=u, title="Strong earthquake strikes northern Japan coast", summary="A strong earthquake struck northern Japan on Friday, officials said.", published=now - 3600, publisher=p, domain="World")
    found = [(dict(name=n, agency=True), [row(n, f"https://www.{h}/a")], None) for n, h in (("BBC News", "bbc.com"), ("DW", "dw.com"), ("NPR", "npr.org"))]
    hot = watch.breaking(found, [], now)
    assert hot and hot["outlets"] == 3
    assert watch.breaking(found, [hot], now + 3 * 3600) is None and watch.breaking(found[:2], [], now) is None


def test_typing_follows_the_spoken_words():
    from newsinshorts.voice import align
    out = align("Scores rose 5.2 points.".split(), [("Scores", .1, .3), ("rose", .5, .2), ("5.2", .8, .4), ("points", 1.3, .4)], 1.8, .1)
    assert [round(a, 1) for a, _ in out] == [0.0, .4, .7, 1.2]
    assert align(["one"], [], 1, 0) is None


def test_world_headlines_name_the_countries():
    from newsinshorts import script
    names = script.who(["US and China extend trade truce until July 2027", "U.S. and China agree to extend trade truce"])
    assert names[:2] == ["US", "China"]
    assert script.unnamed(dict(hook="Six-month truce extends", beats=[dict(text="The truce covers six months.")]), names)
    assert script.unnamed(dict(hook="US and China extend truce", beats=[dict(text="It runs six months.")]), names) == []
    assert script.unnamed(dict(hook="Chip rules eased", beats=[]), []) == []


def test_conflict_scripts_must_give_both_sides():
    from newsinshorts import script
    s = dict(hook="Truce begins", beats=[dict(text="Russia accused Ukraine of violating the truce.")])
    assert "Ukraine also" in script.unfair(s, ["text"], lambda _: {"fair": False, "missing": "Ukraine also accused Russia."})
    assert script.unfair(s, ["text"], lambda _: {"fair": True}) is None
    assert script.unfair(dict(hook="Port opens", beats=[dict(text="Trade grew.")]), ["t"], lambda _: 1 / 0) is None


def test_deaths_name_the_side_the_source_names():
    from newsinshorts import script
    q = dict(source=0, quote="after a Russian missile and drone barrage killed 17 people, wounded dozens")
    assert "russian" in script.unattributed(dict(text="A barrage killed 17 people before the truce.", evidence=q))
    assert script.unattributed(dict(text="A Russian barrage killed 17 people before the truce.", evidence=q)) is None
    assert script.unattributed(dict(text="The truce began at 11 p.m.", evidence=q)) is None


def test_bengali_and_hindi_lines_have_no_missing_letters():
    from newsinshorts import documentary as D
    for lang, text in (("bn", "রাশিয়া, GPT-6.3 Astra ৭৭.২%"), ("hi", "रूस, GPT-6.3 और “ट्रंप” 77.2%")):
        for font, part in D.Face(80, lang).runs(text):
            if "NotoSans" in font.path:
                assert all(ord(c) in D.glyphs(lang) for c in part)
            else:
                assert all(ord(c) < 0x2100 and not 0x900 <= ord(c) < 0xA00 for c in part)


def test_world_titles_do_not_borrow_an_outlets_name():
    from newsinshorts.discovery import title_of
    s = dict(domain="World", lang="en", hook="Russia and Ukraine agree a truce", text="x", sources=[dict(publisher="PBS News", title="Truce", url="https://www.pbs.org/x")])
    assert title_of(s) == "Russia and Ukraine agree a truce | World News"


def story_item(**k):
    return dict(dict(id="a-story-1", pair="a-story", lang="en", domain="World", hook="Leaders agree a <truce>", text="Leaders agreed a truce. It starts today. Two outlets confirm it.", added=1000,
                     duration=33, topics=[], youtube="abcdefghijk", ytAt=2000, sources=[dict(publisher="PBS News", title="Truce & talks", url="https://www.pbs.org/x", date="25 Dec 2026")],
                     proof=[dict(source=0, quote="They agreed.")]), **k)


def test_app_accepts_every_outlet_we_follow():
    import json, re
    app = (__import__("newsinshorts").ROOT / "web/site/app.js").read_text(encoding="utf-8")
    assert json.loads(re.search(r"let publishers = (\{.*?\});", app).group(1)) == sources.publishers()


def test_story_pages_and_feeds(tmp_path):
    import json, re, xml.dom.minidom as dom
    from newsinshorts import pages
    feed = dict(shorts=[story_item(), story_item(id="a-story-1-hi", lang="hi", hook="समझौता", youtube="queued"), story_item(id="later", pair="later", added=9e9)])
    wire = dict(items=[], world=[dict(title="Truce holds", published=2000, domain="World", links=[dict(publisher="DW", title="Truce holds", url="https://dw.com/a"), dict(publisher="NPR", title="Truce", url="https://npr.org/b")])])
    changed = pages.build(feed, wire, tmp_path, now=3000)
    assert "[DW](https://dw.com/a), [NPR](https://npr.org/b)" in (tmp_path / "latest.md").read_text(encoding="utf-8")
    page = (tmp_path / "news/a-story-1.html").read_text(encoding="utf-8")
    ld = json.loads(re.search(r'ld\+json">(.*?)</script>', page, re.S).group(1))
    assert ld["@type"] == "NewsArticle" and ld["video"]["embedUrl"].endswith("abcdefghijk") and ld["headline"] == "Leaders agree a <truce>"
    assert "<truce>" not in page.replace(json.dumps(ld["headline"])[1:-1], "") and 'hreflang="hi"' in page
    assert not (tmp_path / "news/later.html").exists() and len(changed) == 3
    for f in ("sitemap.xml", "news-sitemap.xml", "rss.xml"):
        dom.parse(str(tmp_path / f))
    items = json.loads((tmp_path / "news.json").read_text(encoding="utf-8"))["items"]
    assert items[0]["_newsinshorts"]["sources"][0]["publisher"] == "PBS News" and items[1]["_newsinshorts"]["youtube"] is None
    assert pages.build(feed, wire, tmp_path, now=3000) == []
    assert pages.youtube(story_item(ytAt=5000), now=3000) is None          # private until its release time


def test_picture_post(tmp_path, monkeypatch):
    from PIL import Image
    from newsinshorts import post
    (tmp_path / "media").mkdir()
    monkeypatch.setattr(post, "background", lambda *a: (None, None))
    s = story_item(lang="bn", hook="নেতারা যুদ্ধবিরতিতে সম্মত")
    post.make(tmp_path, s)
    assert Image.open(tmp_path / "media/a-story-1-post.jpg").size == (1080, 1350) and s["post"] == post.VERSION


def test_translation_quotes():
    assert script.unquote('"पूरा वाक्य"') == "पूरा वाक्य"
    assert script.unquote('स्काईफॉल" नामक एजेंट') == "स्काईफॉल नामक एजेंट"
    assert script.unquote('"स्काईफॉल" नामक एजेंट') == '"स्काईफॉल" नामक एजेंट'


def test_headline_cannot_invent_the_action():
    call = "In call with Macron, Iranian president rejects cyberattack accusations"
    assert script.invented("Macron meets Iranian president over cyberattack claims", call) == "meets"
    assert script.invented("Iranian president rejects French cyberattack claims", call) is None
    assert script.invented("Quake kills 12 in Peru", "Peru earthquake death toll rises to 12") is None


def test_world_headlines_for_agents():
    from newsinshorts import watch
    row = lambda pub, url: dict(domain="World", publisher=pub, title="US and China extend trade truce until July", summary="", url=url, published=9000)
    found = [(dict(agency=True, name=p, domain="World"), [row(p, u)], None) for p, u in (("DW", "https://www.dw.com/a?x=1"), ("NPR", "https://www.npr.org/b"))]
    got = watch.headlines(found, 10000)
    assert [l["url"] for l in got[0]["links"]] == ["https://www.dw.com/a", "https://www.npr.org/b"]


def test_dramatic_pictures_need_the_word():
    from newsinshorts import broll
    story = dict(domain="World", title="Trump weighs military action against Cuba")
    assert broll.fitting(["volcano", "dna strand", "microphone"], story, story["title"] + " Diaz-Canel warned of severe consequences.") == ["microphone"]
    assert broll.fitting(["volcano"], story, "The volcano erupted at dawn.") == ["volcano"]
    assert broll.fitting(["newspapers", "stock exchange"], dict(domain="AI"), "The best rate rose.") == []


def test_sport_countries_and_the_press():
    from newsinshorts import ai
    assert "sports" in ai.topics("Gukesh holds Sindarov to a draw in world championship game one", "", "", "World")
    assert ai.relevant("India beat Australia by 5 wickets in third Test", "", "World") and not ai.relevant("Transfer gossip: who is next?", "football", "World")
    assert "sports" not in ai.topics("Japan and US leaders discuss trade at summit", "", "", "World")
    assert ai.countries("Macron urges Putin to extend truce") == ["russia", "france"]
    found = ai.topics("TSMC to build second chip plant in Japan", "The Taiwanese firm", "https://www.japantimes.co.jp/x", "AI")
    assert {"chips", "around", "japan"} <= set(found)
    assert not sources.sensitive("18-year-old wins junior chess title", True) and sources.sensitive("18-year-old held after robbery")
    bbc = "https://www.bbc.co.uk/news/articles/abc"
    assert {o["domain"] for o in sources.owners(bbc)} == {"AI", "World"} and sources.source_for(bbc, "AI")["domain"] == "AI"
    assert ai.allowed(dict(domain="AI", url=bbc, publisher="BBC News", title="OpenAI releases a new AI model", summary=""))


def test_lessons_and_ranking(monkeypatch, tmp_path):
    from newsinshorts import ai, learn, music, publish
    ids = [x["id"] for rows in learn.series().values() for x in rows]
    assert len(ids) == len(set(ids)) > 55 and all(sources.source_for(u, "AI")["learn"] or "openai" in u for rows in learn.series().values() for x in rows for u in x["urls"] if "help.openai.com" not in u)
    first = learn.queue({})[0]
    assert learn.queue(dict(learned={first["lesson"]: 9e9}))[0]["lesson"] != first["lesson"]
    text = "Lead one.\n\n== History ==\n" + "old " * 60 + "\n\n== How it works ==\n" + "step " * 60
    got = learn.sections(text, "how")
    assert "Lead one" in got and "step" in got and "old" not in got
    row = lambda n, m, s: dict(name=n, maker=m, score=s, low=s - 5, high=s + 5)
    found = {k: (label, phrase, [row("A 2", "OpenAI", 1500), row("B 3", "Google", 1495 if k == "text" else 1400), row("C", "Meta", 1300)], "2026-12-24") for k, label, phrase in learn.SKILLS[:3]}
    story, texts = learn.ranking_story(found, "which-ai-1", "en-US-EmmaMultilingualNeural")
    assert script.check(story, texts) == [] and "almost level" in story["beats"][1]["text"] and "ahead of B 3" in story["beats"][2]["text"]
    assert ai.allowed(story | {"text": ""}) and music.mood(story) == "aura"
    learn.draw_board(story["boards"]["text"], tmp_path / "b.png")
    assert learn.ranking_due({}, found) and not learn.ranking_due(dict(ranking=dict(at=9e8, leaders={k: "A 2" for k in found})), found, now=9e8 + 3 * 86400)
    news = [dict(domain="AI", title="n", items=[dict(publisher="OpenAI", published=0)])]
    monkeypatch.setattr(learn, "rankings", lambda *a: {})
    mixed = publish.with_lessons(dict(shorts=[]), news)
    assert mixed[0]["kind"] == "learn" and mixed[1] is news[0]


def test_music_fits_the_story():
    from newsinshorts import ROOT, music
    pick = lambda hook, topics=(), domain="World": music.mood(dict(hook=hook, topics=list(topics), domain=domain, beats=[dict(text="")]))
    assert pick("Hackers breach a bank", domain="AI") == "danger" and pick("Quake kills 12") == "sombre" and pick("Champions killed in crash", ["world", "sports"]) == "sombre"
    assert pick("Gukesh wins the title", ["world", "sports"]) == "aura" and pick("Japan passes record budget") is None and pick("How a jet engine works", ["learn"], "AI") == "curious"
    for tracks in music.library()["moods"].values():
        assert all((ROOT / "assets/music" / (t["title"].replace(" ", "_") + ".ogg")).is_file() for t in tracks)


def test_owner_pictures_are_found_by_name(tmp_path):
    from newsinshorts import broll
    (tmp_path / "gukesh-2.jpg").write_bytes(b"x"); (tmp_path / "credits.txt").write_text("gukesh-2.jpg: Photo by A, CC BY 4.0")
    assert broll.own("Gukesh wins again", tmp_path)[0][1] == "Photo by A, CC BY 4.0" and not broll.own("Carlsen wins", tmp_path)


def test_childrens_competitions_stay_out():
    from newsinshorts import ai
    assert not ai.relevant("India National Schools Chess Championship breaks record", "", "World") and ai.relevant("Schools reopen after floods in Pakistan", "", "World")


def test_a_plan_is_not_told_as_done():
    from newsinshorts import hindi
    plan = "Trump to sign bill restricting China's access to AI chips"
    assert script.too_soon("Trump signs bill restricting China's AI chip access", plan) and not script.too_soon("Trump to sign bill on AI chips", plan)
    assert not script.too_soon("US and China extend trade truce", "US and China agree to extend their trade truce")
    assert hindi.sound("Nvidia deals", "जांच एनvidia कंपनी") and not hindi.sound("GPT is a model", "GPT एक मॉडल है")


def test_every_beat_is_a_whole_sentence():
    assert script.sentence("The body signed with Total Chess Total Chess World Tour ") == "The body signed with Total Chess World Tour."
    assert script.sentence("He had had 4.5 of it.") == "He had had 4.5 of it." and script.sentence('He said "yes."') == 'He said "yes."'

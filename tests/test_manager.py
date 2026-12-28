import time
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from newsinshorts import manager, mirror, parts, script, slots

NOW = time.time()


def short(**k):
    return dict(dict(id="boat", pair="boat", lang="en", domain="World", topics=["world"], youtube="queued", ytAuto=True, added=int(NOW), heat=20,
                     hook="Ecuador boat capsizes amid El Niño rains.", text="At least 6 people died and 3 went missing. Mudslides killed 18 people in Esmeraldas.",
                     sources=[dict(publisher="The Straits Times", title="At least 6 killed as boat capsizes off Ecuador's coast", url="https://www.straitstimes.com/x", date="28 Dec 2026"),
                              dict(publisher="BBC News", title="Ecuador boat accident kills six", url="https://www.bbc.com/news/x", date="28 Dec 2026")],
                     proof=[dict(source=0, quote="At least six people died and three went missing when a boat capsized off Ecuador's coast")]), **k)


def thinker(titles, best=0, audience="us", same=True):
    def think(prompt):
        return dict(same=same) if "OURS:" in prompt else dict(titles=titles, best=best, audience=audience)
    return think


@pytest.mark.parametrize("title,why", [
    ("Ecuador Boat Disaster: 60 People Dead", "number"), ("SHOCKING Ecuador boat accident", "hype"), ("Ecuador boat capsizes!", "hype"), ("A boat went down in the rain", "who or where"),
    ("Ecuador boat sinks near Galapagos islands", "a name"), ("Bibek on the Ecuador boat accident", "hype"), ("Short", "length"), ("Ecuador president resigns after boat accident", "resigns")])
def test_titles_the_story_does_not_support_are_refused(title, why):
    assert why in manager.flaw(title, short())


def test_checks_do_not_refuse_true_titles():
    united = short(hook="Man Utd beat Forest to climb out of relegation zone", text="The match ended 2-0.", sources=[dict(publisher="CNA", title="Manchester United beat Forest", url="https://www.channelnewsasia.com/x")], proof=[])
    assert manager.flaw("Manchester United win 2-0 and escape the bottom", united) is None
    chad = short(hook="Boko Haram attack kills 56 Chadian soldiers", text="More than 200 fighters died.", sources=[dict(publisher="BBC News", title="Dozens of soldiers killed in Chad", url="https://www.bbc.com/x")], proof=[])
    assert manager.flaw("Chad: 56 soldiers killed by Boko Haram", chad) is None and manager.flaw("chad loses 56 soldiers", chad) == "no capital letters"
    roads = short(text="People travelled by sea due to road closures.")
    assert manager.flaw("Ecuador boat capsizes as roads close", roads) is None


def test_true_titles_pass_and_the_best_one_wins():
    good = "Ecuador boat capsizes: 6 dead, 3 missing"
    assert manager.flaw(good, short()) is None and manager.flaw("Ecuador Boat Capsizes in Heavy Rain, 6 Dead", short()) is None
    p = manager.plan(short(), dict(shorts=[]), thinker(["Ecuador boat sinks, 99 dead", good, "Why a boat capsized off Ecuador's coast"], best=1))
    assert p == dict(title=good, audience="us", by="manager")
    # A title that twists the story, a broken answer and other languages all fall back to the rules.
    assert manager.plan(short(), dict(shorts=[]), thinker([good], same=False)) == dict(audience="us", by="rules")
    assert manager.plan(short(), dict(shorts=[]), lambda p: dict(wrong=1)) is None and manager.plan(short(lang="hi"), dict(shorts=[]), thinker([good])) is None
    assert manager.plan(short(), dict(shorts=[]), thinker([good], audience="mars"))["audience"] == "global"


def test_the_title_reaches_youtube():
    s = short(yt=dict(title="Ecuador boat capsizes: 6 dead, 3 missing", audience="us", by="manager"))
    body = mirror.metadata(s, "public")
    assert body["snippet"]["title"] == s["yt"]["title"]
    assert mirror.metadata(short(), "public")["snippet"]["title"] == "Ecuador boat capsizes amid El Niño rains | World News"


def test_story_order_is_shared_with_the_measured_one():
    c = [dict(title=f"story {i}", items=[dict(publisher="BBC")]) for i in range(10)]
    def rate(prompt):
        return dict(scores=[dict(id=int(n), score=10 if t == "7" else 5) for n, t in __import__("re").findall(r"ID (\d+): story (\d)", prompt)])
    got = [x["title"][-1] for x in manager.order(c, dict(shorts=[]), rate)]
    assert got[0] == "0" and got.index("7") < 7 and got[8:] == ["8", "9"] and len(set(got)) == 10
    assert manager.order(c, dict(shorts=[]), lambda p: dict(scores=[dict(id=i, score=5) for i in range(8)])) == c and manager.order(c, dict(shorts=[]), lambda p: 1 / 0) == c and manager.order(c, dict(shorts=[])) == c


def test_time_follows_the_audience():
    noon = datetime(2026, 12, 28, 6, tzinfo=timezone.utc).timestamp()
    hour = lambda at, zone: datetime.fromtimestamp(at, __import__("zoneinfo").ZoneInfo(zone)).hour
    for _ in range(20):
        assert hour(slots.next_release("en", [], noon, audience="us"), "America/New_York") in (7, 8, 11, 12, 16, 17, 18, 19)
        assert hour(slots.next_release("en", [], noon, audience="india"), "Asia/Kolkata") in (13, 18, 19, 20, 21)
    assert slots.next_release("en", [], noon, soon=True, audience="us") < noon + 10 * 3600
    assert slots.next_release("en", [], noon, soon=True) < noon + 3600


def test_results_are_shown_to_the_manager_and_to_the_owner():
    row = lambda i, v, **k: short(id=str(i), hook=f"title {i}", ytSamples={"1": dict(views=v)}, **k)
    feed = dict(shorts=[row(i, i * 10) for i in range(8)])
    assert "70 views: title 7" in manager.record(feed) and "0 views: title 0" in manager.record(feed) and manager.report(feed) == ""
    feed["shorts"] += [row(20 + i, 100, yt=dict(title="x", by="manager")) for i in range(5)]
    assert manager.report(feed) == "Titles by the AI manager: 5 Shorts, median 100 first-day views. Before: 8, median 35."


def test_upload_asks_once(monkeypatch):
    calls = []
    monkeypatch.setattr(manager, "plan", lambda s, feed: calls.append(1) or dict(title="Ecuador boat capsizes: 6 dead", audience="us", by="manager"))
    s = short()
    assert manager.prepare(s, {})["audience"] == "us" and manager.prepare(s, {})["title"] and len(calls) == 1


def test_a_chapter_label_needs_support():
    b = lambda part, text, quote: dict(part=part, text=text, evidence=dict(quote=quote))
    assert parts.keep(b("number", "It killed 6 people.", "six people died")) == "number" and parts.keep(b("number", "It killed people.", "people died")) is None
    assert parts.keep(b("why", "Rain made the sea rough.", "It capsized because of heavy rain")) == "why" and parts.keep(b("why", "The boat was red.", "The boat was red and white")) is None
    assert parts.keep(b("next", "A report will follow.", "Officials will publish a report")) == "next" and parts.keep(b("next", "It ended.", "The search ended on Sunday")) is None
    assert parts.keep(b("gossip", "x", "y")) is None and parts.label(dict(part="why"), "hi") == "वजह" and parts.label({}, "en") == "" and parts.label(dict(part="why", evidence=dict(by="CNA")), "en", dict(part="why")) == "CNA"


def test_the_kind_of_hook_is_not_read_aloud():
    raw = dict(hook="Question: Does Smooth replace your taskbar?", hooks=["Number: 3 tools in one bar"])
    assert not script.pick_hook(raw, "en", ["3 tools"]).startswith(("Question", "Number"))
    assert script.pick_hook(dict(hook="Contrast: नया टूल"), "hi", []) == "नया टूल"


def test_a_word_in_the_wrong_script_is_caught():
    from newsinshorts.hindi import sound
    assert "another Indian language" in sound("On Christmas Day, United sat at the bottom.", "ক্রিসমাস தினத்தன்று, ইউনাইটেড দল পয়েন্ট তালিকায় সবার নিচে ছিল।", "bn") and sound("On Christmas Day.", "क्रिसमस के दिन।") is None


def test_a_question_must_be_answered():
    ask, tell = "Why did a boat capsize off Ecuador?", "Ecuador boat capsizes: 6 dead"
    def think(answer):
        return lambda p: dict(answered=answer) if p.startswith("A viewer clicks") else thinker([ask, tell])(p)
    assert manager.plan(short(), dict(shorts=[]), think(True))["title"] == ask.rstrip(".") and manager.plan(short(), dict(shorts=[]), think(False))["title"] == tell


def test_the_missing_side_is_added_and_checked():
    texts = ["US forces struck a port in Cuba on Sunday, the White House said. Cuba said it was no threat to anyone and denied hosting any missiles.", "A strike hit a Cuban port, officials in Washington confirmed on Sunday."]
    lines, src = [script.lines_of(t) for t in texts], [dict(publisher="BBC News"), dict(publisher="DW")]
    story = dict(hook="US strikes Cuban port", titles=["US strikes port in Cuba"], beats=[dict(text="US forces struck a Cuban port.", evidence=dict(source=0, quote="US forces struck a port in Cuba on Sunday"), part="what"),
                                                                                             dict(text="A report will follow.", evidence=dict(source=1, quote="x"), part="next")])
    def ask(ok, text="Cuba says it is no threat and denies hosting missiles."):
        return lambda p: dict(text=text, cite="0.1") if p.startswith("A short news script") else dict(verdicts=[dict(id=i, supported=ok) for i in range(3)])
    better = script.repair(story, "Cuba's denial is missing", "", lines, src, texts, ask(True))
    assert [b["part"] for b in better["beats"]] == ["what", "sides", "next"] and better["beats"][1]["evidence"]["by"] == "BBC News"
    assert script.repair(story, "x", "", lines, src, texts, ask(False)) is None                                      # the judge does not believe it
    assert script.repair(story, "x", "", lines, src, texts, ask(True, "Cuba denies hosting 40 missiles.")) is None   # an invented number


def test_a_number_in_a_cross_headline_needs_two_outlets():
    texts = ["The bill becomes law on Jan 1, the paper said, after 6 votes.", "It becomes law on Jan 2, the agency said, after 6 votes."]
    story = lambda hook: dict(hook=hook, beats=[])
    assert any("only one outlet" in m for _, m in script.check(story("Chip law starts January 2"), texts, pairs=True))
    assert not script.check(story("Chip law passes after 6 votes"), texts, pairs=True) and not script.check(story("Chip law starts January 2"), texts)


def test_a_forgotten_chapter_is_read_from_the_line():
    b = lambda text, quote, **k: dict(k, text=text, evidence=dict(quote=quote))
    assert parts.keep(b("It costs $999 a month.", "The price is $999 a month")) == "number"
    assert parts.keep(b("She will try again next month.", "Next month, I will try again")) == "next" and parts.keep(b("She went home.", "She went home")) is None


def test_dates_in_a_headline():
    texts = ["Set to become law on Jan 2, with 2 votes left.", "It will become law on 1 January, after 2 days."]
    bad = script.check(dict(hook="Chip law starts January 2nd", beats=[]), texts, pairs=True)
    assert "jan 2" in bad[0][1] and script.dates("Jan. 2 and 14 March") == {"jan 2", "mar 14"} and script.dates("May 40 people") == {"may 40"}
    assert manager.flaw("Deadly blasts hit Serbian factory", short(hook="Serbia votes amid factory blasts", text="Deadly blasts hit a factory.", sources=[dict(publisher="DW", title="Serbia votes", url="https://dw.com/x")], proof=[])) is None


def test_the_larger_model_settles_fairness(monkeypatch):
    text = "US forces struck a port in Cuba on Sunday, the White House said. Cuba said it was no threat to anyone. The port of Mariel lost power for hours after the attack. Leaders in Mexico called for calm talks on Monday."
    src = [dict(publisher="WHO", title="US strikes port in Cuba", date="28 Dec 2026", text=text)]
    asked = []
    def fake(prompt, model=None, as_json=True):
        if prompt.startswith("You check a short news script"):
            asked.append(model)
            return dict(fair=model == "big", missing="more from Cuba")
        if prompt.startswith("A short news script"):
            raise ValueError
        if prompt.startswith("You are a strict"):
            return dict(verdicts=[dict(id=i, supported=True) for i in range(9)])
        if prompt.startswith("You check a news headline"):
            return dict(same=True)
        return dict(hook="US strikes port in Cuba", beats=[dict(text=t, cite=f"0.{i}", part="what") for i, t in enumerate(["US forces hit a Cuban port on Sunday, says Washington.", "Cuba says it is no threat.", "Mariel port had no electricity for hours.", "Mexico's leaders asked for calm talks."])])
    monkeypatch.setattr(script, "llm", fake)
    monkeypatch.delenv("LLM_MANAGER", raising=False)
    with pytest.raises(ValueError, match="one side"):
        script.write(src, ask=fake, kind="world")
    monkeypatch.setenv("LLM_MANAGER", "big")
    asked.clear()
    assert len(script.write(src, ask=fake, kind="world")["beats"]) == 4 and asked == [None, "big"]


def test_a_claim_stays_a_claim():
    b = lambda text, quote: dict(text=text, evidence=dict(quote=quote))
    quote = "Explosions in south Beirut caused by factory chemical reaction, Hezbollah says"
    assert "hezbollah" in script.unattributed(b("Explosions in south Beirut resulted from a chemical reaction.", quote))
    assert script.unattributed(b("Hezbollah says a chemical reaction caused the explosions.", quote)) is None
    assert script.unattributed(b("The base was empty.", "The base was empty, according to the Israeli army")) and script.unattributed(b("The boat sank on Monday.", "The boat sank on Monday near the coast")) is None
    assert script.unattributed(b("Rain is expected.", "Rain is expected on Friday, the weather service said")) is None

import random
import time

from newsinshorts import audience, publish, sources

NOW = time.time()


def short(n, topics, views, domain="World", lang="en", days=2):
    return dict(id=f"s{n}", pair=f"s{n}", domain=domain, topics=topics, lang=lang, added=NOW - days * 86400, ytAt=NOW - days * 86400, ytSamples={"1": dict(views=views)}, sources=[dict(title="x")])


def channel(good="space", bad="economy", n=40, noise=False):
    """Two topics that take turns. With noise, views have nothing to do with the topic."""
    rnd = random.Random(4)
    return [short(i, ["world", good if i % 2 else bad], rnd.choice([5, 40, 300]) if noise else (300 if i % 2 else 20) + rnd.randrange(15)) for i in range(n)]


def test_silent_until_it_can_predict():
    assert audience.learn(dict(shorts=[])) == {} and audience.report(dict(shorts=[])) == ""
    assert audience.learn(dict(shorts=channel(n=20)), NOW) == {}                  # a clear pattern, but too few videos
    assert audience.learn(dict(shorts=channel(noise=True)), NOW) == {}
    assert "do not change the order" in audience.report(dict(shorts=channel(noise=True)), NOW)
    known = audience.learn(dict(shorts=channel()), NOW)
    assert known["space"][0] > 0 > known["economy"][0]
    assert "More watched: space. Less: economy." in audience.report(dict(shorts=channel()), NOW)
    assert audience.score({}, ["space"], "World") == 0


def test_translations_of_one_story_do_not_prove_it():
    shorts = channel(n=40)
    for i, s in enumerate(shorts):
        s["pair"] = "good" if i % 2 else "bad"                                    # really two stories, repeated
    assert audience.learn(dict(shorts=shorts), NOW) == {}


def test_lessons_and_small_languages_keep_their_own_measure():
    rows = audience.results(dict(shorts=channel() + [short(100 + i, ["learn", "ai"], 6, "AI") for i in range(12)] + [short(200 + i, ["world", "space"], 9, lang="bn") for i in range(12)]), NOW)
    known = audience.effects(rows)
    assert abs(known["learn"][0]) < .6 and known["space"][0] > .3


def test_old_results_fade_and_the_nudge_is_bounded():
    old = audience.effects(audience.results(dict(shorts=[short(i, ["space"], 900, days=90) for i in range(5)] + channel(good="culture")), NOW))
    assert old["space"][1] < 1
    known = {"conflict": (9, 40), "economy": (-9, 40)}
    assert audience.score(known, ["conflict"], "World") == 1 and audience.score(known, ["economy"], "World") == -1
    assert audience.score(known, ["culture"], "World") > audience.score(known, ["economy"], "World")


def test_the_queue_prefers_what_was_watched_but_not_over_big_news(monkeypatch):
    def group(title, name):
        return dict(title=title, score=30, items=[dict(publisher=name, title=title, summary="", url="https://www.bbc.com/" + name, published=NOW)], hot=0)
    pool = [group("Inflation and trade slow the economy", "a"), group("Astronauts reach the space station", "b")]
    monkeypatch.setattr(sources, "topics", lambda *a: {"World": pool})
    monkeypatch.setattr(publish.viral, "heat", lambda c, *a: c["hot"])
    monkeypatch.setattr(publish.viral, "tired", lambda *a: 0)
    monkeypatch.setattr(publish.ai, "allowed", lambda s: False)
    first = lambda **k: publish.ai_queue(dict(seen=[], shorts=[dict(s, hook="") for s in channel(**k)]), "World", signals=([], []))[0]["title"]
    assert "space" in first() and "Inflation" in first(good="economy", bad="space")
    pool[0]["hot"] = 60
    assert "Inflation" in first()

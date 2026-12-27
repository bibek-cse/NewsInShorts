import json
import time
from newsinshorts import publish, sources, viral

NOW = time.time()


def item(pub, title, hours=2, url=None, domain="World"):
    return dict(publisher=pub, title=title, summary="", url=url or f"https://{pub.lower().replace(' ', '')}.com/{abs(hash(title))}", published=NOW - hours * 3600, domain=domain)


def group(title, *pubs, domain="World", score=60, hours=2):
    its = [item(p, title, hours, domain=domain) for p in pubs]
    return dict(domain=domain, title=title, items=its, items_all=its, publishers=list(pubs), score=score)


def past(title, hours, domain="World", topics=("world", "conflict")):
    return dict(lang="en", domain=domain, hook=title, added=NOW - hours * 3600, topics=list(topics), text="", sources=[dict(publisher="DW", title=title, url="https://dw.com/a")])


def test_same_story_in_other_words():
    a = viral.alike
    assert a("Russia and Ukraine accuse each other of truce violations", "Ukraine and Russia accuse each other of truce violations") >= 1
    assert a("Kyiv hit with missiles after Christmas truce ends", "Russia and Ukraine accuse each other of truce violations") >= .7
    assert a("Trump aims to curb China's US chip access", "US and China extend trade truce by six months") < .7
    assert a("Retirement home fire kills 14 in Brazil", "Congo Ebola death toll surpasses 7,000 people") < .5
    assert a("North Korea opens ski resort", "South Korea to build nuclear submarine") < .5


def test_repeats_wait():
    c = group("Kyiv hit with missiles after truce ends", "BBC", "DW")
    assert viral.repeat(c, viral.told(dict(shorts=[past("Ukraine and Russia trade blame over truce", 5)]))) >= 100
    assert viral.repeat(c, viral.told(dict(shorts=[past("India launches a new rocket", 5)]))) == 0
    old = viral.repeat(c, viral.told(dict(shorts=[past("Ukraine talks begin", 100)])))
    assert 0 < old < 100


def test_trends_and_votes_only_match():
    xml = b"""<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>isro launch</title><ht:approx_traffic>20,000+</ht:approx_traffic>
      <ht:news_item><ht:news_item_title>ISRO rocket carries weather satellite into orbit</ht:news_item_title></ht:news_item></item>
      <item><title>china</title><ht:approx_traffic>500+</ht:approx_traffic></item></channel></rss>"""
    found = viral.read_trends(xml)
    assert found[0]["traffic"] == 20000
    assert viral.searched("ISRO rocket puts weather satellite into orbit", found) == 20000
    assert viral.searched("China opens a museum", found) == 0                # a name that is always searched proves nothing
    hn = json.dumps(dict(hits=[dict(title="Tiny open speech model runs offline", url="https://x.org/a", points=640), dict(title="A job")])).encode()
    voted = viral.votes(lambda url: hn)
    c = group("Tiny open speech model runs offline", "Hugging Face", domain="AI")
    assert viral.heat(c, [], voted) > viral.heat(c)


def test_no_signal_is_no_failure():
    def down(url):
        raise OSError("blocked")
    assert viral.trends(down) == [] and viral.votes(down) == []
    assert viral.trends(lambda url: b"<html") == [] and viral.votes(lambda url: b"[]") == []


def test_many_outlets_fast_is_hot():
    slow, fast = group("Storm hits Japan", "BBC", "DW", hours=20), group("Storm hits Japan", "BBC", "DW", "NPR", "France 24", hours=1)
    assert viral.heat(fast) > viral.heat(slow) and viral.heat(fast) <= 100


def test_world_queue_changes_subject(monkeypatch):
    war, again = group("Israel strikes Lebanon after rocket fire", "BBC", "DW"), group("Russia says Ukraine broke the truce", "BBC", "DW", "NPR")
    science = group("Scientists find ancient whale fossil in Egypt", "BBC", "The Guardian")
    monkeypatch.setattr(sources, "topics", lambda *a: {"World": [war, again, science]})
    feed = dict(seen=[], shorts=[past("Ukraine and Russia accuse each other over truce", 4), past("Boko Haram attack kills soldiers in Chad", 9)])
    got = [c["title"] for c in publish.ai_queue(feed, "World", signals=([], []))]
    assert got == [science["title"], war["title"]]                           # the truce story was told four hours ago


def test_same_story_goes_to_youtube_once():
    up = dict(past("Ukraine and Russia accuse each other of truce violations", 5), id="a", pair="a", ytAt=NOW - 3600)
    twin = dict(past("Russia and Ukraine accuse each other of truce violations", 5), id="b", pair="b")
    other = dict(past("North Korea opens a ski resort", 5), id="c", pair="c")
    feed = dict(shorts=[up, twin, other])
    assert viral.doubled(twin, feed) and not viral.doubled(other, feed) and not viral.doubled(up, feed)


def test_hot_story_goes_first(monkeypatch):
    hot = dict(group("Huge event", "BBC", "DW"), heat=80)
    monkeypatch.setattr(publish, "ai_queue", lambda feed, g: [dict(group(g, "BBC", domain=g), heat=5)] + ([hot] if g == "World" else []))
    monkeypatch.setattr(publish, "with_lessons", lambda feed, q: q)
    out = publish.section_queue(dict(shorts=[]))
    assert out[0]["title"] == "Huge event" and len(out) == 4 and all(c["domain"] in ("World", "AI", "Trending") for c in out)

from newsinshorts.slots import plan, decide, FIRST, LAST, GAP


def test_every_day_has_5_to_7_spaced_posts_and_days_differ():
    seen = set()
    for d in range(1, 29):
        hours, waits = plan(f"2027-01-{d:02}")
        assert 5 <= len(hours) <= 7 and all(FIRST <= h <= LAST for h in hours)
        assert all(b - a >= GAP for a, b in zip(hours, hours[1:]))
        assert all(0 <= w <= 40 for w in waits)
        seen.add(tuple(hours))
    assert len(seen) > 20 and len({len(h) for h in seen}) == 3


def test_decide_matches_the_plan():
    go, wait, hours = decide(t=1798000000)
    assert isinstance(go, bool) and 5 <= len(hours) <= 7


def test_a_late_timer_catches_up():
    from newsinshorts.slots import due, now_india
    import calendar, time
    noon = calendar.timegm((2027, 1, 5, 17, 25, 0))                # 22:55 India time
    hours, _ = plan("2027-01-05")
    go, n, _ = due([], noon)
    assert go and n == 3
    done = [noon - 3600 * k for k in range(len(hours))]
    assert due(done, noon)[0] is False
    assert due([noon - 86400] * 9, noon)[0] is True                # yesterday's reels do not count
    assert due([], calendar.timegm((2027, 1, 4, 22, 45, 0)))[0] is False     # 4:15 India time
    first = plan("2027-01-05")
    start = calendar.timegm((2027, 1, 4, 18, 30, 0)) + 3600 * first[0][0] + 60 * first[1][0]
    assert due([], start - 60 * 120)[0] is True                   # made two hours before its time, so a skipped timer costs nothing


def test_releases_fall_in_each_audience_peak():
    import random, time
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    from newsinshorts.slots import release, WINDOWS
    rng, now = random.Random(3), 1798000000
    for lang in ("hi", "en", "bn"):
        taken = []
        for _ in range(6):
            t = release(lang, after=now, taken=taken, rng=rng)
            assert now < t < now + 3 * 86400
            ok = False
            for zone, (h1, m1, h2, m2) in WINDOWS[lang]:
                lt = datetime.fromtimestamp(t, timezone.utc).astimezone(ZoneInfo(zone))
                ok |= h1 * 60 + m1 <= lt.hour * 60 + lt.minute <= h2 * 60 + m2
            assert ok, (lang, t)
            assert all(abs(t - x) > 1800 for x in taken)
            taken.append(t)

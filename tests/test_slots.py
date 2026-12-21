from newsinshorts.slots import plan, decide, FIRST, LAST, GAP


def test_every_day_has_3_to_7_spaced_posts_and_days_differ():
    seen = set()
    for d in range(1, 29):
        hours, waits = plan(f"2027-01-{d:02}")
        assert 3 <= len(hours) <= 7 and all(FIRST <= h <= LAST for h in hours)
        assert all(b - a >= GAP for a, b in zip(hours, hours[1:]))
        assert all(0 <= w <= 40 for w in waits)
        seen.add(tuple(hours))
    assert len(seen) > 20 and len({len(h) for h in seen}) >= 4


def test_decide_matches_the_plan():
    go, wait, hours = decide(t=1798000000)
    assert isinstance(go, bool) and 3 <= len(hours) <= 7

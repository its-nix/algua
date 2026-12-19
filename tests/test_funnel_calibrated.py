"""NQ joined the funnel on 2026-12-19; the calibrated runs keep their eight markets."""

from algua.funnel import fakes, links
from algua.funnel.fakes import Fake
from algua.markets.specs import CALIBRATED, GROUPS, TRADED

EIGHT = ("SP", "ZN", "CL", "NG", "GC", "HG", "6E", "6J")


def test_the_calibrated_markets_are_the_original_eight_in_order():
    assert CALIBRATED == EIGHT and GROUPS["all"] == EIGHT
    assert tuple(TRADED)[:8] == EIGHT and "NQ" in TRADED and "NQ" not in CALIBRATED


def test_fake_ideas_never_trade_nq_and_draw_eight_markets_a_day():
    for seed in range(300):
        for group in (False, True):
            assert "NQ" not in Fake.draw(seed, 0.3, group).markets
    side, strength, minutes = fakes._coins(1, 738000, fakes.DAY)
    assert len(strength) == len(minutes) == 8


def test_the_link_search_reads_the_eight():
    assert links.CALIBRATED == EIGHT

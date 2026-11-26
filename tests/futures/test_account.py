from dataclasses import replace
from datetime import date

import pytest

from algua.futures.account import AccountMark, Stress, assess
from algua.futures.journal import paper_journal

DAY = date(2026, 11, 23)
START = AccountMark(DAY, 1000, 1_000_000, 0, 0)
ZERO = Stress(0, 0, 0, 0, 0)


def test_peak_uses_every_intraday_mark_and_survives_restart(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as journal:
        assess(journal, START, ZERO, now=1000, max_age=10)
        peak = replace(START, at=1001, equity=1_200_000)
        assert assess(journal, peak, ZERO, now=1001, max_age=10).peak == 1_200_000
    with paper_journal(path, "paper") as journal:
        dipped = replace(START, at=1002, equity=1_150_000, net_transfers=100_000)
        result = assess(journal, dipped, ZERO, now=1002, max_age=10)
        assert result.adjusted == 1_050_000 and "peak" in result.breaches
        recovered = replace(peak, at=1003)
        assert "peak" in assess(journal, recovered, ZERO, now=1003, max_age=10).breaches


def test_floor_stress_fees_and_session_latch(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as j:

        def check(mark, stress=ZERO):
            return assess(j, mark, stress, now=mark.at, max_age=5)

        check(START)
        near = replace(START, at=1001, equity=962_000)
        risk = Stress(1, 1000, 875, 125, 200_000)
        assert "daily" in check(near, risk).breaches
        assert not check(near).breaches  # hypothetical losses do not latch
        hit = replace(near, at=1002, outside_costs=2000)
        assert "daily" in check(hit).breaches
        assert "daily" in check(replace(START, at=1003, outside_costs=2000)).breaches
        tomorrow = replace(START, outside_costs=2000, session=date(2026, 11, 24), at=2000)
        assert not check(tomorrow).breaches
        assert "margin" in check(tomorrow, replace(risk, margin_each=850_000)).breaches
        assert "stale" in assess(j, tomorrow, ZERO, now=2010, max_age=5).breaches
        assert "pilot" in check(replace(tomorrow, at=2001, equity=940_000)).breaches
        assert "incubation" in check(replace(tomorrow, at=2002, outside_costs=1_500_000)).breaches
        with pytest.raises(ValueError):
            check(START)

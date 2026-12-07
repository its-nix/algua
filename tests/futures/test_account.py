from dataclasses import replace
from datetime import date

import pytest

from algua.futures.account import AccountMark, Stress, assess
from algua.futures.journal import Bracket, Fee, Fill, Order, Snapshot, paper_journal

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
        hit = replace(near, at=1002, equity=960_000, outside_costs=2000)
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


@pytest.mark.parametrize("split", [1, 2, 3])
def test_interrupted_historical_replay_matches_on_time_marks(tmp_path, split):
    tomorrow = date(2026, 11, 24)
    marks = [
        START,
        replace(START, at=1001, equity=1_402_000, net_transfers=200_000, outside_costs=2000),
        replace(START, at=1002, equity=1_160_000, net_transfers=200_000, outside_costs=2000),
        replace(START, at=1010, session=tomorrow, equity=1_180_000, outside_costs=2000),
    ]

    def state(journal):
        return journal.db.execute("SELECT * FROM risk").fetchone()

    with paper_journal(tmp_path / "continuous.db", "paper") as j:
        for mark in marks:
            expected = assess(j, mark, ZERO, now=mark.at, max_age=2)
        assert expected.observed == ("peak",)
        assert expected.peak == 1_202_000
        expected_state = state(j)

    path = tmp_path / "interrupted.db"
    for batch in (marks[:split], marks[split - 1 :]):  # redeliver the last committed mark
        with paper_journal(path, "paper") as j:
            for mark in batch:
                result = assess(j, mark, ZERO, now=2000, max_age=2)
                assert "stale" in result.breaches
                if mark == marks[2]:
                    assert result.observed == ("daily", "peak")
    with paper_journal(path, "paper") as j:
        assert state(j) == expected_state
        recovered = assess(j, replace(marks[-1], at=2001), ZERO, now=2001, max_age=2)
        assert recovered.breaches == ("peak",)


def test_future_observation_cannot_move_peak_or_advance_checkpoint(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as j:
        assess(j, START, ZERO, now=1000, max_age=1)
        future = replace(START, at=3000, equity=2_000_000)
        assert assess(j, future, ZERO, now=2000, max_age=1).breaches == ("stale",)
        assert assess(j, replace(START, at=2000), ZERO, now=2000, max_age=1).peak == START.equity


@pytest.mark.parametrize("missing", ["fills", "fees", "positions"])
def test_partial_journal_evidence_cannot_produce_durable_mark(tmp_path, missing):
    empty = Snapshot("paper", True, {}, (), (), ())
    stress = Stress(1, 2500, 1000, 125, 200_000)
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        assert j.reconcile(empty).quiescent
        legs = j.stage(
            "entry",
            123,
            1,
            START,
            stress,
            bracket=Bracket(24000, 23980, 24040, 1800, 1900),
            now=1000,
            max_age=5,
        )
        complete = replace(
            empty,
            orders=tuple(
                Order(leg, "filled" if leg.role == "P" else "working", leg.ref) for leg in legs
            ),
            fills=(Fill("buy", legs[0].ref, 24000, 1),),
            fees=(Fee("buy", 100),),
            positions={123: 1},
        )
        partial = replace(complete, **{missing: {} if missing == "positions" else ()})
        initial = j.db.execute("SELECT * FROM risk").fetchone()

        def marked(snapshot):
            return AccountMark.from_fills(
                j,
                snapshot=snapshot,
                session=DAY,
                at=1001,
                opening_cash=START.equity,
                net_transfers=0,
                outside_costs=0,
                marks={123: 23680},
            )

        with pytest.raises(ValueError, match="unreconciled account mark"):
            marked(partial)
        assert j.db.execute("SELECT * FROM risk").fetchone() == initial
        # A fully reconciled open contract qualifies, including its final commission.
        result = assess(j, marked(complete), stress, now=2000, max_age=5)
        assert result.adjusted == 959_900 and result.observed == ("daily",)
    with paper_journal(path, "paper") as j:
        result = assess(j, replace(START, at=2001), stress, now=2001, max_age=5)
        assert "daily" in result.observed


def test_outside_expenses_only_reduce_incubation_headroom(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as journal:

        def check(mark, stress=ZERO):
            return assess(journal, mark, stress, now=mark.at, max_age=0)

        check(START)
        near = replace(START, at=1001, equity=START.equity - 39_370, outside_costs=750)
        assert check(near).breaches == ()
        assert check(near).adjusted == near.equity
        assert check(replace(near, at=1002, equity=START.equity - 40_000)).observed == ("daily",)

        # A later session opens at the recovered balance. A gain establishes a new peak.
        tomorrow = replace(near, session=date(2026, 11, 24), at=2000, equity=START.equity)
        check(tomorrow)
        high = replace(tomorrow, at=2001, equity=START.equity + 149_435)
        check(high)
        dip = replace(tomorrow, at=2002, outside_costs=1500)
        assert check(dip).breaches == ()
        assert check(replace(dip, at=2003, equity=dip.equity - 565)).observed == ("peak",)


def test_outside_costs_and_stress_reach_incubation_floor_only(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as journal:
        initial = replace(START, outside_costs=1_499_000)

        def check(mark, stress=ZERO):
            return assess(journal, mark, stress, now=mark.at, max_age=0)

        risk = Stress(1, 800, 100, 100, 200_000)
        assert check(initial, risk).breaches == ("incubation",)
        assert check(initial).breaches == ()
        actual = replace(initial, at=1001, equity=initial.equity - 1000)
        assert check(actual).observed == ("incubation",)
        assert check(replace(initial, at=1002)).observed == ("incubation",)


def test_pilot_uses_account_debits_and_ignores_outside_costs_across_sessions(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as journal:

        def check(mark):
            return assess(journal, mark, ZERO, now=mark.at, max_age=0)

        check(START)
        check(replace(START, at=1001, equity=START.equity - 30_000))
        tomorrow = replace(START, at=2000, session=date(2026, 11, 24), equity=START.equity - 30_000)
        check(tomorrow)
        near = replace(tomorrow, at=2001, equity=START.equity - 59_999, outside_costs=750)
        assert check(near).observed == ()
        assert check(replace(near, at=2002, equity=near.equity - 1)).observed == ("pilot",)

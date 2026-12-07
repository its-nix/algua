import numpy as np
import pytest

from scripts.examples.futures_block_selection import first_look
from scripts.examples.futures_pipeline_fixtures import Signal, replay
from scripts.examples.futures_pipeline_sim import (
    COST,
    NEVER,
    OVERHEAD,
    account,
    decisions,
    panel,
    paper_account,
    replay_active,
    stable,
)


def test_replay_matches_accounting_fixture_on_occupied_slot_and_idle_day():
    profit = np.array([20.0, 0.0, 8.0])
    dip = np.full(3, -15.0)
    days = np.array([0, 2])
    signals = [
        [Signal(member, 1, (0.0, -15.0, profit[d] + COST)) for member in ("B", "A")]
        if d in days
        else []
        for d in range(3)
    ]
    fixture = replay(signals, ("A", "B"))
    equity, fills, dd, _, _, _, conflicts, _ = replay_active(days, profit, dip, np.ones(3))
    assert equity - 3 * OVERHEAD == pytest.approx(fixture["net_dollars"])
    assert (fills, conflicts, dd) == (
        fixture["fills"],
        fixture["slot_conflicts"],
        fixture["max_drawdown"],
    )


@pytest.mark.parametrize("loss", [-1501.0, -605.0, -510.0, -405.0])
def test_marked_floor_overshoot_and_forecast_agree_before_close_recovery(loss):
    dip = np.array([-15.0, loss, -15.0])
    pnl = np.array([2.0, 400.0, 20.0])
    active = np.ones(3, bool)
    equity, fills, dd, first, over, halt, _, _ = replay_active(np.arange(3), pnl, dip, np.zeros(3))
    forecast = account(active[None], pnl[None], dip[None])
    assert [a.item() for a in forecast] == pytest.approx(
        [equity, fills, dd, first, over, dd >= 1500, halt]
    )
    curve, last = paper_account(pnl, active, dip)
    assert curve.sum() == pytest.approx(equity)
    assert curve[1] == pytest.approx(loss - COST - 5)
    if loss < -500:
        assert last == 2


def test_fresh_clock_and_effective_date_match_downside_reserve_fixture():
    profit = np.full(850, 45.0)
    fills = np.ones(850, bool)
    dip = np.full(850, -15.0)
    pilot, scale = decisions(profit, fills, dip, 150, 1, True)
    expected = first_look((profit - OVERHEAD)[None], 1)[0]
    assert pilot == 251
    assert scale == 150 + expected + 1
    assert decisions(profit, fills, dip, 150, 1, False) == (NEVER, NEVER)
    # Data observed after the decision cannot influence that look.
    assert decisions(
        profit[: scale - 151], fills[: scale - 151], dip[: scale - 151], 150, 1, True
    ) == (pilot, scale)


def test_unknown_panel_rejects_and_paired_stresses_share_activity_and_innovations():
    unknown = np.full((150, 1), 10.0)
    unknown[0] = np.nan
    assert not stable(unknown)[0].any()
    for base, inflated in [("forced", "variance"), ("dependent", "combined")]:
        fills, pnl, _ = panel(7, base, 42, 2, 100)
        other_fills, stressed, _ = panel(7, inflated, 42, 2, 100)
        assert np.array_equal(fills, other_fills)
        drift = fills[:, None] * OVERHEAD / 0.8
        np.testing.assert_allclose(stressed - drift, 1.5 * (pnl - drift))


def test_missing_mark_blocks_future_qualification_and_preserves_an_earlier_decision():
    profit = np.full(850, 45.0)
    fills = np.ones(850, bool)
    marks = np.full(850, -15.0)
    marks[99] = np.nan
    assert decisions(profit, fills, marks, 150, 1, True) == (NEVER, NEVER)
    marks[99] = -15
    marks[-1] = np.nan
    assert decisions(profit, fills, marks, 150, 1, True) == decisions(
        profit[:-5], fills[:-5], marks[:-5], 150, 1, True
    )


def test_family_trace_reconciles_executed_and_continuous_paper_ledgers():
    from scripts.examples.futures_pipeline_sim import H, trial

    trace = {}
    for family in range(20):
        row = trial(261127, "weak", family, True, trace=trace)
        if row["fills"] > 0:
            break
    assert row["fills"] > 0
    assert trace["executed_before_overhead"].sum() - H * OVERHEAD == pytest.approx(row["dollars"])
    assert trace["continuous_desk_net"].sum() == pytest.approx(row["paper"])
    assert trace["standalone_net"].shape == (H, 8)

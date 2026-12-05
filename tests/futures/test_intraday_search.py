"""Synthetic checks for the preregistered intraday search rules (no private data)."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from algua.futures.continuation_real import SPLIT
from algua.futures.intraday_ideas import Candidate
from algua.futures.intraday_search import (
    IDEAS,
    Context,
    Summary,
    evaluate_search,
    noise_boundary,
    nr7_breakout,
    vwap_reversion,
)
from algua.futures.market import MarketSession, MESContract, MinuteBar

CT = ZoneInfo("America/Chicago")
CONTRACT = MESContract("MESZ2023", date(2023, 12, 15), date(2023, 12, 14))


def _session(day: date, prices: dict[int, float] | None = None) -> tuple[MinuteBar, ...]:
    """390 cash minutes at 4500 with h = l = c, except the given bar overrides."""
    session = MarketSession(
        day,
        datetime.combine(day - timedelta(days=1), time(17), CT),
        datetime.combine(day, time(16), CT),
        CONTRACT,
    )
    start = datetime.combine(day, time(8, 30), CT)
    bars = []
    for i in range(390):
        price = Decimal(str((prices or {}).get(i, 4500.0)))
        begin = start + timedelta(minutes=i)
        end = begin + timedelta(minutes=1)
        ohlc = (price, price, price, price)
        bars.append(MinuteBar(session, CONTRACT, begin, end, "t", end, *ohlc, 5))
    return tuple(bars)


def _history(ranges: list[int], move: int = 0) -> tuple[Summary, ...]:
    return tuple(Summary(r, (move,) * 390) for r in ranges)


DAY = date(2023, 11, 21)
FLAT = _session(DAY)


def test_vwap_reversion_fades_stretch_in_calm_regime():
    ctx = Context(18000, _history([100] * 100 + [40] * 20))  # recent mean 40 < median 100
    jump = _session(DAY, {i: 4505.0 for i in range(60, 390)})  # +20 ticks from 09:30
    params = IDEAS["vwap_reversion"][1]
    # VWAP after bar 60 = 18000 + 20/61; dev 19.67 >= 25% of 40; stop 15% of 40.
    assert vwap_reversion(jump, ctx, params) == [Candidate(60, -1, 6, 19)]
    assert vwap_reversion(FLAT, ctx, params) == []
    calm_free = Context(18000, _history([40] * 100 + [100] * 20))
    assert vwap_reversion(jump, calm_free, params) == []  # high-vol regime: no trade


def test_nr7_breakout_needs_narrowest_prior_range():
    ctx = Context(18000, _history([100] * 6 + [50]))
    prices = {i: 4500.0 for i in range(30)} | {0: 4501.0, 1: 4499.0, 30: 4502.0}
    breakout = _session(DAY, prices)  # opening range 17996..18004; bar 30 closes 18008
    params = IDEAS["nr7_breakout"][1]
    assert nr7_breakout(breakout, ctx, params) == [Candidate(30, 1, 8, 16)]
    assert nr7_breakout(FLAT, ctx, params) == []
    wide = Context(18000, _history([100] * 7))
    assert nr7_breakout(breakout, wide, params) == []  # not a narrow-range day


def test_noise_boundary_enters_outside_noise_area():
    ctx = Context(18000, _history([100] * 14, move=8))
    breakout = _session(DAY, {i: 4503.0 for i in range(29, 390)})  # +12 ticks > sigma 8
    params = IDEAS["noise_boundary"][1]
    candidates = noise_boundary(breakout, ctx, params)
    assert candidates[0] == Candidate(29, 1, 8, 32)
    assert len(candidates) == 12  # every half-hour check stays outside; harness serializes
    assert noise_boundary(FLAT, ctx, params) == []
    gapped = Context(18020, ctx.history)  # prior close above: upper bound moves to 18020 + 8
    assert noise_boundary(breakout, gapped, params) == []


def test_evaluate_search_scores_every_idea_and_counts_variants():
    days = [date(2023, 11, d) for d in (20, 21, 22)] + [date(2023, 11, d) for d in (27, 28)]
    sessions = {d: _session(d, {i: 4503.0 for i in range(29, 390)}) for d in days}
    result = evaluate_search(sessions, SPLIT)
    assert set(result["ideas"]) == set(IDEAS)
    assert result["variants_scored"] == sum(1 + 2 * len(p) for _, p, _ in IDEAS.values()) == 25
    train = result["ideas"]["noise_boundary"]["partitions"]["train"]
    assert train["sessions"] == 3 and len(train["neighbours_net_usd"]) == 8

"""Overnight context for idea rules: the window since the prior cash close, never past 08:30 CT."""

import types
from datetime import date, datetime, time

from algua.futures import idea_check, idea_ledger
from algua.futures.continuation_real import load_sessions
from algua.futures.intraday_ideas import Candidate
from algua.futures.intraday_search import contexts
from algua.futures.overnight_context import CT, load_overnight
from tests.futures.test_continuation_real import _store


def test_window_runs_from_prior_cash_close_to_the_open(tmp_path):
    store = _store(tmp_path)
    sessions, _ = load_sessions(store)
    night = load_overnight(store, sessions)
    # Wednesday: only that morning's 03:00 CT print; Tuesday's cash minutes are excluded.
    wed = night[date(2023, 11, 22)]
    assert [b.start for b in wed.bars] == [datetime(2023, 11, 22, 3, 0, tzinfo=CT)]
    assert (wed.open, wed.high, wed.low, wed.close, wed.volume) == (18000, 18008, 17992, 18000, 1)
    # Tuesday after a gap: the window is capped at four days but keeps the Sunday reopen.
    tue = night[date(2023, 11, 28)]
    assert [b.start for b in tue.bars] == [
        datetime(2023, 11, 26, 17, 0, tzinfo=CT), datetime(2023, 11, 28, 3, 0, tzinfo=CT)]
    for day, value in night.items():
        assert all(b.start < datetime.combine(day, time(8, 30), CT) for b in value.bars)
    ctx = contexts(sessions, night)
    assert ctx[date(2023, 11, 22)].overnight == wed


def test_idea_check_feeds_overnight_and_none(monkeypatch):
    seen = []

    def rule(bars, ctx, p):
        seen.append(ctx.overnight)
        if ctx.overnight is None:
            return []
        assert ctx.overnight.bars[-1].start < bars[0].start
        side = 1 if ctx.overnight.close > ctx.overnight.open else -1
        return [Candidate(5, side, p["stop"] + bars[0].start.day, p["target"])]

    m = types.ModuleType(f"{idea_ledger.PACKAGE}.night_demo")
    m.META = {"id": "night_demo", "family": "other", "mechanism": "m", "source": "s",
              "params": {"stop": 8, "target": 16}}
    m.rule = rule
    monkeypatch.setattr(idea_check, "discover", lambda: {"night_demo": m})
    out = idea_check.check("night_demo")
    assert out["ok"] and out["candidates_emitted"] > 0
    assert any(s is None for s in seen) and any(s is not None for s in seen)

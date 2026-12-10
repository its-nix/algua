"""Earlier sessions' minute bars in the idea context: strictly before the day, oldest first."""

import types

from algua.futures import idea_check, idea_ledger
from algua.futures.continuation_real import load_sessions
from algua.futures.intraday_ideas import Candidate
from algua.futures.intraday_search import PRIOR_SESSIONS, contexts
from algua.futures.synthetic_sessions import synthetic_sessions
from tests.futures.test_continuation_real import _store


def test_contexts_pass_earlier_sessions_only(tmp_path):
    sessions, _ = load_sessions(_store(tmp_path))
    days = sorted(sessions)
    ctx = contexts(sessions)
    assert ctx[days[0]].sessions == ()
    for k, day in enumerate(days):
        earlier = ctx[day].sessions
        assert earlier == tuple(sessions[d] for d in days[max(0, k - PRIOR_SESSIONS):k])
        assert all(s[0].session.trade_date < day for s in earlier)


def test_contexts_cap_earlier_sessions():
    sessions = synthetic_sessions(PRIOR_SESSIONS + 5)
    days = sorted(sessions)
    last = contexts(sessions)[days[-1]].sessions
    assert len(last) == PRIOR_SESSIONS and last[-1] is sessions[days[-2]]


def test_idea_check_feeds_earlier_sessions(monkeypatch):
    seen = []

    def rule(bars, ctx, p):
        seen.append(len(ctx.sessions))
        if not ctx.sessions:
            return []
        prev = ctx.sessions[-1]
        assert prev[-1].end <= bars[0].start
        side = 1 if prev[-1].close > prev[0].open else -1
        return [Candidate(5, side, p["stop"] + bars[0].start.day, p["target"])]

    m = types.ModuleType(f"{idea_ledger.PACKAGE}.prior_demo")
    m.META = {"id": "prior_demo", "family": "other", "mechanism": "m", "source": "s",
              "params": {"stop": 8, "target": 16}}
    m.rule = rule
    monkeypatch.setattr(idea_check, "discover", lambda: {"prior_demo": m})
    out = idea_check.check("prior_demo")
    assert out["ok"] and out["candidates_emitted"] > 0
    assert seen[0] == 0 and max(seen) <= PRIOR_SESSIONS and seen[-1] > 0

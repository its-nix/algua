"""Blind holdout judge on invented sessions (no licensed data)."""

import json
from datetime import date

import numpy as np
import pytest

from algua.futures import continuation_real, holdout
from algua.futures import screen_v3 as v3
from algua.futures import vol_search as vs
from algua.futures.intraday_ideas import Candidate, _replay
from algua.futures.intraday_search import contexts
from algua.futures.synthetic_sessions import synthetic_sessions

IDEA = '''
from algua.futures.intraday_ideas import Candidate

META = {"id": "demo_hold", "family": "breakout", "mechanism": "m", "source": "s",
        "params": {"stop": 8, "target": 16}}


def rule(bars, ctx, p):
    return [Candidate(60, 1, p["stop"], p["target"])]
'''


EXAM = {"params": {"stop": 12, "target": 16}, "converted": ["stop"], "research": [3500, 350, 3500]}


def test_submit_is_idempotent_on_source_hash(tmp_path):
    f = tmp_path / "demo_hold.py"
    f.write_text(IDEA)
    first = holdout.submit(tmp_path / "inbox", f, EXAM)
    again = holdout.submit(tmp_path / "inbox", f, EXAM)
    assert first["submitted"] and again["reason"] == "duplicate"


def test_verdict_follows_the_combined_exam():
    edge, flat = np.array([1.0, -0.5] * 250), np.array([0.5, -0.5] * 250)
    strong = [3000, 300.0, 3000.0]  # t 5.5 before the sealed window
    assert holdout.verdict(strong, edge, 29)["verdict"] == "inconclusive"
    assert holdout.verdict(strong, edge, 30)["verdict"] == "pass"
    assert holdout.verdict(strong, flat, 30)["verdict"] == "fail"  # sealed R is not positive
    assert holdout.verdict([3000, 10.0, 3000.0], edge, 30)["verdict"] == "fail"


def test_judge_scores_once_and_publishes_counts_only(tmp_path, monkeypatch):
    days = {**synthetic_sessions(30, date(2024, 9, 2)), **synthetic_sessions(25, date(2024, 12, 2))}
    monkeypatch.setattr(continuation_real, "load_sessions", lambda store, split=None: (days, {}))
    monkeypatch.setattr("algua.futures.overnight_context.load_overnight", lambda *a: {})
    f = tmp_path / "demo_hold.py"
    f.write_text(IDEA)
    holdout.submit(tmp_path / "inbox", f, EXAM)
    state = tmp_path / "state"
    summary = holdout.judge(None, tmp_path / "inbox", state)
    assert summary["judged"] == 1 and summary["inconclusive"] == 1  # 25 trades < 30
    assert holdout.judge(None, tmp_path / "inbox", state)["judged"] == 1  # not re-judged
    assert set(json.loads((state / "summary.json").read_text())) == {
        "judge", "judged", "pass", "fail", "inconclusive", "error"}
    assert (state / "verdicts.jsonl").stat().st_mode & 0o077 == 0
    assert json.loads((state / "owner.json").read_text())[0]["verdict"] == "inconclusive"


def test_judge_replays_the_kept_setting_at_actual_costs():
    days = {**synthetic_sessions(30, date(2024, 9, 2)), **synthetic_sessions(5, date(2024, 12, 2))}
    sealed = [d for d in sorted(days) if d >= date(2024, 11, 26)]
    ctx = contexts(days)

    def rule(bars, ctx, p):
        return [Candidate(60, 1, p["stop"], p["target"])]

    got, trades = vs.sealed_exam(days, sealed, rule, EXAM["params"], ctx, ["stop"])
    d = sealed[0]
    stop = v3.from_legacy(12, ctx[d].adr)
    episode = _replay(vs.ROW, days[d], Candidate(60, 1, stop, 16))
    assert got[0] == pytest.approx(float(episode.net_dollars) / (stop * 1.25))
    assert len(got) == 5 and trades <= 5

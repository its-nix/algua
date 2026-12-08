"""Blind holdout judge on invented sessions (no licensed data)."""

import json
from datetime import date, timedelta

import pytest

from algua.futures import continuation_real, holdout
from algua.futures.synthetic_sessions import synthetic_sessions

IDEA = '''
from algua.futures.intraday_ideas import Candidate

META = {"id": "demo_hold", "family": "breakout", "mechanism": "m", "source": "s",
        "params": {"stop": 8, "target": 16}}


def rule(bars, ctx, p):
    return [Candidate(60, 1, p["stop"], p["target"])]
'''


def _days(values):
    start = date(2025, 1, 6)
    return {(start + timedelta(days=i)).isoformat(): v for i, v in enumerate(values)}


def test_submit_is_idempotent_on_source_hash(tmp_path):
    f = tmp_path / "demo_hold.py"
    f.write_text(IDEA)
    first = holdout.submit(tmp_path / "inbox", f)
    assert first["submitted"] and holdout.submit(tmp_path / "inbox", f)["reason"] == "duplicate"


def test_verdict_needs_enough_trades_and_blocks():
    assert holdout.verdict(_days([100] * 50), _days([0] * 50), 50)["verdict"] == "inconclusive"


def test_verdict_passes_a_steady_edge_and_fails_noise():
    steady = [200 if i % 3 else -100 for i in range(400)]
    good = holdout.verdict(_days(steady), _days([0] * 400), 400)
    assert good["verdict"] == "pass" and good["p_net"] <= 0.05
    noise = [300 if i % 2 else -310 for i in range(400)]
    assert holdout.verdict(_days(noise), _days([0] * 400), 400)["verdict"] == "fail"


def test_judge_scores_once_and_publishes_counts_only(tmp_path, monkeypatch):
    days = {**synthetic_sessions(30, date(2024, 9, 2)), **synthetic_sessions(30, date(2024, 12, 2))}
    monkeypatch.setattr(continuation_real, "load_sessions", lambda store, split=None: (days, {}))
    monkeypatch.setattr("algua.futures.overnight_context.load_overnight", lambda *a: {})
    f = tmp_path / "demo_hold.py"
    f.write_text(IDEA)
    holdout.submit(tmp_path / "inbox", f)
    state = tmp_path / "state"
    summary = holdout.judge(None, tmp_path / "inbox", state)
    assert summary["judged"] == 1 and summary["inconclusive"] == 1  # 30 trades < 100
    assert holdout.judge(None, tmp_path / "inbox", state)["judged"] == 1  # not re-judged
    assert set(json.loads((state / "summary.json").read_text())) == {
        "judge", "judged", "pass", "fail", "inconclusive", "error"}
    assert (state / "verdicts.jsonl").stat().st_mode & 0o077 == 0
    assert json.loads((state / "owner.json").read_text())[0]["verdict"] == "inconclusive"


@pytest.mark.parametrize("n", [100, 400])
def test_block_p_value_is_seeded(n):
    series = [1] * n
    assert holdout.block_p_value(series, 1) == 0.0 == holdout.block_p_value(series, 2)

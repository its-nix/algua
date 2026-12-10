"""Idea-file ledger: counting, screening and the synthetic check (no private data)."""

import types
from datetime import date

import pytest

from algua.futures import continuation_real, idea_check, idea_ledger
from algua.futures import screen_v3 as v3
from algua.futures.intraday_ideas import Candidate
from algua.futures.synthetic_sessions import synthetic_sessions


def _idea(name="demo_break", stop=8):
    def rule(bars, ctx, p):
        return [Candidate(60, 1, p["stop"], p["target"])] * 2

    m = types.ModuleType(f"{idea_ledger.PACKAGE}.{name}")
    m.META = {"id": name, "family": "breakout", "mechanism": "m", "source": "s",
              "params": {"stop": stop, "target": 16}}
    m.rule = rule
    return m


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path))
    mods = {"demo_break": _idea()}
    for module in (idea_ledger, idea_check):
        monkeypatch.setattr(module, "discover", lambda: mods)
    monkeypatch.setattr(idea_ledger, "_code_hash", lambda m: "h-" + str(m.META["params"]))
    monkeypatch.setattr(idea_ledger, "MIN_TRAIN_SIGNALS", 40)
    train = synthetic_sessions(50, date(2023, 9, 1))
    valid = synthetic_sessions(10, date(2024, 1, 2))
    monkeypatch.setattr(continuation_real, "load_sessions",
                        lambda store, split=None: ({**train, **valid}, {}))
    return mods


def test_run_counts_every_setting_once(ledger):
    first = idea_ledger.run(store=None)
    assert first["scored"] == ["demo_break"]
    assert first["total_trials"] == idea_ledger.PRIOR_TRIALS + 5
    again = idea_ledger.run(store=None)  # unchanged file: nothing rescored, nothing added
    assert again["scored"] == [] and again["total_trials"] == first["total_trials"]
    rep = idea_ledger.report()
    row = rep["ideas"][0]
    assert row["id"] == "demo_break" and row["verdict"] == "rejected"
    assert "active" in row["failed"]  # 30 train sessions cannot give 40 trades
    assert rep["t_min"] == v3.T_MIN and rep["screen"] == v3.SCREEN


def _passing(monkeypatch):
    monkeypatch.setattr(v3, "T_MIN", -99)
    monkeypatch.setattr(v3, "MIN_TRADES", 1)
    judge = v3.judge
    monkeypatch.setattr(v3, "judge", lambda *a: (*judge(*a)[:2], {"active": True}))


def test_only_a_candidate_gets_exam_inputs(ledger, monkeypatch, tmp_path):
    _passing(monkeypatch)
    f = tmp_path / "demo_break.py"
    f.write_text("source")
    with pytest.raises(ValueError, match="never scored"):
        idea_ledger.exam_inputs(f)
    monkeypatch.setattr(idea_ledger, "_code_hash", lambda m: idea_ledger._hash("source"))
    idea_ledger.run(store=None)
    assert [c["id"] for c in idea_ledger.report()["candidates"]] == ["demo_break"]
    got = idea_ledger.exam_inputs(f)
    assert got["converted"] == ["stop", "target"] and got["research"][0] == 60 - v3.ADR_DAYS
    monkeypatch.setattr(v3, "T_MIN", 99)
    with pytest.raises(ValueError, match="train_t_at_bar"):
        idea_ledger.exam_inputs(f)


def test_correlations_count_sessions_nobody_traded():
    days = [f"2020-01-{i:02d}" for i in range(1, 21)]
    a = {d: 1.0 if i % 2 else -0.5 for i, d in enumerate(days)}
    top = idea_ledger._correlations({"a": a, "b": a, "c": {days[0]: 1.0}}, 500)
    assert top["a"] == {"with": "b", "rho": 1.0} and abs(top["c"]["rho"]) < 0.5
    assert idea_ledger._correlations({"a": a}, 500) == {} == idea_ledger._correlations({}, 0)


def test_changed_params_are_a_new_counted_variant(ledger):
    idea_ledger.run(store=None)
    ledger["demo_break"] = _idea(stop=10)
    out = idea_ledger.run(store=None)
    assert out["scored"] == ["demo_break"]
    assert out["total_trials"] > idea_ledger.PRIOR_TRIALS + 5


def test_broken_idea_is_recorded_as_error(ledger):
    def bad(bars, ctx, p):
        raise RuntimeError("boom")

    ledger["demo_break"].rule = bad
    idea_ledger.run(store=None)
    assert idea_ledger.report()["ideas"][0]["verdict"] == "error"


def _scaled(**exits):
    return lambda bars, ctx, p: [] if ctx.adr is None else [
        Candidate(60, 1, round(ctx.adr / 4), 30, **exits)]


def test_check_validates_candidates(ledger):
    with pytest.raises(ValueError, match="stop is always 8 ticks"):
        idea_check.check("demo_break")
    ledger["demo_break"].rule = _scaled()
    assert idea_check.check("demo_break")["ok"]
    ledger["demo_break"].META["regime"] = "wild"
    with pytest.raises(ValueError, match="regime"):
        idea_check.check("demo_break")
    del ledger["demo_break"].META["regime"]
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(389, 1, 4, 4)]
    with pytest.raises(ValueError):
        idea_check.check("demo_break")
    ledger["demo_break"].rule = _scaled(exit_index=180)
    assert idea_check.check("demo_break")["ok"]
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(60, 1, 4, 4, exit_index=61)]
    with pytest.raises(ValueError, match="exit_index"):
        idea_check.check("demo_break")
    ledger["demo_break"].rule = _scaled(trail=6, breakeven=4)
    assert idea_check.check("demo_break")["ok"]
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(60, 1, 4, 4, trail=0)]
    with pytest.raises(ValueError, match="trail must be a positive integer"):
        idea_check.check("demo_break")


def test_idle_rule_is_not_scored_or_counted(ledger):
    ledger["demo_break"].rule = lambda bars, ctx, p: []
    out = idea_ledger.run(store=None)
    assert out["scored"] == [] and out["inactive"] == {"demo_break": 0}
    assert out["total_trials"] == idea_ledger.PRIOR_TRIALS
    assert idea_ledger.report()["inactive"][0]["train_signals"] == 0
    assert idea_ledger.run(store=None)["inactive"] == {}  # recorded once, not re-tried


def test_old_fixed_tick_scores_count_but_do_not_block(ledger):
    params = ledger["demo_break"].META["params"]
    con = idea_ledger._db()
    for table in idea_ledger.OLD_TRIALS:
        con.execute(f"insert into {table} values (?,?,?,?,?,?,?,?,?)",
                    (idea_ledger._variant("h-" + str(params), params), "demo_break", "f", "c",
                     "{}", 1, "t", "{}", '{"train": {"2020-01-02": 5}}'))
    con.commit()
    assert idea_ledger.trial_count(con) == idea_ledger.PRIOR_TRIALS + 1
    out = idea_ledger.run(store=None)
    assert out["scored"] == ["demo_break"]
    assert out["total_trials"] == idea_ledger.PRIOR_TRIALS + 1 + 5
    assert idea_ledger.daily("demo_break") == {"train": {"2020-01-02": 5}}


def test_ledger_waits_for_a_busy_writer(tmp_path, monkeypatch):
    """Calibration and the worker share the ledger: a held lock is waited out, not a 5 s failure."""
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path))
    con = idea_ledger._db()
    assert con.execute("pragma busy_timeout").fetchone()[0] >= 60_000

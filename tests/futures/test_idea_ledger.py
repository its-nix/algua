"""Idea-file ledger: counting, screening and the synthetic check (no private data)."""

import types
from datetime import date

import pytest

from algua.futures import continuation_real, idea_ledger, screen
from algua.futures.intraday_ideas import Candidate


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
    monkeypatch.setattr(idea_ledger, "discover", lambda: mods)
    monkeypatch.setattr(idea_ledger, "_code_hash", lambda m: "h-" + str(m.META["params"]))
    monkeypatch.setattr(idea_ledger, "MIN_TRAIN_SIGNALS", 40)
    train = idea_ledger._synthetic_sessions(30, date(2023, 9, 1))
    valid = idea_ledger._synthetic_sessions(10, date(2024, 1, 2))
    monkeypatch.setattr(continuation_real, "load_sessions",
                        lambda store, split=None: ({**train, **valid}, {}))
    return mods


def test_bar_rises_with_trials():
    assert screen.t_bar(88) < screen.t_bar(500) < screen.t_bar(5000)
    assert 3.2 < screen.t_bar(88) < 3.3  # Bonferroni z at 5%/88


def test_run_counts_base_and_neighbours_once(ledger):
    first = idea_ledger.run(store=None)
    assert first["scored"] == ["demo_break"]
    assert first["total_trials"] == idea_ledger.PRIOR_TRIALS + 1 + 4
    again = idea_ledger.run(store=None)  # unchanged file: nothing rescored, nothing added
    assert again["scored"] == [] and again["total_trials"] == first["total_trials"]
    rep = idea_ledger.report()
    row = rep["ideas"][0]
    assert row["id"] == "demo_break" and row["verdict"] in ("candidate", "rejected")
    assert rep["t_bar"] == screen.current_t_bar(first["total_trials"])
    assert rep["screen"] == screen.CURRENT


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


def test_check_validates_candidates(ledger):
    assert idea_ledger.check("demo_break")["ok"]
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(389, 1, 4, 4)]
    with pytest.raises(ValueError):
        idea_ledger.check("demo_break")
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(60, 1, 4, 4, exit_index=180)]
    assert idea_ledger.check("demo_break")["ok"]
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(60, 1, 4, 4, exit_index=61)]
    with pytest.raises(ValueError, match="exit_index"):
        idea_ledger.check("demo_break")
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(60, 1, 4, 4, trail=6, breakeven=4)]
    assert idea_ledger.check("demo_break")["ok"]
    ledger["demo_break"].rule = lambda bars, ctx, p: [Candidate(60, 1, 4, 4, trail=0)]
    with pytest.raises(ValueError, match="trail must be a positive integer"):
        idea_ledger.check("demo_break")


def test_screen_requires_every_check():
    part = {"net_usd": 100.0, "daily_t_stat": 4.0, "excess_over_control_usd": 1.0,
            "plateau": True, "robustness": "pass"}
    trials = 40  # v1 t bar 3.02
    good = screen.screen_v1({"train": part, "validation": {"net_usd": 1.0}}, {}, trials)
    assert all(good.values())
    weak = screen.screen_v1({"train": {**part, "daily_t_stat": 2.9},
                             "validation": {"net_usd": 1.0}}, {}, trials)
    assert not weak["train_t_at_bar"]


def test_idle_rule_is_not_scored_or_counted(ledger):
    ledger["demo_break"].rule = lambda bars, ctx, p: []
    out = idea_ledger.run(store=None)
    assert out["scored"] == [] and out["inactive"] == {"demo_break": 0}
    assert out["total_trials"] == idea_ledger.PRIOR_TRIALS
    assert idea_ledger.report()["inactive"][0]["train_signals"] == 0
    assert idea_ledger.run(store=None)["inactive"] == {}  # recorded once, not re-tried


def test_rescoring_on_longer_history_is_not_a_new_trial(ledger):
    import json as _json

    params = ledger["demo_break"].META["params"]
    con = idea_ledger._db()
    variant = idea_ledger._variant("h-" + str(params), params)
    con.execute(
        f"insert into {idea_ledger.LEGACY_TRIALS} values (?,?,?,?,?,?,?,?,?)",
        (variant, "demo_break", "f", "c", _json.dumps(params), 1, "t", "{}", "{}"),
    )
    con.commit()
    assert idea_ledger.trial_count(con) == idea_ledger.PRIOR_TRIALS + 1
    out = idea_ledger.run(store=None)
    assert out["scored"] == ["demo_break"]  # legacy scores do not block the long-history run
    assert out["total_trials"] == idea_ledger.PRIOR_TRIALS + 1 + 4



def test_ledger_waits_for_a_busy_writer(tmp_path, monkeypatch):
    """Calibration and the worker share the ledger: a held lock is waited out, not a 5 s failure."""
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path))
    con = idea_ledger._db()
    assert con.execute("pragma busy_timeout").fetchone()[0] >= 60_000

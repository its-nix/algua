"""The sealed-only exam's calibration on invented data: seeds, the imitated exam, the choice."""

import json
from datetime import date

import numpy as np
import pytest

from algua.funnel import exam_bar as e
from algua.funnel import fakes
from algua.funnel import panel as p
from algua.funnel import score as s
from algua.scoring.exam import POOLED, RULES, SEALED_BARS, sealed_rule


def test_worthless_ideas_are_those_of_the_first_fake_run_and_power_seeds_are_new():
    old = [f for f in fakes.cells(30, 0) if not f.edge]
    got = e.cells(30, 5)
    assert got[: len(old)] == old
    planted = got[len(old):]
    assert len(planted) == 5 * len(e.EDGES) * len(e.PACE)
    assert min(f.seed for f in planted) >= 24 * fakes.PER_CELL  # past the 24 cells of the first run
    assert {f.edge for f in planted} == set(e.EDGES) and all(len(f.markets) == 1 for f in planted)


def test_imitated_exam_is_repeatable_and_marks_every_rule():
    scorer = s.Scorer(p.synthetic(120, date(2023, 6, 1)))
    fake = fakes.Fake.draw(7, 1.0, True, 0.3)
    got = e.imitate(scorer, fake, draws=50)
    assert got == e.imitate(scorer, fake, draws=50)
    assert set(got) == {"inconclusive", *RULES}
    assert all(0 <= v <= 1 for v in got.values())


def _row(edge, often, screen, shares, seed=0):
    exam = {"inconclusive": 0.0} | {n: shares.get(n, 0.0) for n in RULES}
    return {"seed": seed, "edge": edge, "often": often, "group": False, "first_test": True,
            "trades_a_year": 50.0, "screen": screen, "exam": exam}


def _luck(share_at):
    return [_row(0.0, 0.1, True, {sealed_rule(b): share_at[b] for b in SEALED_BARS}, k)
            for k in range(40)]


def test_choice_takes_the_lowest_safe_bar_with_useful_power():
    luck = _luck({1.65: 0.06, 2.0: 0.02, 2.33: 0.01})
    good = [_row(0.2, 0.4, True, {sealed_rule(2.0): 0.6})] * 30
    got = e.choose(luck + good)
    assert got["bar"] == 2.0 and got["rule"] == sealed_rule(2.0) and got["power"] == 0.6


def test_choice_leaves_a_weak_bar_to_the_owner():
    luck = _luck({1.65: 0.06, 2.0: 0.02, 2.33: 0.01})
    weak = [_row(0.2, 0.4, True, {sealed_rule(2.0): 0.4, sealed_rule(2.33): 0.3})] * 30
    got = e.choose(luck + weak)
    assert got["bar"] is None and got["lowest_safe"] == 2.0 and "owner" in got["why"]
    assert e.choose(_luck({1.65: 0.2, 2.0: 0.2, 2.33: 0.2}) + weak)["bar"] is None
    assert e.choose(weak)["bar"] is None  # no worthless idea reached the exam: no choice


def test_table_counts_the_exam_among_screened_ideas_and_alone():
    rows = [_row(0.2, 0.4, True, {POOLED: 1.0}), _row(0.2, 0.4, False, {POOLED: 0.5}),
            {"seed": 3, "edge": 0.2, "often": 0.4, "group": False, "first_test": False,
             "trades_a_year": 40.0}]
    cell = e.table(rows)["cells"][0]
    assert (cell["ideas"], cell["screen"], cell["trades_a_year"]) == (3, 1, 50.0)
    assert cell["given_screen"][POOLED] == (1.0, 1.0)
    assert cell["exam_alone"][POOLED] == 0.75 and cell["funnel"][POOLED] == pytest.approx(1 / 3,
                                                                                          abs=1e-4)


def test_upper_bound_covers_the_mean():
    mean, upper = e._mean_upper(list(np.linspace(0, 0.1, 21)), 3)
    assert mean == pytest.approx(0.05) and mean < upper < 0.1


def test_an_earlier_run_gives_the_screened_seeds_and_is_checked(tmp_path):
    old = tmp_path / "run1.jsonl"
    rows = [{"seed": 1, "edge": 0.0, "first_test": True, "screens": [{"passed": True}]},
            {"seed": 2, "edge": 0.0, "first_test": True, "screens": [{"passed": False}]},
            {"seed": 3, "edge": 0.0, "first_test": False, "screens": []},
            {"seed": 4, "edge": 0.1, "first_test": True, "screens": [{"passed": True}]}]
    old.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert e.screened_in(old) == {1}
    new = [{"seed": 1, "first_test": True, "screen": True},
           {"seed": 2, "first_test": True, "screen": True},
           {"seed": 3, "first_test": False}, {"seed": 9, "first_test": False}]
    assert e.agreement(new, old) == {"compared": 3, "differ": 1}


def test_a_planted_edge_sits_the_exam_once_past_the_first_test(monkeypatch):
    scorer = s.Scorer(p.synthetic(120, date(2023, 6, 1)))
    monkeypatch.setattr(e, "first_test", lambda score: {"passed": True})
    monkeypatch.setattr(e, "DRAWS", 20)
    planted = e.run(scorer, fakes.Fake.draw(5, 1.0, False, 0.2))
    assert set(planted["exam"]) == {"inconclusive", *RULES} and "screen" in planted
    worthless = e.run(scorer, fakes.Fake.draw(6, 1.0, False))
    assert ("exam" in worthless) == worthless["screen"]  # luck sits it only past the screen


def test_the_command_reruns_only_what_the_earlier_run_screened(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from algua.cli.main import app

    old = tmp_path / "run1.jsonl"
    kept = e.cells(2, 0)[1].seed
    old.write_text(json.dumps({"seed": kept, "edge": 0.0, "first_test": True,
                               "screens": [{"passed": True}]}) + "\n")
    seen = []

    def fake_run(panel, out, todo, jobs):
        seen.extend(todo)
        rows = [{"seed": f.seed, "edge": f.edge, "often": f.often, "group": False,
                 "first_test": False, "trades_a_year": 1.0} for f in todo]
        out.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return rows

    monkeypatch.setattr(e, "run_cells", fake_run)
    monkeypatch.setattr(e, "IDEAS", 2)
    monkeypatch.setattr(e, "POWER", 1)
    out = tmp_path / "out.jsonl"
    got = CliRunner().invoke(app, ["funnel", "exam-bar", "--out", str(out), "--screened-in",
                                   str(old)])
    assert got.exit_code == 0, got.output
    body = json.loads(got.output)
    assert [f.seed for f in seen if not f.edge] == [kept]
    assert len([f for f in seen if f.edge]) == len(e.EDGES) * len(e.PACE)
    assert body["earlier_run"] == {"compared": 1, "differ": 1, "screened": 1}

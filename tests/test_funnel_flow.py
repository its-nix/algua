"""One idea from its file to the judge's mailbox, on an invented panel."""

import json
from datetime import date

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.funnel import exam, flow, panel, steps
from algua.funnel.ledger import Ledger, count
from algua.funnel.score import Scorer
from algua.trials import ledger as trials

IDEA = '''
from algua.funnel.engine import Trade

PARAMS = {"stop": 30, "gap": 10}
MARKETS = ("GC", "HG")
SIGNAL = ("gap", 1)


def rule(day, p):
    return [Trade(i, 1, p["stop"], p["stop"], m) for m in day.markets for i in (400, 1000)
            if p["gap"] < 100]
'''


@pytest.fixture(scope="module")
def scorer():
    return Scorer(panel.synthetic(160, date(2018, 9, 3)))


@pytest.fixture
def run(scorer, tmp_path, monkeypatch):
    """A flow with three fixes, in which every decision is yes unless a test says otherwise."""
    monkeypatch.setattr(flow, "MAX_FIXES", 3)
    monkeypatch.setattr(steps, "first_test", lambda s: {"passed": True})
    monkeypatch.setattr(steps, "judge_fix",
                        lambda a, b, link: steps.FixResult(True, not link, 1.0))

    seen = []

    def screen(score, around, regime, link_bar):
        around()
        seen.append(link_bar)
        return {"passed": True, "t": 3.0, "checks": {"t_at_bar": True}}

    monkeypatch.setattr(steps, "screen", screen)
    out = flow.Flow(scorer, Ledger(tmp_path / "funnel" / "ledger.db"))
    out.link_bars = seen
    return out


def test_an_idea_goes_through_every_step_once(run, scorer, tmp_path):
    assert run.test("gold_gap", IDEA)["passed"]
    report = run.losses("gold_gap")
    assert report["kept"] == [] and "signal_stronger" in report["menu"]
    assert run.fix("gold_gap", "only_open")["tries_left"] == 2
    assert run.fix("gold_gap", "stop_wider")["kept"]
    assert run.losses("gold_gap")["kept"] == ["only_open", "stop_wider"]
    run.screen("gold_gap")
    with pytest.raises(ValueError, match="already screened"):
        run.fix("gold_gap", "only_calm")
    assert run.screen("gold_gap") == {"passed": True, "t": 3.0, "checks": {"t_at_bar": True}}

    sent = run.submit("gold_gap", tmp_path / "inbox")
    doc = json.loads((tmp_path / "inbox" / f"{sent['ticket']}.json").read_text())
    n, total, squares = doc["exam"]["research"]
    # The one file the judge gets trades exactly what the funnel screened.
    got = scorer.score(exam.load_rule(doc["source"]).rule, doc["exam"]["params"],
                       doc["exam"]["markets"], *steps.RESEARCH)
    assert (n, total) == (len(got.days), pytest.approx(got.total().sum()))
    assert squares == pytest.approx((got.total() ** 2).sum()) and got.trades.any()
    assert {t.index for _, t, _ in got.fills} == {1000} and {
        t.stop for _, t, _ in got.fills} == {45}


def test_a_link_idea_keeps_the_late_years_shut_until_the_screen(run, monkeypatch):
    monkeypatch.setattr(flow, "LINK_BAR", None)
    with pytest.raises(ValueError, match="no link bar"):
        run.test("from_link", IDEA, link=True)
    monkeypatch.setattr(flow, "LINK_BAR", 2.0)
    run.test("from_link", IDEA, link=True)
    got = run.fix("from_link", "only_open")  # ``judge_fix`` was told, and the refiner is not
    assert got["helps_late"] is None and not got["kept"]
    run.screen("from_link")
    run.test("not_from_link", IDEA + "# other")
    run.screen("not_from_link")
    assert run.link_bars == [2.0, None]


def test_every_setting_counts_and_nothing_is_rewritten(run, tmp_path):
    run.test("gold_gap", IDEA)
    run.fix("gold_gap", "only_open")
    run.screen("gold_gap")
    assert count(run.ledger.path) == 2 + 4  # base, one fix, two nearby values of two parameters
    got = flow.report(run.ledger)
    assert got["passed_screen"] == 1 and got["passes_by_luck_if_all_worthless"] == 0.0
    run.test("from_link", IDEA + "# link", link=True)
    assert flow.report(run.ledger)["passes_by_luck_if_all_worthless"] == 0.02  # 0.4% and 1.2%
    assert run.test("gold_gap", IDEA) == {"passed": True} and count(run.ledger.path) == 7
    with pytest.raises(ValueError, match="needs a new name"):
        run.test("gold_gap", IDEA + "# changed")
    with pytest.raises(ValueError, match="needs a new name"):
        run.test("same_code", IDEA)
    assert count(tmp_path / "none.db") is None
    csv, lab = tmp_path / "t.csv", tmp_path / "lab.txt"
    csv.write_text("date,kind,source,id,trials,evidence\n")
    lab.write_text("")
    got = trials.count({"funnel": 6}, path=csv, lab_path=lab)
    assert got["total"] == 6 and got["stale"] == ["funnel"]


def test_three_tries_and_a_refused_one_counts(run, monkeypatch):
    run.test("gold_gap", IDEA)
    monkeypatch.setattr(steps, "judge_fix", lambda a, b, link: steps.FixResult(False, True, 0.5))
    got = run.fix("gold_gap", "only_calm")
    assert got["kept"] is False and got["helps_late"] is None  # nothing about the late years
    with pytest.raises(ValueError, match="was tried"):
        run.fix("gold_gap", "only_calm")
    run.fix("gold_gap", "only_wild")
    run.fix("gold_gap", "not_night")
    with pytest.raises(ValueError, match="tries are used"):
        run.fix("gold_gap", "not_open")
    assert run.losses("gold_gap")["kept"] == []


def test_no_fixes_are_allowed_now(run, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(steps, "first_test", lambda s: {"passed": True})
    run.test("gold_gap", IDEA)
    got = run.losses("gold_gap")
    assert got["tries_left"] == 0 and got["menu"] == [] and got["trades"]
    with pytest.raises(ValueError, match="tries are used"):
        run.fix("gold_gap", "only_open")


def test_steps_cannot_be_skipped(run, tmp_path, monkeypatch):
    for step in (run.losses, run.screen):
        with pytest.raises(ValueError, match="first test"):
            step("gold_gap")
    monkeypatch.setattr(steps, "first_test", lambda s: {"passed": False})
    run.test("gold_gap", IDEA)
    with pytest.raises(ValueError, match="first test"):
        run.fix("gold_gap", "only_open")
    with pytest.raises(ValueError, match="screen"):
        run.submit("gold_gap", tmp_path / "inbox")


def test_a_rule_that_breaks_is_a_recorded_failure(run):
    got = run.test("broken", IDEA.replace("p[\"gap\"] < 100", "1 / 0"))
    assert got["passed"] is False and "ZeroDivisionError" in got["error"]
    assert count(run.ledger.path) == 1


@pytest.mark.parametrize("old, new", [
    ('{"stop": 30, "gap": 10}', "{}"), ('"gap": 10', '"gap": 0.5'), ('("GC", "HG")', '("NQ",)'),
    ('("GC", "HG")', '("GC", "GC")'), ('("gap", 1)', '("size", 1)'),
    ("SIGNAL", 'REGIME = "rainy"\nSIGNAL')])
def test_a_malformed_idea_is_refused_before_it_is_frozen(run, old, new):
    with pytest.raises(ValueError):
        run.test("gold_gap", IDEA.replace(old, new))
    assert flow.report(run.ledger)["ideas"] == 0


def test_check_runs_the_code_on_invented_prices():
    got = flow.check("gold_gap", IDEA)
    assert got["ok"] and got["signals"] > 500 and got["markets"] == ["GC", "HG"]
    peeks = IDEA.replace('p["gap"] < 100', "day.bars[m][i + 5, 3] > day.bars[m][i, 3]")
    for bad in (peeks, "import sys; sys.exit()", "def rule(:", "PARAMS = {}"):
        got = flow.check("gold_gap", bad)
        assert not got["ok"] and got["error"]


def test_commands(scorer, tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(tmp_path / "ledger.db"))
    monkeypatch.setattr(panel.Panel, "load", classmethod(lambda cls, path: scorer.panel))
    (tmp_path / "gold_gap.py").write_text(IDEA)
    got = CliRunner().invoke(app, ["funnel", "test", str(tmp_path / "gold_gap.py")])
    assert got.exit_code == 0 and json.loads(got.stdout)["passed"] is False  # random prices
    got = CliRunner().invoke(app, ["funnel", "report"])
    assert json.loads(got.stdout)["ideas"] == 1
    assert CliRunner().invoke(app, ["funnel", "fix", "gold_gap", "only_calm"]).exit_code != 0

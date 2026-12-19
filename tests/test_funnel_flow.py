"""One idea from its file to the judge's mailbox, on an invented panel."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from functools import partial
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.funnel import exam, fakes, flow, jail, panel, steps
from algua.funnel.attacks import attack
from algua.funnel.engine import Trade, net_r
from algua.funnel.ledger import Ledger, count
from algua.funnel.score import Scorer
from algua.trials import ledger as trials

IDEA = '''
from algua.funnel.engine import Trade

PARAMS = {"stop": 30, "gap": 10}
MARKETS = ("GC", "HG")
SIGNAL = ("gap", 1)


def rule(day, p):
    return [Trade(i, 1, p["stop"], 3 * p["stop"], m) for m in day.markets for i in (400, 1000)
            if p["gap"] < 100]
'''


LATE_PANEL = (date(2019, 2, 1), date(2019, 5, 1))  # the last months of the invented panel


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

    def screen(score, around, attacks, regime, link_bar):
        around()
        attacks(steps.inside(score, steps.TRAINING))
        seen.append(link_bar)
        return {"passed": True, "t": 3.0, "checks": {"t_at_bar": True}}

    monkeypatch.setattr(steps, "screen", screen)
    out = flow.Flow(scorer, Ledger(tmp_path / "funnel" / "ledger.db"))
    out.link_bars = seen
    return out


def test_an_idea_goes_through_every_step_once(run, scorer, tmp_path, monkeypatch):
    research = flow.Flow._research  # this idea loses in the invented panel's last months
    monkeypatch.setattr(flow.Flow, "_research", lambda *a: (research(*a)[0], 1.0, research(*a)[2]))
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


def test_the_jail_lets_every_real_answer_through(run, scorer, monkeypatch):
    run.test("gold_gap", IDEA)
    answers = [run.losses("gold_gap"), run.fix("gold_gap", "only_open")]
    monkeypatch.undo()
    monkeypatch.setattr(steps, "BAR", -99.0)
    idea = flow.Idea.load("gold_gap", IDEA)
    got = scorer.score(idea.rule, idea.params, idea.markets, *steps.TRAINING)
    answers += [steps.first_test(got), steps.screen(
        got, lambda: [got], partial(attack, scorer, got), bar=-99.0, link_bar=1.0)]
    for answer in answers:
        text = json.dumps(answer, default=lambda x: x.item())
        assert jail._known(json.loads(text)) == json.loads(
            text, parse_float=lambda x: round(float(x), 3))
    assert set(answers[0]["trades"]["hours"]) and "late_t" in answers[3]


def test_a_link_idea_keeps_the_late_years_shut_until_the_screen(run):
    run.test("from_link", IDEA, link=True)
    got = run.fix("from_link", "only_open")  # ``judge_fix`` was told, and the refiner is not
    assert got["helps_late"] is None and not got["kept"]
    run.screen("from_link")
    run.test("not_from_link", IDEA + "# other")
    run.screen("not_from_link")
    assert run.link_bars == [2.2, None]  # the bar for three fixes


def test_every_setting_counts_and_nothing_is_rewritten(run, tmp_path):
    run.test("gold_gap", IDEA)
    run.fix("gold_gap", "only_open")
    run.screen("gold_gap")
    assert count(run.ledger.path) == 2 + 4  # base, one fix, two nearby values of two parameters
    got = flow.report(run.ledger)
    assert got["passed_screen"] == 1
    assert got["passes_by_luck_if_all_worthless"] == {"seen": 0.04, "at_most": 0.05}  # 3 fixes
    run.test("from_link", IDEA + "# link", link=True)
    got = flow.report(run.ledger)["passes_by_luck_if_all_worthless"]
    assert got == {"seen": 0.05, "at_most": 0.07}  # 3.7% and 1.0%; 4.84% and 1.69%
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


def test_a_rule_that_breaks_later_still_ends_its_step(run):
    broken = IDEA.replace('p["gap"] < 100', 'p["gap"] < 100 // (p["stop"] != 45)')
    run.test("wide_breaks", broken)  # breaks at one and a half times its stop, only
    got = run.fix("wide_breaks", "only_open")
    assert got["kept"]
    real = run.scorer.score
    run.scorer = SimpleNamespace(score=lambda rule, params, *a: real(
        rule, {**params, "stop": 45}, *a), daily=run.scorer.daily)
    got = run.fix("wide_breaks", "only_calm")
    assert got == {"kept": False, "early_t": None, "helps_early": False, "helps_late": None,
                   "tries_left": 1}
    run.scorer = SimpleNamespace(score=real, daily=run.scorer.daily)
    got = run.screen("wide_breaks")  # a nearby setting
    assert got == {"passed": False, "t": None, "checks": {"runs": False}}
    assert "ZeroDivisionError" in run.ledger.attempts("wide_breaks", ("screen",))[0].result["error"]
    assert flow.report(run.ledger)["by_idea"]["wide_breaks"]["failed"] == ["runs"]
    assert run.screen("wide_breaks") == got  # asked again, the same answer


def test_a_break_in_the_late_years_says_nothing_of_them(run):
    late = IDEA.replace('p["gap"] < 100', 'day.date.year < 2019 or day.missing')
    got = run.test("breaks_late", late)
    assert got == {"passed": False, "error": "the rule breaks on some day after the early years"}
    early = IDEA.replace('p["gap"] < 100', "day.missing")
    got = run.test("breaks_early", early)["error"]
    assert got.endswith("AttributeError")  # not its text, which could quote prices
    assert "missing" in flow.check("breaks_early", early)["error"]  # invented prices: its text too


def test_the_year_after_training_never_decides_the_screen(run, tmp_path, monkeypatch):
    monkeypatch.setattr(steps, "TRAINING", (steps.EARLY[0], date(2019, 3, 1)))
    run.test("breaks_after", IDEA.replace('p["gap"] < 100', "day.date < LAST or day.missing")
             + "\n\nfrom datetime import date\nLAST = date(2019, 3, 1)\n")
    assert run.screen("breaks_after") == {"passed": True, "t": 3.0, "checks": {"t_at_bar": True}}
    with pytest.raises(ValueError, match="breaks after the training years"):
        run.submit("breaks_after", tmp_path / "inbox")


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
    ('{"stop": 30, "gap": 10}', "{}"), ('"gap": 10', '"gap": 0.5'), ('("GC", "HG")', '("FDAX",)'),
    ('("GC", "HG")', '("GC", "GC")'), ('("gap", 1)', '("size", 1)'),
    ("MARKETS", "PLACES"), ('("gap", 1)', "1"), ('("gap", 1)', '(["gap"], 1)'),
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


def _winner(scorer):
    """An idea that knows each day's better side, so every real decision has something to pass."""
    sides = {}
    for i, day in enumerate(scorer.panel.days):
        seen = scorer.day(i, ("GC",))
        if seen.markets:
            size = round(seen.adr["GC"] * 0.3)
            won = [net_r(t, scorer.replay(i, t)) for t in (
                Trade(1000, side, size, 2 * size, "GC") for side in (1, -1))]
            sides[day.toordinal()] = 1 if won[0] >= won[1] else -1
    return f"""
from algua.funnel.engine import Trade

PARAMS = {{"stop": 30}}
MARKETS = ("GC",)
SIDES = {sides}


def rule(day, p):
    size = round(day.adr.get("GC", 0) * p["stop"] / 100)
    return [Trade(1000, SIDES[day.date.toordinal()], size, 2 * size, "GC")] if day.markets else []
"""


def test_the_real_decisions_from_test_to_mailbox(scorer, tmp_path, monkeypatch):
    """Nothing stubbed but the prices and the number of fixes: the commands, one after another."""
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(tmp_path / "ledger.db"))
    monkeypatch.setenv("ALGUA_JUDGE_INBOX", str(tmp_path / "inbox"))
    monkeypatch.setattr(panel.Panel, "load", classmethod(lambda cls, path: scorer.panel))
    monkeypatch.setattr(flow, "MAX_FIXES", 1)
    monkeypatch.setattr(steps, "VALIDATION", LATE_PANEL)  # the invented panel has no 2024
    (tmp_path / "winner.py").write_text(_winner(scorer))

    def call(*args):
        got = CliRunner().invoke(app, ["funnel", *args])
        assert got.exit_code == 0, got.stdout
        return json.loads(got.stdout, parse_constant=pytest.fail)  # no NaN or infinity

    got = call("test", str(tmp_path / "winner.py"))
    assert got["passed"] and all(got["checks"].values())
    assert call("losses", "winner")["tries_left"] == 1
    got = call("fix", "winner", "only_night")  # leaves no trade
    assert not got["kept"] and got["early_t"] is None
    got = call("screen", "winner")
    assert got["passed"] and len(got["checks"]) == 14 and got["t"] > 2.7
    assert call("submit", "winner")["submitted"] and call("report")["passed_screen"] == 1
    assert call("submit", "winner")["reason"] == "already submitted"  # one exam
    assert len(list((tmp_path / "inbox").glob("*.json"))) == 1


def test_the_fake_run_goes_on_where_it_was_cut(scorer, tmp_path, monkeypatch):
    monkeypatch.setattr(panel.Panel, "load", classmethod(lambda cls, path: scorer.panel))
    monkeypatch.setattr(fakes, "ProcessPoolExecutor", ThreadPoolExecutor)
    out, args = tmp_path / "run.jsonl", ["--ideas", "1", "--power", "0", "--jobs", "1"]
    whole = CliRunner().invoke(app, ["funnel", "fakes", "--out", str(out), *args])
    assert whole.exit_code == 0 and len(json.loads(whole.stdout)["cells"]) == 6
    lines = out.read_text()
    out.write_text(lines[:-20])  # killed while it wrote the last line
    again = CliRunner().invoke(app, ["funnel", "fakes", "--out", str(out), *args])
    assert again.stdout == whole.stdout and out.read_text() == lines
    out.write_text(lines + lines.splitlines()[0].replace('"seed": 0,', '"seed": 7,') + "\n")
    again = CliRunner().invoke(app, ["funnel", "fakes", "--out", str(out), *args])
    assert again.stdout == whole.stdout  # another run's idea in the file does not count
    with pytest.raises(ValueError, match="seeds"):
        fakes.cells(fakes.PER_CELL + 1, 0)


def test_an_idea_the_desk_cannot_place_is_marked_not_ready_for_paper(run, tmp_path, monkeypatch):
    research = flow.Flow._research  # both make money in the year after training
    monkeypatch.setattr(flow.Flow, "_research", lambda *a: (research(*a)[0], 1.0, research(*a)[2]))
    run.test("gold_gap", IDEA)
    run.test("gold_break", IDEA.replace('p["stop"], m)', 'p["stop"], m, entry="stop", offset=5)'))
    for name in ("gold_gap", "gold_break"):
        assert run.screen(name) == {"passed": True, "t": 3.0, "checks": {"t_at_bar": True}}
    kept = {a.idea: a.result for a in run.ledger.attempts(steps=("screen",))}
    assert (kept["gold_gap"]["entries"], kept["gold_break"]["entries"]) == (["limit"], ["stop"])
    assert flow.desk_ready({"passed": True}) is True  # a funnel-1 screen: limit only
    by_idea = flow.report(run.ledger)["by_idea"]
    assert (by_idea["gold_gap"]["desk_ready"], by_idea["gold_break"]["desk_ready"]) == (True, False)
    assert run.submit("gold_gap", tmp_path / "inbox")["desk_ready"] is True
    sent = run.submit("gold_break", tmp_path / "inbox")
    assert sent["submitted"] and sent["desk_ready"] is False
    doc = json.loads(next((tmp_path / "inbox").glob(f"{sent['ticket']}.json")).read_text())
    assert doc["engine"] == "funnel-engine-2" and doc["judge"] == exam.JUDGE_VERSION
    with closing(sqlite3.connect(run.ledger.path)) as db:
        versions = {v for (v,) in db.execute("select distinct version from attempts")}
    assert versions == {flow.VERSION} == {"funnel-6"}


def test_the_desk_check_reads_the_code_too(run):
    assert flow.entries_in_code(IDEA) == set()
    assert flow.entries_in_code("Trade(1, 1, 2, 3, 'SP', entry='market')") == {"market"}
    assert flow.entries_in_code("Trade(1, 1, 2, 3, 'SP', entry=kind)") == {"unknown"}
    assert flow.entries_in_code("Trade(*args)") == {"unknown"}
    assert flow.entries_in_code("Trade(1, 1, 2, 3, 'SP', None, None, None, 'stop', offset=4)") == {
        "unknown"}
    assert flow.entries_in_code("Trade(**kw)") == {"unknown"}
    assert flow.entries_in_code("replace(t, entry='stop', offset=3)") == {"stop"}
    # A rule that asks for a stop entry only on a day that never comes is still not ready.
    never = ("    if day.date.year == 1900:\n"
             "        return [Trade(1000, 1, 5, 5, 'GC', entry='stop', offset=2)]\n    return [")
    rare = IDEA.replace("    return [", never)
    run.test("rare_break", rare)
    run.screen("rare_break")
    assert not flow.report(run.ledger)["by_idea"]["rare_break"]["desk_ready"]


def test_a_nearby_setting_under_2r_is_left_out_not_a_fault(run):
    """Near 2R, a wider stop or a nearer target is a setting the idea may not trade."""
    tight = IDEA.replace('{"stop": 30, "gap": 10}', '{"stop": 30, "target": 80, "gap": 10}')
    tight = tight.replace('3 * p["stop"]', 'p["target"]')
    run.test("tight", tight)
    assert run.screen("tight")["passed"]
    near = run.ledger.attempts("tight", ("nearby",))
    assert [a.params for a in near if a.result.get("under_2r")] == [
        {"stop": 45, "target": 80, "gap": 10}, {"stop": 30, "target": 53, "gap": 10}]
    assert sum("net_r" in a.result for a in near) == 4


def test_an_idea_that_loses_in_the_validation_year_never_reaches_the_exam(run, tmp_path,
                                                                          monkeypatch):
    """Owner decision 2026-12-19: one check before the one exam; its number stays in the ledger."""
    run.test("gold_gap", IDEA)
    monkeypatch.setattr(steps, "VALIDATION", (date(2030, 1, 1), date(2031, 1, 1)))  # no trades
    answer = run.screen("gold_gap")
    assert "validation_r" not in answer and "research" not in answer
    with pytest.raises(ValueError, match="year after training"):
        run.submit("gold_gap", tmp_path / "inbox")
    got = flow.report(run.ledger)
    assert got["passed_screen"] == 1 and got["passed_validation_year"] == 0
    assert got["by_idea"]["gold_gap"]["validation_year_profit"] is False


def test_the_report_counts_a_stop_idea_at_the_stop_figure(run, monkeypatch):
    monkeypatch.setattr(flow, "MAX_FIXES", 0)
    run.test("limit_idea", IDEA)
    stop = '\ndef never():\n    return Trade(0, 1, 1, 2, "SP", entry="stop", offset=1)\n'
    run.test("stop_idea", IDEA + stop)
    got = flow.report(run.ledger)["passes_by_luck_if_all_worthless"]
    assert got == {"seen": 0.01, "at_most": 0.02}  # 0.4% + 0.8%, and 0.91% + 1.44%
    monkeypatch.setattr(flow, "MAX_FIXES", 1)
    assert flow.report(run.ledger)["passes_by_luck_if_all_worthless"] is None  # stop: not measured

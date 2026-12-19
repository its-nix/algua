"""The blind judge on an invented panel (no licensed data)."""

import json
from dataclasses import replace

import numpy as np
import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.funnel import exam, panel
from algua.funnel import score as s
from algua.funnel.engine import Trade
from algua.scoring import exam as scoring
from algua.scoring.exam import POOLED, SEALED_BARS, sealed_rule

IDEA = '''
from algua.funnel.engine import Trade


def rule(day, p):
    return [Trade(1020, 1, p["stop"], 2 * p["stop"], m) for m in day.markets]
'''
EVIDENCE = {"params": {"stop": 30}, "markets": ["GC", "HG"], "research": [3000, 300.0, 3000.0]}


@pytest.fixture
def sealed(monkeypatch):
    """An invented panel from September 2023 on: about 320 sessions before the sealed start."""
    got = panel.synthetic(360, exam.FIRST)
    assert got.days[-1] > exam.SEALED
    monkeypatch.setattr(exam, "END", got.through)
    monkeypatch.setattr(exam.Panel, "load", classmethod(lambda cls, path, end: got))
    return got


def _judge(tmp_path, approve=True):
    """One run of the judge, with every submission approved unless told otherwise."""
    if approve:
        texts = [f.read_text() for f in (tmp_path / "inbox").glob("*.json")]
        docs = [json.loads(x) for x in texts if x.startswith('{"')]
        tickets = [exam.ticket(d) for d in docs if "exam" in d]
        (tmp_path / "state").mkdir(exist_ok=True)
        (tmp_path / "state" / "approved.txt").write_text("\n".join(tickets))
    return exam.judge(tmp_path / "panel", tmp_path / "inbox", tmp_path / "state")


def test_one_exam_per_code_and_per_name(tmp_path):
    inbox = tmp_path / "inbox"
    assert exam.submit(inbox, "demo", IDEA, EVIDENCE, True)["submitted"]
    assert not exam.submit(inbox, "other", IDEA, EVIDENCE, True)["submitted"]
    assert not exam.submit(inbox, "demo", IDEA + "# tweak\n", EVIDENCE, True)["submitted"]
    with pytest.raises(ValueError, match="evidence"):
        exam.submit(inbox, "third", "x", {"params": {}}, True)


@pytest.mark.parametrize("wrong", [
    {"markets": ["FDAX"]}, {"markets": []}, {"markets": "GC"}, {"markets": ["GC", "GC"]},
    {"params": {"stop": 1.5}}, {"params": [30]}, {"research": [3000, 300.0]},
    {"research": [1, 1.0, 1.0]}, {"research": [3000, float("nan"), 3000.0]},
    {"research": [3000, 300.0, 0.0]}, {"research": ["3000", 300.0, 3000.0]}])
def test_evidence_the_judge_could_not_score_is_refused(tmp_path, sealed, wrong):
    with pytest.raises(ValueError, match=next(iter(wrong))):
        exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE | wrong, True)
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)  # edited by hand: not judged
    path = next((tmp_path / "inbox").glob("*.json"))
    path.write_text(json.dumps(json.loads(path.read_text()) | {"exam": EVIDENCE | wrong}))
    got = _judge(tmp_path)
    assert got["judged"] == 0 and got["unreadable_submissions"] == 1


@pytest.mark.parametrize("broken", [
    "def rule(:", "x = 1", "def rule(day, p):\n    return [1 / 0]",
    "def rule(day, p):\n    return None", "import sys; sys.exit()",
    "import sys\ndef rule(day, p):\n    sys.exit()",
    "from algua.funnel.engine import Trade\ndef rule(day, p):\n    return [Trade(1020.0, 1, 9, 9)]",
    "def rule(day, p):\n    while True: pass"])
def test_an_ideas_own_fault_is_its_verdict(tmp_path, sealed, broken, monkeypatch):
    monkeypatch.setattr(exam, "LIMIT", 1)
    exam.submit(tmp_path / "inbox", "demo", broken, EVIDENCE, True)
    assert _judge(tmp_path)["error"] == 1


def test_an_idea_that_kills_the_judge_goes_to_the_back_of_the_queue(tmp_path, sealed, monkeypatch):
    for name in ("one", "two", "three"):
        exam.submit(tmp_path / "inbox", name, IDEA + f"# {name}", EVIDENCE, True)
    seen = []

    def killed(scorer, doc):
        seen.append(doc["id"])
        raise KeyboardInterrupt  # stands in for a kill: nothing after it runs

    monkeypatch.setattr(exam, "_one", killed)
    for _ in range(3 * exam.MAX_KILLS):
        with pytest.raises(KeyboardInterrupt):
            _judge(tmp_path)
    assert set(seen[:3]) == {"one", "two", "three"} and seen[3] == seen[0]
    got = _judge(tmp_path)  # enough: now it is the idea's own fault
    assert got["error"] == got["judged"] == 3 and len(seen) == 3 * exam.MAX_KILLS


def test_an_idea_that_keeps_running_out_of_memory_gets_an_error(tmp_path, sealed):
    broken = "def rule(day, p):\n    raise MemoryError"
    exam.submit(tmp_path / "inbox", "demo", broken, EVIDENCE, True)
    for _ in range(exam.MAX_KILLS):
        with pytest.raises(RuntimeError, match="MemoryError"):
            _judge(tmp_path)
    assert _judge(tmp_path)["error"] == 1


def test_the_judges_panel_needs_its_own_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("ALGUA_FUNNEL_PANEL", raising=False)
    got = CliRunner().invoke(app, ["funnel", "build-panel", "--raw-dir", str(tmp_path),
                                   "--for-judge"])
    assert got.exit_code != 0 and "ALGUA_FUNNEL_PANEL" in got.output


def test_judge_faults_never_add_up_to_a_verdict(tmp_path, sealed, monkeypatch):
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    with monkeypatch.context() as patch:
        patch.setattr(exam, "_one", lambda scorer, doc: 1 / 0)
        for _ in range(exam.MAX_KILLS + 1):
            with pytest.raises(RuntimeError, match="judge fault"):
                _judge(tmp_path)
    got = _judge(tmp_path)
    assert got["judged"] == 1 and got["error"] == 0


@pytest.mark.parametrize("market", ["SP", "CL"])
@pytest.mark.parametrize("gone", [slice(0, 9), slice(200, 209), slice(-9, None)])
def test_a_hole_in_the_sealed_data_spends_no_exam(tmp_path, sealed, monkeypatch, market, gone):
    contract = sealed.contract[market].copy()
    contract[gone] = 0
    holed = replace(sealed, contract=sealed.contract | {market: contract})
    monkeypatch.setattr(exam.Panel, "load", classmethod(lambda cls, path, end: holed))
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    with pytest.raises(ValueError, match=f"no {market} between"):
        _judge(tmp_path)
    assert (tmp_path / "state" / "verdicts.jsonl").read_text() == ""


def test_the_judge_itself_gives_one_exam_per_code_and_per_name(tmp_path, sealed):
    inbox = tmp_path / "inbox"
    exam.submit(inbox, "demo", IDEA, EVIDENCE, True)
    first = next(inbox.glob("*.json"))
    (inbox / "0copy.json").write_text(first.read_text())
    exam.submit(tmp_path / "else", "demo", IDEA + "# tweak", EVIDENCE, True)
    tweak = json.loads(next((tmp_path / "else").glob("*.json")).read_text())
    (inbox / "0tweak.json").write_text(json.dumps(tweak | {"submitted_at": "2099"}))
    assert _judge(tmp_path)["judged"] == 1 and _judge(tmp_path)["judged"] == 1
    row = json.loads((tmp_path / "state" / "verdicts.jsonl").read_text())
    assert row["sha"] == json.loads(first.read_text())["sha"]  # the first one submitted


def test_only_reviewed_code_is_run(tmp_path, sealed, monkeypatch):
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    with monkeypatch.context() as patch:
        patch.setattr(exam, "load_rule", lambda source: pytest.fail("ran unreviewed code"))
        got = _judge(tmp_path, approve=False)
    assert got["judged"] == 0 and got["waiting_for_review"] == 1
    path = next((tmp_path / "inbox").glob("*.json"))
    approved = tmp_path / "state" / "approved.txt"
    approved.write_text(path.stem)
    doc = json.loads(path.read_text())
    better = doc | {"exam": EVIDENCE | {"research": [3000, 900.0, 3000.0]}}
    path.write_text(json.dumps(better))  # the approval does not cover other evidence
    assert _judge(tmp_path, approve=False)["waiting_for_review"] == 1
    path.write_text(json.dumps(doc))
    got = _judge(tmp_path, approve=False)
    assert got["judged"] == 1 and got["waiting_for_review"] == 0


def test_a_long_run_leaves_the_rest_for_the_next(tmp_path, sealed, monkeypatch):
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    monkeypatch.setattr(exam, "BUDGET", -1)
    assert _judge(tmp_path)["judged"] == 0
    monkeypatch.setattr(exam, "BUDGET", 60)
    assert _judge(tmp_path)["judged"] == 1


def test_the_commands_judge_and_print_counts_only(tmp_path, sealed, monkeypatch):
    for name, folder in (("INBOX", "inbox"), ("STATE", "state")):
        monkeypatch.setenv(f"ALGUA_JUDGE_{name}", str(tmp_path / folder))
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "approved.txt").write_text(next((tmp_path / "inbox").glob("*")).stem)
    for command in ("judge", "exam-summary"):
        got = CliRunner().invoke(app, ["funnel", command])
        assert got.exit_code == 0 and json.loads(got.stdout)["judged"] == 1
        assert "demo" not in got.stdout and "net_r" not in got.stdout


def test_a_judge_fault_spends_no_exam_and_stops_nobody(tmp_path, sealed, monkeypatch):
    inbox = tmp_path / "inbox"
    exam.submit(inbox, "faulty", IDEA + "#", EVIDENCE | {"markets": ["CL"]}, True)
    exam.submit(inbox, "demo", IDEA, EVIDENCE, True)
    real = s.Scorer.score

    def score(self, rule, params, markets, *window, **kwargs):
        if "CL" in markets:
            raise KeyError("sealed price 123")
        return real(self, rule, params, markets, *window, **kwargs)

    monkeypatch.setattr(s.Scorer, "score", score)
    with pytest.raises(RuntimeError, match="1 submissions not judged.*KeyError") as caught:
        _judge(tmp_path)
    assert "123" not in str(caught.value)
    summary = json.loads((tmp_path / "state" / "summary.json").read_text())
    assert summary["judged"] == 1 and summary["error"] == 0
    monkeypatch.setattr(s.Scorer, "score", real)
    assert _judge(tmp_path)["judged"] == 2


def test_the_pooled_rule_still_gives_its_old_verdicts():
    edge, flat = np.array([1.0, -0.5] * 250), np.array([0.5, -0.5] * 250)
    strong = [3000, 300.0, 3000.0]  # t 5.5 before the sealed window
    assert exam.verdict(strong, edge, 29, POOLED)["verdict"] == "inconclusive"
    assert exam.verdict(strong, edge, 30, POOLED)["verdict"] == "pass"
    assert exam.verdict(strong, flat, 30, POOLED)["verdict"] == "fail"
    assert exam.verdict([3000, 10.0, 3000.0], edge, 30, POOLED)["verdict"] == "fail"
    # The pooled t to the digit, as main gave it (c9861c38) before rules had names.
    got = exam.verdict(strong, edge, 30, POOLED)
    assert got["rule"] == POOLED and got["combined_t"] == pytest.approx(7.441467928930, abs=1e-12)


@pytest.mark.parametrize("bar", SEALED_BARS)
def test_the_sealed_rule_reads_the_sealed_sessions_alone(bar):
    rule = sealed_rule(bar)
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 1, 500)
    noise -= noise.mean()
    at = noise + (bar + 0.01) / 500**0.5 * noise.std(ddof=1)  # t just over the bar
    under = noise + (bar - 0.01) / 500**0.5 * noise.std(ddof=1)
    for research in ([3000, 300.0, 3000.0], [3000, -300.0, 3000.0]):  # research decides nothing
        assert exam.verdict(research, at, 30, rule)["verdict"] == "pass"
        assert exam.verdict(research, under, 30, rule)["verdict"] == "fail"
    assert exam.verdict([3000, 300.0, 3000.0], at, 29, rule)["verdict"] == "inconclusive"
    assert exam.verdict([3000, 300.0, 3000.0], np.zeros(500), 30, rule)["verdict"] == "fail"


def test_luck_the_pooled_rule_passes_fails_the_sealed_rule():
    """A research t of about 3.2 and a sealed window with next to no edge: the old defect."""
    research = [3640, 3640 * 0.053, 3640 * (1 + 0.053**2)]
    sealed = np.array([0.51, -0.5] * 250)  # net +2.5 R, sealed t 0.22
    assert scoring.sealed_t(sealed) == pytest.approx(0.2212, abs=1e-4)
    assert exam.verdict(research, sealed, 30, POOLED)["verdict"] == "pass"
    for bar in SEALED_BARS:
        assert exam.verdict(research, sealed, 30, sealed_rule(bar))["verdict"] == "fail"


def test_every_verdict_names_its_rule(tmp_path, sealed):
    assert exam.RULE == sealed_rule(1.65)  # the owner's choice, 2026-12-19
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    got = _judge(tmp_path)
    row = json.loads((tmp_path / "state" / "verdicts.jsonl").read_text())
    assert row["rule"] == exam.RULE and got["rule"] == exam.RULE
    assert sum(got["by_rule"][exam.RULE].values()) == 1


def test_thirty_trades_must_be_on_separate_days(tmp_path, sealed, monkeypatch):
    seen = []
    monkeypatch.setattr(exam, "verdict",
                        lambda r, x, n, rule=exam.RULE: seen.append(n) or {"verdict": "fail"})
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    _judge(tmp_path)
    got = s.Scorer(sealed).score(exam.load_rule(IDEA).rule, {"stop": 30}, ("GC", "HG"),
                                 exam.SEALED, exam.END, restate=False)
    days = {got.days[col] for col, _, fill in got.fills if fill.entry_minute is not None}
    assert seen == [len(days)] and got.trades.sum() > len(days)


def test_judge_scores_once_and_publishes_counts_only(tmp_path, sealed):
    state = tmp_path / "state"
    state.mkdir()
    old = {"id": "before", "sha": "a" * 64, "judge": "holdout-v2", "verdict": "fail"}
    (state / "verdicts.jsonl").write_text(json.dumps(old) + "\n")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / ("b" * 64 + ".json")).write_text(json.dumps({"id": "old_style", "sha": "b" * 64}))
    exam.submit(inbox, "demo", IDEA, EVIDENCE, True)
    first = _judge(tmp_path)
    assert (first["judged"], first["fail"]) == (2, 2)  # the old one and a coin flip
    assert first["unreadable_submissions"] == 0
    assert _judge(tmp_path) == first  # nothing is judged twice, old submissions are left alone
    assert set(json.loads((state / "summary.json").read_text())) == {
        "judge", "rule", "judged", "pass", "fail", "inconclusive", "error", "by_rule",
        "unreadable_submissions", "waiting_for_review", "forward"}
    assert first["by_rule"]["earlier judge"]["fail"] == 1
    (state / "verdicts.jsonl").chmod(0o600)
    assert (state / "owner.json").stat().st_mode & 0o077 == 0
    assert [r["id"] for r in json.loads((state / "owner.json").read_text())] == ["before", "demo"]


def test_judge_uses_actual_costs(sealed):
    cheap = replace(sealed, bars={k: np.array(b) // 4 for k, b in sealed.bars.items()})
    scorer = s.Scorer(cheap)

    def rule(day, p):
        return [Trade(1020, 1, 30, 60, m) for m in day.markets]

    window = (exam.SEALED, exam.END)
    actual = scorer.score(rule, {}, ("SP",), *window, restate=False)
    research = scorer.score(rule, {}, ("SP",), *window)
    filled = actual.trades[0] > 0
    assert filled.any() and (actual.daily[0, filled] < research.daily[0, filled]).all()


def test_copper_ending_early_leaves_the_group_running(tmp_path, sealed, monkeypatch):
    contract = sealed.contract["HG"].copy()
    contract[[i for i, d in enumerate(sealed.days) if d >= exam.SEALED]] = 0
    short = replace(sealed, contract=sealed.contract | {"HG": contract})
    monkeypatch.setattr(exam.Panel, "load", classmethod(lambda cls, path, end: short))
    seen = []
    real = exam.verdict
    monkeypatch.setattr(exam, "verdict",
                        lambda r, x, n, rule=exam.RULE: seen.append((x, n)) or real(r, x, n, rule))
    monkeypatch.setattr(exam, "ENDS", {"HG": exam.SEALED})
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    assert _judge(tmp_path)["error"] == 0
    assert seen[0][1] > 0 and np.abs(seen[0][0]).sum() > 0


def test_a_panel_that_stops_early_spends_no_exam(tmp_path, sealed, monkeypatch):
    short = replace(sealed, through=sealed.days[-1])
    monkeypatch.setattr(exam.Panel, "load", classmethod(lambda cls, path, end: short))
    exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True)
    with pytest.raises(ValueError, match="must run from"):
        _judge(tmp_path)
    assert (tmp_path / "state" / "verdicts.jsonl").read_text() == ""


def test_a_bad_mailbox_file_blocks_nobody(tmp_path, sealed):
    inbox = tmp_path / "inbox"
    exam.submit(inbox, "demo", IDEA, EVIDENCE, True)
    good = json.loads(next(inbox.glob("*.json")).read_text())
    (inbox / "0.json").write_text("{not json")
    assert not exam.submit(inbox, "demo", IDEA + "#", EVIDENCE, True)["submitted"]
    (inbox / "1.json").write_text("[]")
    (inbox / "2.json").write_text(json.dumps(good | {"source": "altered"}))
    (inbox / "3.json").write_text(json.dumps(good | {"id": ["demo"]}))
    (inbox / "4.json").write_text("{" + '"a":{' * 100_000)
    huge = good | {"exam": EVIDENCE | {"research": [10**400, 1.0, 1.0]}}
    (inbox / "5.json").write_text(json.dumps(huge))
    (inbox / "6.json").mkdir()
    (inbox / "7.json").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "approved.txt").write_text(exam.ticket(good))
    got = _judge(tmp_path, approve=False)
    assert got["judged"] == 1 and got["unreadable_submissions"] == 8 and got["error"] == 0


def test_verdicts_are_counted_by_the_rule_that_gave_them():
    rows = [{"verdict": "fail", "judge": "holdout-v2"}, {"verdict": "pass", "judge": "funnel-1"},
            {"verdict": "fail", "judge": "funnel-2", "rule": sealed_rule(2.0)}]
    got = scoring.tally(rows, lambda r: POOLED if r["judge"].startswith("funnel") else "earlier")
    assert got == {"earlier": {"pass": 0, "fail": 1, "inconclusive": 0, "error": 0},
                   POOLED: {"pass": 1, "fail": 0, "inconclusive": 0, "error": 0},
                   sealed_rule(2.0): {"pass": 0, "fail": 1, "inconclusive": 0, "error": 0}}

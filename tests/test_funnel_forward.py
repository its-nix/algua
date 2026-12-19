"""Tagged ideas (spec 2026-12-19, option A): the ledger's tag, and the judge's forward window."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.funnel import exam, flow, forward, panel, steps, tag
from algua.funnel import score as s
from algua.funnel.ledger import Ledger
from algua.funnel.pitches import source
from algua.funnel.themes import THEMES
from algua.scoring.exam import MIN_DAYS, RULES, forward_rule, sealed_rule
from tests.test_funnel_exam import EVIDENCE, IDEA, _judge
from tests.test_funnel_flow import IDEA as FLOW_IDEA

CT = ZoneInfo("America/Chicago")
NEVER = "def rule(day, p):\n    return []\n"
LOADS: list[date] = []  # the ends the judge loaded its panel to, in the latest test


def _until(p, end):
    """The panel as ``Panel.load(path, end)`` gives it: the sessions before ``end``."""
    n = sum(d < end for d in p.days)
    return replace(p, days=p.days[:n], bars={k: v[:n] for k, v in p.bars.items()},
                   contract={k: v[:n] for k, v in p.contract.items()}, through=min(end, p.through))


@pytest.fixture
def ahead(monkeypatch):
    """An invented panel that runs on past the sealed exam's end: forward sessions to judge."""
    got = panel.synthetic(600, exam.FIRST)
    monkeypatch.setattr(exam, "END", got.days[400])
    monkeypatch.setattr(forward, "OWNED", got.through)
    LOADS.clear()

    def load(cls, path, end):
        LOADS.append(end)
        return _until(got, end)

    monkeypatch.setattr(exam.Panel, "load", classmethod(load))
    return got


def _frozen(day, hour=10):
    """The ledger's freeze time, at ``hour`` on the Chicago clock."""
    return datetime.combine(day, time(hour), CT).astimezone(UTC).isoformat(timespec="seconds")


def _submit(tmp_path, frozen, name="demo", code=IDEA):
    return exam.submit(tmp_path / "inbox", name, code, EVIDENCE, True, hold={"frozen": frozen})


def _traded(p, first):
    """The sessions from ``first`` on with a filled trade of ``IDEA``."""
    got = s.Scorer(p).score(exam.load_rule(IDEA).rule, EVIDENCE["params"], EVIDENCE["markets"],
                            first, p.through, restate=False)
    return [d for d, n in zip(got.days, got.trades.sum(axis=0), strict=True) if n > 0]


def _rows(tmp_path):
    text = (tmp_path / "state" / "verdicts.jsonl").read_text()
    return [json.loads(x) for x in text.splitlines()]


# --- the tag ----------------------------------------------------------------------------------

def test_an_owner_row_marked_blind_is_blind_and_any_other_is_tagged():
    def row(said):
        return {"pitch": "buy gold at eight", "from": said}

    assert source(row("blind")) == source(row(" blind ")) == "blind"
    assert source(row("")) == source(row("someone said")) == source({"pitch": "x"}) == "owner"
    themes = [*THEMES, "owner", "blind", "a theme added later"]
    assert [t for t in themes if tag.tagged(t)] == ["reading", "owner", "a theme added later"]


@pytest.fixture
def through(tmp_path, monkeypatch):
    """A flow in which every decision is yes, so that an idea reaches the judge's mailbox."""
    monkeypatch.setattr(steps, "first_test", lambda score: {"passed": True})
    monkeypatch.setattr(steps, "screen", lambda *a, **k: {"passed": True, "t": 3.0, "checks": {}})
    monkeypatch.setattr(flow.Flow, "_research", lambda *a: ([300, 30.0, 300.0], 1.0, set()))
    scorer = s.Scorer(panel.synthetic(160, date(2018, 9, 3)))
    return flow.Flow(scorer, Ledger(tmp_path / "ledger.db"))


def _sent(run, name, inbox):
    run.screen(name)
    got = run.submit(name, inbox)
    return json.loads((inbox / f"{got['ticket']}.json").read_text())


def test_the_ledgers_tag_wins_over_a_later_sheet(through, tmp_path):
    inbox = tmp_path / "inbox"
    through.test("from_reading", FLOW_IDEA, theme="reading")
    through.test("from_reading", FLOW_IDEA, theme="forced")  # the sheet was edited since
    through.test("from_forced", FLOW_IDEA + "# two\n", theme="forced")
    through.test("from_forced", FLOW_IDEA + "# two\n", theme="owner")
    assert through.ledger.origin("from_reading")["tagged"] is True
    assert through.ledger.origin("from_forced")["theme"] == "forced"
    assert through.ledger.origin("from_forced")["tagged"] is False
    held = _sent(through, "from_reading", inbox)
    assert held["forward"] == {"frozen": through.ledger.origin("from_reading")["frozen"]}
    assert "forward" not in _sent(through, "from_forced", inbox)


def test_an_idea_frozen_before_tags_were_kept_is_tagged(through, tmp_path):
    through.test("before_tags", FLOW_IDEA)  # by hand: no theme said
    assert through.ledger.origin("before_tags")["tagged"] is True
    db = through.ledger._open()
    with db:
        db.execute("delete from origins")
    db.close()
    assert through.ledger.origin("before_tags")["tagged"] is True and through.ledger.origin(
        "before_tags")["theme"] is None


def test_the_test_command_records_the_theme(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(tmp_path / "ledger.db"))
    synthetic = panel.synthetic(160, date(2018, 9, 3))
    monkeypatch.setattr(panel.Panel, "load", classmethod(lambda cls, path: synthetic))
    (tmp_path / "gold_gap.py").write_text(FLOW_IDEA)
    got = CliRunner().invoke(app, ["funnel", "test", str(tmp_path / "gold_gap.py"), "--from",
                                   "failures"])
    assert got.exit_code == 0, got.stdout
    assert Ledger(tmp_path / "ledger.db").origin("gold_gap")["theme"] == "failures"


# --- the forward window -----------------------------------------------------------------------

def test_a_forward_session_opens_after_the_freeze():
    day = date(2026, 12, 17)  # a Thursday
    assert forward.first(_frozen(day, 10)) == day + timedelta(days=1)
    assert forward.first(_frozen(day, 17)) == day + timedelta(days=2)  # Friday's opened at 17:00
    assert forward.first(_frozen(day, 16)) == day + timedelta(days=1)


def test_a_backdated_freeze_never_opens_the_sealed_years(tmp_path, ahead, monkeypatch):
    doc = {"forward": {"frozen": _frozen(exam.SEALED)}}  # research claims a freeze in the exam
    assert forward.window(doc, exam.END)[0] == exam.END
    traded = _traded(ahead, exam.END)
    _submit(tmp_path, _frozen(exam.SEALED))
    monkeypatch.setattr(forward, "OWNED", traded[MIN_DAYS - 1] + timedelta(days=1))
    (row,) = (_judge(tmp_path), *_rows(tmp_path))[1:]
    assert row["days"] == MIN_DAYS  # counted from the sealed end on, never inside the years


def test_no_forward_session_is_owned_yet():
    assert forward.OWNED == exam.END  # every market but NQ ends there until the first top-up


def test_thirty_traded_forward_sessions_judge_and_twenty_nine_wait(tmp_path, ahead, monkeypatch):
    freeze = ahead.days[430]
    traded = _traded(ahead, freeze + timedelta(days=1))
    assert len(traded) > 2 * MIN_DAYS
    _submit(tmp_path, _frozen(freeze))
    monkeypatch.setattr(forward, "OWNED", traded[MIN_DAYS - 1])
    got = _judge(tmp_path)
    assert got["judged"] == 0 and got["forward"]["waiting"] == 1
    assert (tmp_path / "state" / "verdicts.jsonl").read_text() == ""
    owner = json.loads((tmp_path / "state" / "owner.json").read_text())
    assert [r["verdict"] for r in owner] == ["waiting"]
    monkeypatch.setattr(forward, "OWNED", traded[MIN_DAYS - 1] + timedelta(days=1))
    got = _judge(tmp_path)
    (row,) = _rows(tmp_path)
    assert got["judged"] == 1 and row["days"] == MIN_DAYS and row["rule"] == forward.RULE
    assert row["verdict"] in ("pass", "fail") and got["forward"]["waiting"] == 0


def test_a_session_on_the_freeze_date_is_not_counted(tmp_path, ahead, monkeypatch):
    freeze = _traded(ahead, ahead.days[430])[0]  # it trades on the day its code froze
    after = _traded(ahead, freeze + timedelta(days=1))
    _submit(tmp_path, _frozen(freeze))
    monkeypatch.setattr(forward, "OWNED", after[MIN_DAYS - 2] + timedelta(days=1))
    assert _judge(tmp_path)["judged"] == 0  # 29 after it: the freeze date would make 30


def test_a_judged_idea_is_never_judged_again_on_later_data(tmp_path, ahead, monkeypatch):
    freeze = ahead.days[430]
    traded = _traded(ahead, freeze + timedelta(days=1))
    _submit(tmp_path, _frozen(freeze))
    monkeypatch.setattr(forward, "OWNED", traded[MIN_DAYS - 1] + timedelta(days=1))
    _judge(tmp_path)
    first = _rows(tmp_path)
    monkeypatch.setattr(forward, "OWNED", ahead.through)  # the next top-up
    assert _judge(tmp_path)["judged"] == 1 and _rows(tmp_path) == first


def test_a_year_without_thirty_sessions_retires_the_idea(tmp_path, ahead, monkeypatch):
    assert forward.HOLD == timedelta(days=365)
    freeze = ahead.days[430]
    start = freeze + timedelta(days=1)
    _submit(tmp_path, _frozen(freeze), "never", NEVER)
    _submit(tmp_path, _frozen(freeze), "every_day", IDEA)  # trades often, but after its year
    monkeypatch.setattr(forward, "HOLD", timedelta(days=30))
    monkeypatch.setattr(forward, "OWNED", start + timedelta(days=29))
    got = _judge(tmp_path)
    assert got["judged"] == 0 and got["forward"]["waiting"] == 2
    monkeypatch.setattr(forward, "OWNED", ahead.through)
    got = _judge(tmp_path)
    rows = {r["id"]: r for r in _rows(tmp_path)}
    assert {r["verdict"] for r in rows.values()} == {"inconclusive"} and got["judged"] == 2
    assert rows["never"]["days"] == 0 and 0 < rows["every_day"]["days"] < MIN_DAYS
    assert all(r["rule"] == forward.RULE for r in rows.values())


def test_no_forward_data_yet_waits_without_a_panel(tmp_path, ahead):
    _submit(tmp_path, _frozen(ahead.through))  # frozen after the last owned day
    got = _judge(tmp_path)
    assert got["judged"] == 0 and got["forward"]["waiting"] == 1
    assert forward.OWNED not in LOADS


def test_blind_ideas_still_get_the_sealed_exam_exactly_as_before(tmp_path, ahead):
    exam.submit(tmp_path / "inbox", "blind", IDEA, EVIDENCE, True)
    doc = json.loads(next((tmp_path / "inbox").glob("*.json")).read_text())
    assert "forward" not in doc and exam.ticket(doc) == next((tmp_path / "inbox").glob("*")).stem
    got = _judge(tmp_path)
    assert LOADS == [exam.END]  # no tagged idea: the forward panel is never read
    (row,) = _rows(tmp_path)
    sealed = s.Scorer(_until(ahead, exam.END)).score(
        exam.load_rule(IDEA).rule, EVIDENCE["params"], EVIDENCE["markets"], exam.SEALED, exam.END,
        restate=False)
    want = exam.verdict(EVIDENCE["research"], sealed.total(),
                        int((sealed.trades.sum(axis=0) > 0).sum()))
    assert {k: v for k, v in row.items() if k in want} == want and row["rule"] == exam.RULE
    assert got["by_rule"][exam.RULE] == dict.fromkeys(("pass", "fail", "inconclusive", "error"),
                                                      0) | {want["verdict"]: 1}


def test_a_short_forward_panel_spends_nothing_and_stops_no_blind_exam(tmp_path, ahead,
                                                                      monkeypatch):
    exam.submit(tmp_path / "inbox", "blind", IDEA, EVIDENCE, True)
    _submit(tmp_path, _frozen(ahead.days[430]), "held", IDEA + "# held\n")
    monkeypatch.setattr(forward, "OWNED", ahead.through + timedelta(days=40))  # not built yet
    with pytest.raises(RuntimeError, match="1 submissions not judged.*ValueError"):
        _judge(tmp_path)
    assert [r["id"] for r in _rows(tmp_path)] == ["blind"]
    monkeypatch.setattr(forward, "OWNED", ahead.through)
    assert _judge(tmp_path)["judged"] == 2


def test_forward_passes_are_shown_next_to_luck(tmp_path, ahead):
    _submit(tmp_path, _frozen(ahead.days[430]))
    got = _judge(tmp_path)["forward"]
    (row,) = _rows(tmp_path)
    assert got == {"rule": "forward-t1.65", "judged": 1, "pass": int(row["verdict"] == "pass"),
                   "expected_by_luck": 0.05, "inconclusive": 0, "error": 0, "waiting": 0}
    assert json.loads((tmp_path / "state" / "summary.json").read_text())["forward"] == got


def test_the_forward_rule_is_the_sealed_arithmetic_under_its_own_name():
    assert forward.RULE == forward_rule(1.65) == "forward-t1.65" and forward.RULE in RULES
    daily = np.random.default_rng(3).normal(0.1, 1, 200)
    assert RULES[forward.RULE]((1, 0.0, 1.0), daily) == RULES[sealed_rule(1.65)]((1, 0.0, 1.0),
                                                                                  daily)


@pytest.mark.parametrize("wrong", [{}, {"frozen": "yesterday"}, {"frozen": "2026-12-19T10:00:00"},
                                   {"frozen": 1}, {"frozen": "2026-12-19T10:00:00+00:00", "x": 1},
                                   "2026-12-19T10:00:00+00:00"])
def test_a_forward_hold_the_judge_could_not_place_is_refused(tmp_path, ahead, wrong):
    with pytest.raises(ValueError, match="frozen"):
        exam.submit(tmp_path / "inbox", "demo", IDEA, EVIDENCE, True, hold=wrong)
    _submit(tmp_path, _frozen(ahead.days[430]))
    path = next((tmp_path / "inbox").glob("*.json"))
    path.write_text(json.dumps(json.loads(path.read_text()) | {"forward": wrong}))
    assert _judge(tmp_path)["unreadable_submissions"] == 1


def test_the_review_covers_the_forward_hold(tmp_path, ahead):
    _submit(tmp_path, _frozen(ahead.days[430]))
    path = next((tmp_path / "inbox").glob("*.json"))
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "approved.txt").write_text(path.stem)
    doc = json.loads(path.read_text())
    path.write_text(json.dumps({k: v for k, v in doc.items() if k != "forward"}))  # to the sealed
    got = _judge(tmp_path, approve=False)
    assert got["judged"] == 0 and got["waiting_for_review"] == 1


def test_the_judges_panel_is_built_through_the_last_owned_day(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_FUNNEL_PANEL", str(tmp_path / "judge-panel"))
    seen = []
    monkeypatch.setattr(panel, "build", lambda *a, **k: seen.append((a, k)) or {"sessions": 0})
    got = CliRunner().invoke(app, ["funnel", "build-panel", "--raw-dir", str(tmp_path),
                                   "--for-judge"])
    assert got.exit_code == 0, got.stdout
    assert seen == [((tmp_path, tmp_path / "judge-panel", forward.OWNED, exam.FIRST),
                     {"judge": True})]


def test_building_past_the_sealed_end_changes_no_earlier_session():
    """Each session takes its own busiest contract and earlier closes only, so the sealed exam's
    sessions are the same whether the judge's panel was built through ``exam.END`` or further."""
    rng = np.random.default_rng(5)
    days = [date(2026, 11, 2) + timedelta(days=i) for i in range(40)]
    rows = [{"session": d, "instrument_id": inst, "slot": slot, "open": p, "high": p + 1,
             "low": p - 1, "close": p, "volume": int(rng.integers(1, 9))}
            for d in days for inst in (11, 12) for slot in range(0, panel.MINUTES, 97)
            if rng.random() < 0.8 for p in [int(rng.integers(100, 200))]]
    bars = panel.pd.DataFrame(rows)
    full = panel._fill(days, panel._busiest(bars))
    cut = days[:25]
    early = panel._fill(cut, panel._busiest(bars[bars["session"].isin(cut)]))
    assert (full[0][:25] == early[0]).all() and (full[1][:25] == early[1]).all()

"""The single trial ledger: one count across every research system (AGENTS.md rule 4)."""

import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.trials import ledger

HEADER = "date,kind,source,id,trials,evidence\n"


@pytest.fixture(autouse=True)
def _no_real_machine_ledgers(tmp_path, monkeypatch):
    """Point the machine ledgers away from this machine's real ones."""
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path / "ideas"))
    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path / "lab"))
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(tmp_path / "funnel.db"))


def _files(tmp_path: Path, body: str, ids: tuple[str, ...] = ("a", "b")) -> tuple[Path, Path]:
    csv, lab = tmp_path / "ledger.csv", tmp_path / "lab.txt"
    csv.write_text(HEADER + body)
    lab.write_text("\n".join(ids) + "\n")
    return csv, lab


def test_the_recorded_ledger_parses_and_adds_up():
    out = ledger.count()
    assert out["stale"] == []
    lab_rows = [r for r in ledger.rows() if r.kind == "snapshot" and r.source == "lab"]
    assert out["by_source"]["lab"] == len(ledger.lab_variants()) == lab_rows[-1].trials >= 323
    assert out["total"] == sum(out["by_source"].values()) >= 15_381
    studies = [r for r in ledger.rows() if r.kind == "study"]
    assert all(r.evidence.startswith("docs/research/") for r in studies)
    root = Path(ledger.__file__).resolve().parents[2]
    for r in studies:
        assert (root / r.evidence.split(",")[0].split(":")[0]).exists(), r.id


def test_the_latest_snapshot_counts_and_studies_add(tmp_path):
    csv, lab = _files(tmp_path, "2026-12-01,snapshot,futures_ideas,x,10,old\n"
                                "2026-12-05,snapshot,futures_ideas,x,25,new\n"
                                "2026-12-06,study,studies,t1,3,doc\n"
                                "2026-12-07,study,studies,t2,1,doc\n")
    out = ledger.count(path=csv, lab_path=lab)
    assert out["by_source"] == {"futures_ideas": 25, "lab": 2, "studies": 4}
    assert out["total"] == 31


def test_a_machine_ledger_ahead_of_the_file_counts_and_is_flagged(tmp_path):
    csv, lab = _files(tmp_path, "2026-12-05,snapshot,futures_ideas,x,25,new\n")
    behind = ledger.count({"futures_ideas": 20}, ["a"], path=csv, lab_path=lab)
    assert behind["total"] == 27 and behind["stale"] == []  # the count never falls
    ahead = ledger.count({"futures_ideas": 30}, ["a", "c"], path=csv, lab_path=lab)
    assert ahead["by_source"] == {"futures_ideas": 30, "lab": 3, "studies": 0}
    assert ahead["stale"] == ["futures_ideas", "lab"] and ahead["lab_unrecorded"] == ["c"]
    assert behind["behind"] == ["futures_ideas"] and ahead["behind"] == []


@pytest.mark.parametrize("body, message", [
    ("2026-12-05,guess,futures_ideas,x,2,doc\n", "kind"),
    ("2026-12-05,snapshot,studies,x,2,doc\n", "source must be"),
    ("2026-12-05,study,futures_ideas,x,2,doc\n", "source must be"),
    ("2026-12-05,snapshot,futures_ideas,x,30,doc\n2026-12-06,snapshot,futures_ideas,x,29,doc\n",
     "no lower"),
    ("2026-12-06,snapshot,futures_ideas,x,30,doc\n2026-12-05,snapshot,futures_ideas,x,31,doc\n",
     "later"),
    ("2026-12-05,study,studies,t,0,doc\n", "at least one trial"),
    ("2026-12-05,study,studies,t,1, \n", "evidence"),
    ("2026-12-05,study,studies,t,1,doc\n2026-12-06,study,studies,t,1,doc\n", "counted once"),
    ("2026-12-05,snapshot,lab,l,3,doc\n", "lab snapshot says 3"),
    ("2026-12-05,study,studies,t,1,doc\n", None),
    ("2026-12-05,study,studies\n", "line 2"),
    ("12/05/2026,study,studies,t,1,doc\n", "line 2"),
    ("2026-12-05,study,studies,t,1\n", "line 2: needs exactly"),
    ("2026-12-05,study,studies,t,1,doc, with a comma\n", "line 2: needs exactly"),
])
def test_a_malformed_ledger_is_refused(tmp_path, body, message):
    csv, lab = _files(tmp_path, body)
    if message is None:  # the well-formed control
        assert ledger.count(path=csv, lab_path=lab)["total"] == 3
        return
    with pytest.raises(ValueError, match=message):
        ledger.count(path=csv, lab_path=lab)


def _ideas_db(path: Path, settings: int) -> None:
    from algua.futures import idea_ledger

    path.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path / "ledger.db")
    for table in idea_ledger.OLD_TRIALS:
        con.execute(f"create table {table} (variant text)")
    con.execute(f"create table {idea_ledger.TRIALS} (variant text, settings int)")
    con.execute(f"insert into {idea_ledger.TRIALS} values ('v', ?)", (settings,))
    con.commit()


def test_the_lab_judges_at_the_single_ledger_count(tmp_path, monkeypatch):
    from algua.lab import runner

    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path / "ideas"))
    con = sqlite3.connect(tmp_path / "lab.db")
    con.execute("create table trials (variant text)")
    base = ledger.count()["total"]
    known = sorted(ledger.lab_variants())[0]
    con.executemany("insert into trials values (?)", [(known,), ("new-variant",)])
    assert runner.global_trials(con) == base + 1
    # a futures ledger here that is ahead of the file raises the lab's bar too
    recorded = ledger.count()["by_source"]["futures_ideas"]
    _ideas_db(tmp_path / "ideas", recorded)  # recorded + 88 prior: 88 ahead
    assert runner.global_trials(con) == base + 1 + 88


def test_report_and_judge_use_the_single_count(tmp_path, monkeypatch):
    from algua.lab import runner

    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path / "lab"))
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(tmp_path / "funnel.db"))
    monkeypatch.setattr(runner, "trial_basis", lambda con: {"total": 123_456})
    out = runner.report()
    assert out["total_trials"] == 123_456 and out["lab_trials"] == 0
    seen = {}

    def decide(res, total):
        seen["total"] = total
        return "rejected", ["x"]

    con = runner._db()
    con.execute("insert into trials (variant, result) values (?, ?)",
                (runner._variant(runner._code_hash(m := next(iter(runner.discover().values()))),
                                 m.META["params"]), json.dumps({"checks": {}})))
    con.commit()
    monkeypatch.setattr(runner.ev, "decide", decide)
    with pytest.raises(ValueError, match="only an unchanged survivor"):
        runner.judge(m.META["id"])
    assert seen["total"] == 123_456


def _lab_db(path: Path, variants: list[str]) -> None:
    path.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path / "ledger.db")
    con.execute("create table trials (variant text)")
    con.executemany("insert into trials values (?)", [(v,) for v in variants])
    con.commit()


def test_count_command_reads_machine_ledgers_without_creating_them(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path / "lab"))
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(tmp_path / "funnel.db"))
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path / "ideas"))
    run = CliRunner().invoke(app, ["trials", "count"])
    assert run.exit_code == 0, run.output
    out = json.loads(run.output)
    assert out["machine_ledgers_read"] == {}
    assert set(out["machine_ledgers_absent"]) == {"funnel", "futures_ideas", "lab"}
    assert not (tmp_path / "ideas").exists() and not (tmp_path / "lab").exists()
    run = CliRunner().invoke(app, ["trials", "count", "--require", "futures_ideas"])
    assert run.exit_code == 1 and json.loads(run.output)["code"] == "ledger_not_read"
    _ideas_db(tmp_path / "ideas", 200)  # a second, smaller copy (e.g. a Mac idea-run)
    run = CliRunner().invoke(app, ["trials", "count", "--require", "futures_ideas"])
    assert run.exit_code == 1 and json.loads(run.output)["code"] == "ledger_behind"
    (tmp_path / "ideas" / "ledger.db").unlink()
    run = CliRunner().invoke(app, ["trials", "count", "--require", "lab"])
    assert run.exit_code == 1 and json.loads(run.output)["code"] == "ledger_not_read"
    run = CliRunner().invoke(app, ["trials", "count", "--require", "nope"])
    assert run.exit_code != 0 and json.loads(run.output)["code"] == "invalid_input"

    _lab_db(tmp_path / "lab", [sorted(ledger.lab_variants())[0], "unrecorded"])
    run = CliRunner().invoke(app, ["trials", "count"])
    out = json.loads(run.output)
    assert run.exit_code == 1 and out["code"] == "ledger_stale" and out["stale"] == ["lab"]
    assert out["total"] == ledger.count()["total"] + 1


def test_a_busy_futures_ledger_is_retryable_and_a_wrong_file_is_not(tmp_path, monkeypatch):
    from algua.futures import idea_ledger

    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path / "ideas"))
    monkeypatch.setattr(idea_ledger, "BUSY_TIMEOUT_S", 0.05)
    _ideas_db(tmp_path / "ideas", 5)
    assert idea_ledger.live_count()[0] == 5 + 88
    writer = sqlite3.connect(tmp_path / "ideas" / "ledger.db")
    writer.execute("begin exclusive")
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        idea_ledger.live_count()
    writer.rollback()
    writer.close()
    (tmp_path / "ideas" / "ledger.db").unlink()
    run = CliRunner().invoke(app, ["trials", "count", "--require", "lab"])
    assert run.exit_code == 1 and json.loads(run.output)["code"] == "ledger_not_read"
    run = CliRunner().invoke(app, ["trials", "count", "--require", "nope"])
    assert run.exit_code != 0 and json.loads(run.output)["code"] == "invalid_input"
    sqlite3.connect(tmp_path / "ideas" / "ledger.db").execute("create table other (x)")
    with pytest.raises(ValueError, match="lacks the idea ledger.s tables"):
        idea_ledger.live_count()


def test_a_campaign_scores_at_the_single_count_plus_what_it_plans(tmp_path, monkeypatch):
    from algua.lab import runner

    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path / "lab"))
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(tmp_path / "funnel.db"))
    monkeypatch.setattr(runner, "trial_basis", lambda con: {"total": 50_000})
    seen = []

    class Pool:
        def __init__(self, workers):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def map(self, fn, ids, totals):
            seen.extend(totals)
            return []

    monkeypatch.setattr(runner, "ProcessPoolExecutor", Pool)
    hid, module = next(iter(runner.discover().items()))
    runner.run_campaign(only=[hid])
    planned = 1 + len(runner.ev.neighbours(module.META["params"]))
    assert seen == [50_000 + planned]

"""The single trial ledger: one count across every research system (AGENTS.md rule 4)."""

import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.trials import ledger

HEADER = "date,kind,source,id,trials,evidence\n"


def _files(tmp_path: Path, body: str, ids: tuple[str, ...] = ("a", "b")) -> tuple[Path, Path]:
    csv, lab = tmp_path / "ledger.csv", tmp_path / "lab.txt"
    csv.write_text(HEADER + body)
    lab.write_text("\n".join(ids) + "\n")
    return csv, lab


def test_the_recorded_ledger_parses_and_adds_up():
    out = ledger.count()
    assert out["stale"] == []
    assert out["by_source"]["lab"] == len(ledger.lab_variants()) == 323
    assert out["total"] == sum(out["by_source"].values()) >= 15_381
    studies = [r for r in ledger.rows() if r.kind == "study"]
    assert all(r.evidence.startswith("docs/research/") for r in studies)
    for r in studies:
        assert Path(r.evidence.split(",")[0].split(":")[0]).exists(), r.id


def test_the_latest_snapshot_counts_and_studies_add(tmp_path):
    csv, lab = _files(tmp_path, "2026-12-01,snapshot,ideas,x,10,old\n"
                                "2026-12-05,snapshot,ideas,x,25,new\n"
                                "2026-12-06,study,studies,t1,3,doc\n"
                                "2026-12-07,study,studies,t2,1,doc\n")
    out = ledger.count(path=csv, lab_path=lab)
    assert out["by_source"] == {"ideas": 25, "lab": 2, "studies": 4} and out["total"] == 31


def test_a_machine_ledger_ahead_of_the_file_counts_and_is_flagged(tmp_path):
    csv, lab = _files(tmp_path, "2026-12-05,snapshot,ideas,x,25,new\n")
    behind = ledger.count({"ideas": 20}, ["a"], path=csv, lab_path=lab)
    assert behind["total"] == 27 and behind["stale"] == []  # the count never falls
    ahead = ledger.count({"ideas": 30}, ["a", "c"], path=csv, lab_path=lab)
    assert ahead["by_source"] == {"ideas": 30, "lab": 3, "studies": 0}
    assert ahead["stale"] == ["ideas", "lab"]


@pytest.mark.parametrize("body, message", [
    ("2026-12-05,guess,ideas,x,2,doc\n", "kind"),
    ("2026-12-05,study,studies,t,0,doc\n", "at least one trial"),
    ("2026-12-05,study,studies,t,1, \n", "evidence"),
    ("2026-12-05,study,studies,t,1,doc\n2026-12-06,study,studies,t,1,doc\n", "counted once"),
    ("2026-12-05,snapshot,lab,l,3,doc\n", "lab snapshot says 3"),
])
def test_a_malformed_ledger_is_refused(tmp_path, body, message):
    csv, lab = _files(tmp_path, body)
    with pytest.raises(ValueError, match=message):
        ledger.count(path=csv, lab_path=lab)


def test_the_lab_judges_at_the_single_ledger_count(tmp_path):
    from algua.lab import runner

    con = sqlite3.connect(tmp_path / "lab.db")
    con.execute("create table trials (variant text)")
    base = ledger.total()
    known = sorted(ledger.lab_variants())[0]
    con.executemany("insert into trials values (?)", [(known,), ("new-variant",)])
    assert runner.global_trials(con) == base + 1


def _lab_db(path: Path, variants: list[str]) -> None:
    path.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path / "ledger.db")
    con.execute("create table trials (variant text)")
    con.executemany("insert into trials values (?)", [(v,) for v in variants])
    con.commit()


def test_count_command_reads_machine_ledgers_without_creating_them(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path / "lab"))
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path / "ideas"))
    run = CliRunner().invoke(app, ["trials", "count"])
    assert run.exit_code == 0, run.output
    assert json.loads(run.output)["machine_ledgers_read"] == {}
    assert not (tmp_path / "ideas").exists() and not (tmp_path / "lab").exists()

    _lab_db(tmp_path / "lab", [sorted(ledger.lab_variants())[0], "unrecorded"])
    run = CliRunner().invoke(app, ["trials", "count"])
    out = json.loads(run.output)
    assert run.exit_code == 1 and out["code"] == "ledger_stale" and out["stale"] == ["lab"]
    assert out["total"] == ledger.total() + 1

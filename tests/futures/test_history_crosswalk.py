import csv
import json
import stat
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from algua.futures import history_crosswalk as intake


def _segment(start, end, value):
    return {"d0": str(start), "d1": str(end), "s": value}


@pytest.fixture
def responses():
    front = []
    raw = {}
    # Synthetic IDs except for the two independent published facts the intake checks.
    known = {"MESU2023": "2922", "MESH2025": "42005347"}
    start = intake._START
    for i, contract in enumerate(intake._contracts()):
        key = known.get(contract.symbol, str(100 + i))
        end = min(contract.expiry + timedelta(days=1), intake._END)
        front.append(_segment(start, end, key))
        raw[key] = [
            _segment(
                max(intake._START, start - timedelta(days=20)),
                end,
                contract.symbol[:4] + contract.symbol[-1],
            )
        ]
        start = end
    return (
        dict(result={"MES.c.0": front}, partial=[], not_found=[]),
        dict(result=raw, partial=list(raw), not_found=[]),
    )


def _paths(tmp_path, responses):
    front, raw, output = [tmp_path / n for n in ("front.json", "raw.json", "out.json")]
    for path, response in zip((front, raw), responses, strict=True):
        path.write_text(json.dumps(response))
    ledger = Path(__file__).resolve().parents[2] / "docs/mes-calendar/intervals.csv"
    return front, raw, ledger, output


def test_standalone_checks_calendar_and_preserves_exact_intervals(tmp_path, responses):
    front, raw = responses
    # A change in exact raw spelling on a UTC day boundary is retained.
    original = raw["result"]["100"].pop()
    raw["result"]["100"] = [
        _segment("2019-05-06", original["d1"], "MESM19"),
        _segment(original["d0"], "2019-05-06", "MESM9"),
    ]
    paths = _paths(tmp_path, responses)
    args = [sys.executable, "-m", "algua.futures.history_crosswalk", *paths]
    result = subprocess.run(args, capture_output=True, text=True, check=True)
    summary = json.loads(result.stdout)
    assert summary["deliveries"] == 31 and summary["checked_session_intervals"] >= 225
    assert summary["segments"] == 32 and "mappings" not in summary
    output = paths[-1]
    artifact = json.loads(output.read_text())
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert artifact["mappings"][0] == dict(
        symbol="MESM2019",
        contract_month="2019-06",
        d0="2019-05-05",
        d1="2019-05-06",
        raw_symbol="MESM9",
        instrument_id="100",
    )
    for path, data in zip(paths[:2], (front, raw), strict=True):
        assert path.read_text() == json.dumps(data)
    before = output.read_bytes()
    retry = subprocess.run(args, capture_output=True, text=True)
    assert retry.returncode and not json.loads(retry.stdout)["ok"]
    assert output.read_bytes() == before


@pytest.mark.parametrize(
    "problem,message",
    [
        ("overnight gap", "UTC 2019-05-05"),
        ("wrong observed ID", "published observation"),
        ("extra front", "overlapping resolver"),
        ("front disagreement", "calendar-front ID conflicts"),
        ("unanchored", "calendar-front/raw overlap"),
        ("overlapping IDs", "overlapping instrument identities"),
        ("reused ID", "conflicting identities"),
        ("missing ID", "must match"),
        ("missing delivery", "missing resolver evidence"),
        ("not found", "not_found"),
        ("invalid partial", "partial"),
        ("empty interval", "invalid resolver interval"),
    ],
)
def test_rejects_incomplete_or_ambiguous_inputs(tmp_path, responses, problem, message):
    front, raw = responses
    spans = front["result"]["MES.c.0"]
    by_id = raw["result"]
    first = by_id["100"][0]
    if problem == "overnight gap":
        first["d0"] = "2019-05-06"
    elif problem == "wrong observed ID":
        key = "2922"
        next(s for s in spans if s["s"] == key)["s"] = "9999"
        by_id["9999"] = by_id.pop(key)
        raw["partial"].remove(key)
    elif problem == "extra front":
        spans.append(spans[0])
    elif problem == "front disagreement":
        # Both IDs are individually anchored and the raw intervals do not overlap.
        spans[0]["d0"] = "2019-05-08"
        spans.append(_segment("2019-05-05", "2019-05-08", "9999"))
        first["d0"] = "2019-05-07"
        by_id["9999"] = [_segment("2019-05-05", "2019-05-07", "MESM9")]
    elif problem == "unanchored":
        first.update(d0="2026-03-11", d1="2026-03-12")
    elif problem == "overlapping IDs":
        spans[0]["d0"] = "2019-05-06"
        spans.append(_segment("2019-05-05", "2019-05-06", "9999"))
        by_id["9999"] = [first]
    elif problem == "reused ID":
        by_id["100"].append(_segment(first["d1"], "2019-07-01", "MESU9"))
    elif problem == "missing ID":
        del by_id["100"]
        raw["partial"].remove("100")
    elif problem == "missing delivery":
        spans.pop(0)
        del by_id["100"]
        raw["partial"].remove("100")
    elif problem == "not found":
        raw["not_found"] = ["100"]
    elif problem == "invalid partial":
        front["partial"] = ["MES"]
    else:
        first["d1"] = first["d0"]
    paths = _paths(tmp_path, responses)
    with pytest.raises(ValueError, match=message):
        intake.intake_crosswalk(*paths)
    assert not paths[-1].exists()


def test_only_required_utc_dates_must_resolve(tmp_path, responses):
    front, raw, ledger, output = _paths(tmp_path, responses)
    # Close at UTC midnight, with an unmapped day immediately after the close.
    with ledger.open() as stream:
        rows = list(csv.DictReader(stream))
    schedule = tmp_path / "sessions.csv"
    schedule.write_text(
        "trade_date,opens_at,closes_at\n2019-05-06,2019-05-06T22:00Z,2019-05-07T00:00Z\n"
        + "".join(
            f"{r['trade_date']},{r['opens_at']},{r['closes_at']}\n"
            for r in rows
            if r["trade_date"] != "2019-05-06"
        )
    )
    segments = responses[1]["result"]["100"]
    segments[0]["d0"] = "2019-05-08"
    segments.append(_segment("2019-05-06", "2019-05-07", "MESM9"))
    raw.write_text(json.dumps(responses[1]))
    assert intake.intake_crosswalk(front, raw, schedule, output)["deliveries"] == 31


def test_roll_session_uses_incoming_raw_before_front_changes(tmp_path, responses):
    front, raw, ledger, output = _paths(tmp_path, responses)
    # March 16 selects June even though March is still the calendar front.
    june_id = next(k for k, v in responses[1]["result"].items() if v[0]["s"] == "MESM6")
    responses[1]["result"][june_id][0]["d0"] = "2026-03-16"
    raw.write_text(json.dumps(responses[1]))
    schedule = tmp_path / "sessions.csv"
    with ledger.open() as stream:
        rows = list(csv.DictReader(stream))
    schedule.write_text(
        "trade_date,opens_at,closes_at\n"
        + "".join(
            f"{r['trade_date']},{r['opens_at']},{r['closes_at']}\n"
            for r in rows
            if r["trade_date"] != "2026-03-16"
        )
        + "2026-03-16,2026-03-15T17:00-05:00,2026-03-16T16:00-05:00\n"
    )
    with pytest.raises(ValueError, match="MESM2026 on UTC 2026-03-15"):
        intake.intake_crosswalk(front, raw, schedule, output)


def test_data_command(tmp_path, responses):
    from typer.testing import CliRunner

    from algua.cli.main import app

    front, raw, ledger, output = _paths(tmp_path, responses)
    result = CliRunner().invoke(
        app,
        [
            "data",
            "intake-mes-crosswalk",
            "--front",
            str(front),
            "--raw",
            str(raw),
            "--sessions",
            str(ledger),
            "--output",
            str(output),
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["deliveries"] == 31


def test_prepare_manifest_and_quote_scope(tmp_path, responses, monkeypatch):
    from typer.testing import CliRunner

    from algua.cli.main import app
    from algua.futures import history_quote

    original = responses[1]["result"]["100"].pop()
    responses[1]["result"]["100"] = [
        _segment(original["d0"], "2019-05-06", "MESM9"),
        _segment("2019-05-06", original["d1"], "MESM19"),
    ]
    front, raw, fixture, crosswalk = _paths(tmp_path, responses)
    ledger = tmp_path / "ledger.csv"
    ledger.write_bytes(fixture.read_bytes())

    pin = intake.intake_crosswalk(front, raw, ledger, crosswalk)["crosswalk_sha256"]
    output = tmp_path / "quote.csv"
    runner = CliRunner()
    args = [
        "data",
        "prepare-mes-quote-manifest",
        "--crosswalk",
        str(crosswalk),
        "--crosswalk-sha256",
        pin,
        "--sessions",
        str(ledger),
        "--output",
        str(output),
    ]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.stdout
    summary = json.loads(result.stdout)
    assert summary["coverage"] == "supplied_intervals_only"
    assert summary["quote_intervals"] == summary["session_intervals"] + 1
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    with output.open() as stream:
        rows = list(csv.DictReader(stream))
    assert [(r["opens_at"], r["closes_at"], r["raw_symbol"]) for r in rows[:3]] == [
        ("2019-05-05T22:00:00+00:00", "2019-05-06T00:00:00+00:00", "MESM9"),
        ("2019-05-06T00:00:00+00:00", "2019-05-06T20:15:00+00:00", "MESM19"),
        ("2019-05-06T20:30:00+00:00", "2019-05-06T21:00:00+00:00", "MESM19"),
    ]
    assert [r["symbol"] for r in rows if r["trade_date"] == "2026-03-16"] == ["MESM2026"]
    assert runner.invoke(app, args).exit_code != 0
    monkeypatch.setenv("DATABENTO_API_KEY", "synthetic")
    monkeypatch.setattr(history_quote, "_metadata", lambda *_: 1)
    quoted = runner.invoke(app, ["data", "quote-mes-history", "--sessions", str(output)])
    assert quoted.exit_code == 0, quoted.stdout
    estimate = json.loads(quoted.stdout)
    assert estimate["coverage"] == summary["coverage"]
    assert estimate["frozen_window_estimated_usd"] is None
    assert estimate["estimated_usd"] == str(len(rows))

    output.write_text(output.read_text().replace("supplied_intervals_only", "full_frozen_window"))
    failed = runner.invoke(app, ["data", "quote-mes-history", "--sessions", str(output)])
    assert failed.exit_code and "unsupported quote coverage" in json.loads(failed.stdout)["error"]

    output.unlink()
    for path, error in [(ledger, "session ledger differs"), (crosswalk, "crosswalk differs")]:
        before = path.read_bytes()
        path.write_bytes(before + b"\n")
        failed = runner.invoke(app, args)
        assert failed.exit_code and error in json.loads(failed.stdout)["error"]
        assert not output.exists()
        path.write_bytes(before)


def test_dated_unrelated_id_reuse_and_vendor_boundary(tmp_path, responses):
    front, raw = responses
    front["result"]["MES.c.0"][0]["d0"] = "2019-05-03"
    history = raw["result"]["100"]
    history[0]["d0"] = "2019-05-03"
    history.append(_segment(history[0]["d1"], "2019-08-01", "OTHER"))
    paths = _paths(tmp_path, responses)
    assert intake.intake_crosswalk(*paths)["deliveries"] == 31
    front["result"]["MES.c.0"][0]["d1"] = "2019-07-01"
    front["result"]["MES.c.0"][1]["d0"] = "2019-07-01"
    paths = _paths(tmp_path, responses)
    with pytest.raises(ValueError, match="conflicting identities"):
        intake.intake_crosswalk(*paths)

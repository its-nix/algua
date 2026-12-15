"""Reproduction of past tests on the shared layer.

The comparison logic runs everywhere. The real reproduction needs the owned Databento files, which
never enter the repo: set ALGUA_RAW_DIR to their root and run with ``-m ""``.
"""

import os
from pathlib import Path

import pytest

from algua.studies.reproduce import STUDIES, check, compare


def test_compare_lists_only_numbers_outside_their_recorded_precision():
    result = {"results": {"train": {"t": -0.6994, "legs": 325}}}
    expected = [(("results", "train", "t"), -0.699, 0.0005),
                (("results", "train", "legs"), 324, 0.0)]
    assert compare(result, expected) == [
        {"value": "results/train/legs", "recorded": 324, "now": 325}]


def test_every_study_records_what_it_checks():
    assert set(STUDIES) == {"intraday_momentum", "auction_cycle", "release_days",
                            "opening_range", "daily_panel", "trend"}
    assert all(expected for _, expected in STUDIES.values())


@pytest.mark.slow
@pytest.mark.skipif(not os.environ.get("ALGUA_RAW_DIR"), reason="needs the owned Databento files")
def test_past_tests_reproduce_on_the_shared_layer(tmp_path):
    out = check(Path(os.environ["ALGUA_RAW_DIR"]), tmp_path)
    assert out["reproduces"], out


def test_compare_reads_list_items_and_reports_a_missing_one():
    result = {"r": {"near": [0.5, 0.25]}}
    assert compare(result, [(("r", "near", "1"), 0.25, 0.0)]) == []
    assert compare(result, [(("r", "near", "2"), 0.25, 0.0)])[0]["now"] is None


def test_every_trend_gate_lists_all_eight_checks():
    gates = [p for p, _, _ in STUDIES["trend"][1] if "checks" in p]
    assert len(gates) == 16 and len({p[-1] for p in gates}) == 8


def test_a_nan_result_never_counts_as_reproduced():
    moved = compare({"t": float("nan")}, [(("t",), 1.0, 0.0005)])
    assert len(moved) == 1


def test_a_failing_or_broken_study_fails_the_check_and_the_command(monkeypatch, tmp_path, capsys):
    import json

    from algua.cli.main import main
    from algua.studies import reproduce

    def moved(raw, cache):
        return {"results": {"t": 2.0}, "data": {}}

    def broken(raw, cache):
        raise FileNotFoundError("no ZN exports")

    monkeypatch.setattr(reproduce, "STUDIES", {
        "moved": (moved, [(("results", "t"), 1.0, 0.0005)]),
        "broken": (broken, [(("results", "t"), 1.0, 0.0005)])})
    out = reproduce.check(tmp_path)
    assert not out["reproduces"]
    assert out["studies"]["broken"]["error"] == "FileNotFoundError: no ZN exports"
    assert out["studies"]["moved"]["moved"][0]["now"] == 2.0
    with pytest.raises(SystemExit) as exit_info:
        main(["study", "reproduce", "--raw-dir", str(tmp_path)])
    assert exit_info.value.code == 1
    assert json.loads(capsys.readouterr().out)["code"] == "not_reproduced"

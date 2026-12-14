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
                            "opening_range", "daily_panel"}
    assert all(expected for _, expected in STUDIES.values())


@pytest.mark.slow
@pytest.mark.skipif(not os.environ.get("ALGUA_RAW_DIR"), reason="needs the owned Databento files")
def test_past_tests_reproduce_on_the_shared_layer(tmp_path):
    out = check(Path(os.environ["ALGUA_RAW_DIR"]), tmp_path)
    assert out["reproduces"], out


def test_a_nan_result_never_counts_as_reproduced():
    moved = compare({"t": float("nan")}, [(("t",), 1.0, 0.0005)])
    assert len(moved) == 1

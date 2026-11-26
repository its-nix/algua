from datetime import date, datetime
from statistics import median

import pytest

from algua.futures.continuation import deletion, placebo_passes, similarity


def test_control_placebo_detects_systematic_advantage():
    assert placebo_passes([0, 0, 0])
    assert not placebo_passes([125, 125, 125])
    assert not placebo_passes([])


def test_similarity_includes_inverted_and_undefined_signals():
    assert similarity([1, 0, -1], [-1, 0, 1]) == pytest.approx(-1)
    assert similarity([0, 0], [1, -1]) is None


def test_deletion_counts_calendar_quarters_and_chronological_blocks():
    days = [date(2024, month, 1) for month in range(1, 13)]
    assert deletion(dict.fromkeys(days, 10)) == "pass"
    assert deletion(dict(zip(days, [200] + [-1] * 11, strict=True))) == "fail"
    assert deletion({days[0]: 10}) == "insufficient"


def test_frozen_rows_replay_and_daily_stop(tmp_path):
    from algua.futures.continuation import CT, Policy, evaluate, neighbours, wire
    from scripts.examples.futures_continuation import DAYS, SPLIT, fixture

    fixtures = [fixture(tmp_path, d) for d in DAYS]
    rows = evaluate(fixtures, SPLIT)
    assert wire(rows) == wire(evaluate(fixtures[::-1], SPLIT))
    base, stopped = [
        next(row for row in rows if row["recipe"]["policy"] == vars(p))
        for p in (Policy(), Policy(loss_limit_cents=2500))
    ]
    assert len({row["row_id"] for row in rows}) == 2 + len(neighbours(Policy())) + 8
    assert stopped["similarity_to_base"]["correlation"] is not None
    assert any(
        len(stopped["sessions"][d]["attempts"]) < len(v["attempts"])
        for d, v in base["sessions"].items()
    )
    for label in ("train", "validation"):
        report = stopped["partitions"][label]
        assert len(report["neighbours"]) == 8
        totals = [
            row["partitions"][label]["net_cents"]
            for row in rows
            if row["row_id"] in report["neighbours"]
        ]
        assert report["plateau"] == (
            sum(value > 0 for value in totals) >= 7 and median(totals) >= report["net_cents"] / 2
        )
    for result in stopped["sessions"].values():
        net = 0
        for attempt in result["attempts"]:
            assert net > -2500
            net += attempt["net_cents"]
            actual = datetime.fromisoformat(attempt["decision"]).astimezone(CT)
            control = datetime.fromisoformat(attempt["control_decision"]).astimezone(CT)
            assert actual.time() == control.time()
            assert actual.date() != control.date()
            assert SPLIT.partition(actual.date()) == SPLIT.partition(control.date())
        assert net == result["net_cents"]
        assert result["information_units"] == int(result["fills"] > 0)


def test_partition_rejection_and_biased_control(tmp_path, monkeypatch):
    from dataclasses import replace

    from algua.futures import continuation as h4
    from scripts.examples.futures_continuation import DAYS, SPLIT, fixture

    f = fixture(tmp_path, DAYS[0])
    with pytest.raises(ValueError, match="research-only"):
        fixture(tmp_path, SPLIT.sealed_start)
    meta = {**f.snapshot.metadata.source_metadata, "partition": "sealed"}
    snap = replace(f.snapshot, metadata=replace(f.snapshot.metadata, source_metadata=meta))
    with pytest.raises(ValueError, match="research partitions"):
        h4.inspect_fixture(replace(f, snapshot=snap), SPLIT)
    assert h4.placebo(f.bars, h4.Policy())
    correct = h4.matched_replay

    def biased(*args):
        episode = correct(*args)
        # Artificially award the control one better exit tick in each direction.
        shift = 1 if episode.proposal.side == "long" else -1
        return replace(episode, exit=replace(episode.exit, ticks=episode.exit.ticks + shift))

    monkeypatch.setattr(h4, "matched_replay", biased)
    assert not h4.placebo(f.bars, h4.Policy())


@pytest.mark.parametrize("changed", ["continuation.py", "continuation_statistics.py"])
def test_split_recipe_identity_tracks_both_sources(tmp_path, changed):
    from pathlib import Path

    from algua.futures import continuation
    from algua.futures.continuation_identity import recipe_sha256

    source = Path(continuation.__file__)
    for name in ("continuation.py", "continuation_statistics.py"):
        (tmp_path / name).write_bytes(source.with_name(name).read_bytes())
    recipe = tmp_path / source.name
    original = recipe_sha256(recipe)
    assert original == "1e6404da7ae17d6747cb36743d146689495dbeead37c15cdd15afccaba8e7bf8"
    with (tmp_path / changed).open("ab") as stream:
        stream.write(b"\n")
    assert recipe_sha256(recipe) != original

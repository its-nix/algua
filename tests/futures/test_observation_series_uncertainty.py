from dataclasses import replace
from datetime import timedelta

from algua.futures import observation_record
from tests.futures.test_observation_series import save_window, series


def variant(folder, row, record, index, changed_batch, name):
    batches = (*record.batches[:index], changed_batch, *record.batches[index + 1 :])
    observation_record.save(folder / name, batches, record.original_policy)
    return row | {"capture": name}


def missing_primary(batch):
    primary, peer = batch.members
    return replace(batch, members=(replace(primary, complete=False, stdout=None), peer))


def test_decisive_missing_reply_preserves_fills_but_leaves_later_admission_unknown(tmp_path):
    prior = save_window(tmp_path, 6, "loss", gap=16)
    later = save_window(tmp_path, 9, "loss", gap=16)
    known = series(tmp_path, [prior, later])
    first, second = known["sessions"]
    assert first["attempts"][2]["outcome"] == "flat"
    admitted = second["attempts"][0]
    assert admitted["member"] == "primary" and admitted["outcome"] == "stop"

    record = observation_record.load(tmp_path / prior["capture"])
    batch = record.batches[2]
    partial = variant(tmp_path, prior, record, 2, missing_primary(batch), "partial")
    uncertain = series(tmp_path, [partial, later])
    before, after = uncertain["sessions"]
    attempt = after["attempts"][0]
    assert attempt["outcome"] == "unknown"
    assert uncertain["first_unresolved_decision"] == {
        "close": batch.bar.end.isoformat(),
        "reason": "missing_proposal",
    }
    assert before["attempts"][:2] == first["attempts"][:2]
    assert before["attempts"][2]["outcome"] == "unknown"
    assert after["observation_complete"] and not after["desk_complete"]
    assert attempt["staged_episode"] is None and attempt["member"] is None
    assert after["modeled_member_episodes"][0]["episode"] == admitted["staged_episode"]
    assert after["modeled_member_episodes"][0]["desk"] == "unknown"
    assert not uncertain["fills_complete"] and uncertain["executable_desk_net_cents"] is None
    confirmed = series(tmp_path, [prior])["fills"]
    assert len(confirmed) == 2
    assert uncertain["fills"] == confirmed


def test_cutoff_missing_reply_keeps_later_desk_admission_and_score_certain(tmp_path):
    prior = save_window(tmp_path, 6, "idle")
    later = save_window(tmp_path, 9, "loss", gap=16)
    known = series(tmp_path, [prior, later])
    record = observation_record.load(tmp_path / prior["capture"])
    index = next(i for i, b in enumerate(record.batches) if b.bar.end == b.bar.session.entry_cutoff)
    partial = variant(
        tmp_path, prior, record, index, missing_primary(record.batches[index]), "cutoff"
    )
    report = series(tmp_path, [partial, later])
    first, second = report["sessions"]

    assert report["executable_desk_net_cents"] == known["executable_desk_net_cents"]
    assert not first["observation_complete"] and first["desk_complete"]
    assert first["attempts"][index]["outcome"] == "entry_cutoff"
    assert report["first_unresolved_decision"] is None
    assert report["desk_complete"] and report["fills_complete"]
    assert second == known["sessions"][1]
    assert second["attempts"][0]["staged_episode"]
    assert report["fills"] == known["fills"]


def test_member_availability_changes_series_identity_with_identical_allocation_inputs(tmp_path):
    prior = save_window(tmp_path, 6, "idle")
    later = save_window(tmp_path, 9, "expiry")
    record = observation_record.load(tmp_path / later["capture"])
    batch = record.batches[0]
    primary, peer = batch.members
    # Hold collection time fixed so only the primary reply timestamp differs.
    end = batch.bar.end + timedelta(seconds=2)
    early = replace(batch, members=(primary, replace(peer, available_at=end)), available_at=end)
    late = replace(early, members=(replace(primary, available_at=end), early.members[1]))
    reports = [
        series(tmp_path, [prior, variant(tmp_path, later, record, 0, changed, name)])
        for changed, name in [(early, "early"), (late, "late")]
    ]
    a, b = reports
    assert a["sessions"][1]["capture_sha256"] != b["sessions"][1]["capture_sha256"]
    assert a["replay_input_sha256"] == b["replay_input_sha256"]
    assert a["report_input_sha256"] != b["report_input_sha256"]

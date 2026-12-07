import json
from dataclasses import replace
from datetime import date

import pytest

from algua.futures import observation_record, observation_series, observation_smoke, offline_desk
from algua.futures.market import MES_TICK_SIZE, fixture_schedule
from algua.futures.member_observation import Batch, MemberReply, worker_request
from algua.futures.offline_smoke import fixture_bar
from algua.futures.synthetic_worker import fixture_reply
from tests.futures.test_observation_record import command


def save_window(folder, day, scenario, *, gap=400):
    session = fixture_schedule().on(date(2026, 3, day))
    batches = []
    start = observation_record.first_start(session)
    while start < session.entry_expiry:
        i = len(batches)
        bar = fixture_bar(session, start)
        if i == 1 and scenario in ("loss", "peak"):
            bar = replace(bar, low=23999 * MES_TICK_SIZE)
            if scenario == "peak":
                bar = replace(bar, high=25178 * MES_TICK_SIZE, close=25178 * MES_TICK_SIZE)
        if i == 2 and scenario in ("loss", "peak"):
            price = (24000 - (gap if scenario == "loss" else 16)) * MES_TICK_SIZE
            bar = replace(bar, open=price, low=price)
        members = []
        for member, cap in offline_desk.MEMBERS:
            request = worker_request(member, cap, bar)
            obj = fixture_reply(**json.loads(request))
            if i or member != "primary" or scenario == "idle":
                obj = {k: obj[k] for k in ("version", "episode", "contract")}
                obj["side"] = "flat"
            elif scenario == "peak":
                obj["target_ticks"] = 26000
            members.append(MemberReply(member, request, json.dumps(obj).encode(), bar.end, True))
        batches.append(Batch(bar, tuple(members), bar.end))
        start = bar.end
    path = folder / f"day-{day}"
    observation_record.save(path, tuple(batches), observation_record.scoring_policy())
    return {"trade_date": session.trade_date.isoformat(), "capture": path.name}


def series(folder, rows, *, success=True):
    manifest = folder / "schedule.json"
    manifest.write_text(json.dumps(rows))
    return command("synthetic-replay-series", manifest, success=success)


def test_saved_series_books_losses_once_and_carries_pilot_across_idle_window(tmp_path):
    rows = [
        save_window(tmp_path, 6, "loss"),
        save_window(tmp_path, 9, "idle"),
        save_window(tmp_path, 13, "loss", gap=100),
        save_window(tmp_path, 16, "expiry"),
    ]
    report = series(tmp_path, rows)
    assert series(tmp_path, rows) == report
    assert report["complete"] and report["coverage"] == "declared_nine_minute_fixture_windows"
    assert not report["evidence_admitted"] and report["broker_sends"] == 0
    sessions = report["sessions"]
    assert [s["trade_date"] for s in sessions] == [row["trade_date"] for row in rows]
    assert [s["observed_minutes"] for s in sessions] == [9] * 4
    assert [s["scheduled_desk_overhead_cents"] for s in sessions] == [750] * 4
    assert [s["executable_desk_net_cents"] for s in sessions] == [-50995, -750, -13495, -750]
    assert report["scheduled_desk_overhead_cents"] == 3000
    assert report["executable_desk_net_cents"] == -65990
    assert sessions[1]["complete"] and sessions[1]["modeled_member_episodes"] == []
    assert sessions[0]["attempts"][2]["outcome"] == "account_limit"
    firsts = [s["attempts"][0] for s in sessions]
    assert [a["outcome"] for a in firsts] == ["stop", "flat", "stop", "account_limit"]
    assert (
        command("synthetic-replay", tmp_path / rows[-1]["capture"])["minutes"][0]["replay"]
        == "expired"
    )
    staged = [a["staged_episode"] for s in sessions for a in s["attempts"] if a["staged_episode"]]
    assert staged == [firsts[0]["staged_episode"], firsts[2]["staged_episode"]]
    assert len(set(staged)) == 2
    assert [f["execution"] for f in report["fills"]] == [
        f"{episode}/{role}" for episode in staged for role in ("P", "S")
    ]
    assert [f["sequence"] for f in report["fills"]] == [1, 2, 3, 4]


def test_peak_gap_below_limit_survives_next_sessions_overhead(tmp_path):
    rows = [save_window(tmp_path, 6, "peak"), save_window(tmp_path, 9, "idle")]
    first, second = series(tmp_path, rows)["sessions"]
    assert first["desk_before_overhead_cents"] == -2245
    assert first["attempts"][2]["outcome"] == "flat"
    assert second["attempts"][0]["outcome"] == "flat"
    assert second["executable_desk_net_cents"] == -750

    # A new order still has to survive its own projected loss against the carried peak.
    entry = save_window(tmp_path, 13, "expiry")
    assert (
        series(tmp_path, [*rows, entry])["sessions"][-1]["attempts"][0]["outcome"]
        == "stage_blocked"
    )
    assert series(tmp_path, [entry])["sessions"][0]["attempts"][0]["outcome"] == "expired"


def test_trading_loss_below_daily_limit_preserves_flat_decisions(tmp_path):
    report = series(tmp_path, [save_window(tmp_path, 6, "loss", gap=313)])
    (session,) = report["sessions"]
    assert session["desk_before_overhead_cents"] == -39370
    assert session["executable_desk_net_cents"] == -40120
    assert session["attempts"][2]["outcome"] == "flat"


def test_series_requires_matching_unique_chronological_captures(tmp_path):
    first = save_window(tmp_path, 6, "idle")
    second = save_window(tmp_path, 9, "idle")
    for rows, reason in [
        ([], "strictly increasing"),
        ([second, first], "strictly increasing"),
        ([first, first], "strictly increasing"),
        ([first, second | {"capture": first["capture"]}], "capture trade date"),
        ([first, second | {"capture": "absent"}], "missing capture for 2026-03-09"),
    ]:
        error = series(tmp_path, rows, success=False)
        assert reason in error["error"] and "sessions" not in error

    path = tmp_path / second["capture"]
    record = observation_record.load(path)
    path.unlink()
    policy = observation_record.scoring_policy().model_copy(update={"scheduled_overhead_cents": 0})
    observation_record.save(path, record.batches, policy)
    assert "scoring policy differs" in series(tmp_path, [first, second], success=False)["error"]
    path.write_bytes(record.encoded[:-1])
    assert "damaged or incompatible" in series(tmp_path, [first, second], success=False)["error"]


def test_partial_member_observation_has_unknown_window_and_series_score(tmp_path):
    row = save_window(tmp_path, 6, "idle")
    record = observation_record.load(tmp_path / row["capture"])
    first, *rest = record.batches
    partial = replace(first.members[0], complete=False, stdout=None)
    batches = (replace(first, members=(partial, first.members[1])), *rest)
    observation_record.save(tmp_path / "partial", batches, observation_record.scoring_policy())
    report = series(tmp_path, [row | {"capture": "partial"}, save_window(tmp_path, 9, "idle")])
    incomplete, idle = report["sessions"]
    assert incomplete["signals_observed"] is None and not incomplete["complete"]
    assert idle["signals_observed"] is False and idle["complete"]
    assert report["executable_desk_net_cents"] is None and not report["complete"]
    assert report["scheduled_desk_overhead_cents"] == 1500


def test_altered_member_cap_matches_in_observation_and_both_replays(tmp_path):
    # The worker proposes a 16-tick ($20) stop. Only the primary exceeds its cap.
    members = (("primary", 1999), ("secondary", 2000))
    day = date(2026, 3, 16)
    path = tmp_path / "capture"
    observed = observation_smoke.smoke(day, path, members=members)
    single = observation_smoke.replay_capture(path, members=members)
    manifest = tmp_path / "schedule.json"
    manifest.write_text(json.dumps([{"trade_date": day.isoformat(), "capture": path.name}]))
    series_report = observation_series.replay_series(manifest, members=members)
    (session,) = series_report["sessions"]

    assert (
        observed["minutes"][0]["executor"] == single["minutes"][0]["replay"] == "invalid_proposal"
    )
    assert series_report["first_unresolved_decision"] == {
        "close": observed["minutes"][0]["close"],
        "reason": "invalid_proposal",
    }
    assert (
        single["replay_input_sha256"]
        == observed["replay_input_sha256"]
        == series_report["replay_input_sha256"]
    )
    ledger = single["accounting"]
    assert ledger == observed["accounting"]
    assert not ledger["complete"] and not session["observation_complete"]
    episodes = ledger["modeled_member_episodes"]
    assert [row["member"] for row in episodes] == ["secondary"] * 3
    assert [e["desk"] for e in episodes] == ["invalid_proposal"] * 3
    assert session["modeled_member_episodes"] == [e | {"desk": "unknown"} for e in episodes]
    assert json.loads(path.read_bytes())["inputs"]["members"] == [list(m) for m in members]
    with pytest.raises(ValueError, match="incompatible"):
        observation_smoke.replay_capture(path)

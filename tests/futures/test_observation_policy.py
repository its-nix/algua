import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from algua.contracts.canonical import canonical_json
from algua.futures import observation_accounting, observation_smoke, simulator
from algua.futures.market import MES_TICK_SIZE
from tests.futures.test_observation_record import command


@pytest.fixture(scope="module")
def capture(tmp_path_factory):
    path = tmp_path_factory.mktemp("policy") / "session"
    fixture = observation_smoke.fixture_bar

    def prices(session, start):
        bar = fixture(session, start)
        if start == session.entry_cutoff - timedelta(minutes=1):
            return replace(bar, low=23980 * MES_TICK_SIZE, high=24020 * MES_TICK_SIZE)
        return bar

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(observation_smoke, "fixture_bar", prices)
        observed = command("synthetic-observe", "--save", path)
    return path, observed


def test_bound_policy_round_trip(capture):
    path, observed = capture
    record = json.loads(path.read_bytes())
    replayed = command("synthetic-replay", path)
    assert replayed["scoring_mode"] == "original"
    assert replayed["original_policy_status"] == "matched"
    assert record["inputs"]["format"] == "synthetic-observe-v2"
    policy = record["inputs"]["scoring_policy"]
    assert replayed["original_scoring_policy"] == replayed["scoring_policy"] == policy
    assert observed["accounting"] == replayed["accounting"]
    assert replayed["accounting"]["executable_desk_net_cents"] == -2995
    assert record["sha256"] == observed["capture_sha256"] == replayed["capture_sha256"]


@pytest.mark.parametrize(
    "module,name,value,field,desk_net",
    [
        (simulator, "VERSION", "new-fixture", "simulator_version", -2995),
        (simulator, "_TICK_VALUE", Decimal("1.50"), "tick_value_usd", -3420),
        (simulator, "_FEE", Decimal("0.80"), "fee_per_fill_usd", -3035),
        (
            simulator,
            "STOP_SLIPPAGE_TICKS",
            2,
            "stop_adverse_ticks_from_worse_of_stop_or_open",
            -3120,
        ),
        (simulator, "TIMED_EXIT_SLIPPAGE_TICKS", 2, "timed_exit_adverse_ticks_from_open", -2995),
        (
            observation_accounting,
            "SCHEDULED_OVERHEAD_CENTS",
            800,
            "scheduled_overhead_cents",
            -3045,
        ),
    ],
)
def test_policy_change_requires_explicit_rescore(
    capture, tmp_path, monkeypatch, module, name, value, field, desk_net
):
    path, observed = capture
    monkeypatch.setattr(module, name, value)
    copy = tmp_path / "copy"
    refused = command("synthetic-replay", path, "--save", copy, success=False)
    assert "--diagnostic-rescore" in refused["error"] and not copy.exists()

    rescored = command("synthetic-replay", path, "--diagnostic-rescore", "--save", copy)
    assert rescored["scoring_mode"] == "diagnostic_rescore"
    assert rescored["original_policy_status"] == "mismatch"
    assert rescored["original_scoring_policy"] == observed["scoring_policy"]
    assert rescored["scoring_policy"][field] == (
        str(value) if isinstance(value, Decimal) else value
    )
    assert rescored["accounting"]["executable_desk_net_cents"] == desk_net
    assert rescored["evidence_admitted"] is False and rescored["broker_sends"] == 0
    assert copy.read_bytes() == path.read_bytes()


def test_prior_overhead_rule_with_same_amount_still_requires_rescore(capture, tmp_path):
    path, _ = capture
    inputs = json.loads(path.read_bytes())["inputs"]
    inputs["scoring_policy"]["overhead_policy"] = "once_per_scheduled_desk_session_including_idle"
    digest = hashlib.sha256(canonical_json(inputs).encode()).hexdigest()
    changed = tmp_path / "changed"
    changed.write_text(canonical_json({"sha256": digest, "inputs": inputs}))
    command("synthetic-replay", changed, success=False)
    report = command("synthetic-replay", changed, "--diagnostic-rescore")
    assert report["original_policy_status"] == "mismatch"
    assert (
        report["original_scoring_policy"]["overhead_policy"]
        == "once_per_scheduled_desk_session_including_idle"
    )
    assert (
        report["scoring_policy"]["overhead_policy"]
        == "outside_account_once_per_scheduled_session_in_desk_net_and_incubation"
    )


def test_legacy_requires_explicit_rescore_and_copy_preserves_unknown_policy(capture, tmp_path):
    path, observed = capture
    inputs = json.loads(path.read_bytes())["inputs"]
    inputs.pop("scoring_policy")
    inputs["format"] = "synthetic-observe-v1"
    digest = hashlib.sha256(canonical_json(inputs).encode()).hexdigest()
    legacy = tmp_path / "legacy"
    legacy.write_text(canonical_json({"sha256": digest, "inputs": inputs}))
    assert "unverified" in command("synthetic-replay", legacy, success=False)["error"]
    copy = tmp_path / "copy"
    replayed = command("synthetic-replay", legacy, "--diagnostic-rescore", "--save", copy)
    assert replayed["scoring_mode"] == "diagnostic_rescore"
    assert replayed["original_policy_status"] == "unverified"
    assert replayed["original_scoring_policy"] is None
    assert replayed["scoring_policy"] == observed["scoring_policy"]
    assert replayed["capture_sha256"] == digest
    assert copy.read_bytes() == legacy.read_bytes()


def test_diagnostic_rescore_still_verifies_digest_and_policy_schema(capture, tmp_path):
    path, _ = capture
    record = json.loads(path.read_bytes())
    record["inputs"]["scoring_policy"]["fee_per_fill_usd"] = "1.05"
    damaged = tmp_path / "damaged"
    damaged.write_text(canonical_json(record))
    command("synthetic-replay", damaged, "--diagnostic-rescore", success=False)
    del record["inputs"]["scoring_policy"]["fee_per_fill_usd"]
    record["sha256"] = hashlib.sha256(canonical_json(record["inputs"]).encode()).hexdigest()
    damaged.write_text(canonical_json(record))
    command("synthetic-replay", damaged, "--diagnostic-rescore", success=False)

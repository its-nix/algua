"""Offline B2 ceremony using disposable, synthetic inputs only."""

import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from algua.contracts.canonical import canonical_json
from scripts.examples.futures_desk_signing import NAMESPACE, DeskVerifier


class FakeClock:
    def time(self):
        return 99


@pytest.fixture
def ceremony(monkeypatch):
    monkeypatch.setattr("scripts.examples.futures_desk_signing.time", FakeClock())
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        signer = root / "signer"
        signer.mkdir()
        public = root / "verifier"
        public.mkdir()
        key = signer / "disposable"
        env = {**os.environ, "SSH_AUTH_SOCK": ""}
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True, env=env
        )
        anchor = public / "allowed_signers"
        anchor.write_text("b2-owner " + key.with_suffix(".pub").read_text())

        def sign(data, namespace=NAMESPACE):
            result = subprocess.run(
                ["ssh-keygen", "-Y", "sign", "-f", key, "-n", namespace],
                input=data,
                capture_output=True,
                check=True,
                env=env,
            )
            signature = public / (hashlib.sha256(result.stdout).hexdigest() + ".sig")
            signature.write_bytes(result.stdout)
            return signature

        fixture = Path(__file__).resolve().parents[2] / "scripts/examples/futures_desk_fixture.json"
        policy = json.loads(fixture.read_text())
        yield DeskVerifier(anchor), policy, sign, anchor


def test_detached_round_trip_and_replay(ceremony):
    verifier, policy, sign, _ = ceremony
    data = verifier.issue(policy, expires_at=100)
    assert data == canonical_json(json.loads(data)).encode()
    signature = sign(data)
    verifier.consume(data, signature, policy)
    with pytest.raises(ValueError, match="pending"):
        verifier.consume(data, signature, policy)


@pytest.mark.parametrize(
    "change",
    [
        "account",
        "family",
        "roll_sha256",
        "executable_sha256",
        "dependencies_sha256",
        "settings_sha256",
        "simulator_version",
        "membership",
        "priority",
        "cap",
        "limits",
        "expires_at",
        "nonce",
    ],
)
def test_detached_signature_binds_every_field(ceremony, change):
    verifier, policy, sign, _ = ceremony
    data = verifier.issue(policy, expires_at=100)
    altered = json.loads(data)
    desk = altered["desk"]
    if change == "priority":
        desk["members"].reverse()
    elif change == "cap":
        desk["members"][0]["cap_cents"] += 1
    elif change == "membership":
        desk["members"].pop()
    elif change == "limits":
        desk["limits"]["slots"] += 1
    elif change == "expires_at":
        altered[change] += 1
    elif change == "nonce":
        altered[change] = "0" * 64
    else:
        desk[change] = "0" * 64
    with pytest.raises(ValueError):
        verifier.consume(canonical_json(altered).encode(), sign(data), policy)
    with pytest.raises(ValueError, match="signature"):
        verifier.consume(data, sign(canonical_json(altered).encode()), policy)


def test_context_freshness_expiry_and_restore(ceremony, monkeypatch):
    verifier, policy, sign, anchor = ceremony
    data = verifier.issue(policy, expires_at=100)
    signature = sign(data)
    for changed in ({"account": "DEMO-B"}, {"executable_sha256": "0" * 64}):
        with pytest.raises(ValueError, match="desk"):
            verifier.consume(data, signature, policy | changed)
    with monkeypatch.context() as clock:
        clock.setattr(FakeClock, "time", lambda self: 100)
        with pytest.raises(ValueError, match="expired"):
            verifier.consume(data, signature, policy)
    restored = DeskVerifier(anchor)
    with pytest.raises(ValueError, match="pending"):
        restored.consume(data, signature, policy)
    for instance in (restored, verifier):
        fresh = instance.issue(policy, expires_at=100)
        assert fresh != data
        with pytest.raises(ValueError, match="pending"):
            instance.consume(data, signature, policy)
        instance.consume(fresh, sign(fresh), policy)


def test_wrong_namespace_or_anchor(ceremony):
    verifier, policy, sign, anchor = ceremony
    data = verifier.issue(policy, expires_at=100)
    with pytest.raises(ValueError, match="signature"):
        verifier.consume(data, sign(data, "different-ceremony"), policy)
    anchor.write_text("")
    with pytest.raises(ValueError, match="signature"):
        verifier.consume(data, sign(data), policy)


def test_canonical_phone_interop_vector(ceremony, monkeypatch):
    verifier, policy, _, _ = ceremony
    monkeypatch.setattr(
        "scripts.examples.futures_desk_signing.secrets.token_hex", lambda size: "01" * size
    )
    package = verifier.issue(policy, expires_at=100)
    assert hashlib.sha256(package).hexdigest() == (
        "04ca4a59871e01ad1237667261db47b7f8e650edb711f6c4b37344ec35e53e0c"
    )


def test_second_installation_cannot_consume_copied_packages(ceremony, tmp_path):
    original, policy, sign, anchor = ceremony
    used = original.issue(policy, expires_at=100)
    used_signature = sign(used)
    original.consume(used, used_signature, policy)
    outstanding = original.issue(policy, expires_at=100)
    outstanding_signature = sign(outstanding)

    # Provision the test public anchor independently. Only package bytes and
    # detached signatures move from the original verifier to the second one.
    second_anchor = tmp_path / "allowed_signers"
    second_anchor.write_bytes(anchor.read_bytes())
    second = DeskVerifier(second_anchor)
    for index, (package, signature) in enumerate(
        ((used, used_signature), (outstanding, outstanding_signature))
    ):
        copied = tmp_path / f"package-{index}.json"
        copied.write_bytes(package)
        detached = copied.with_suffix(".sig")
        detached.write_bytes(signature.read_bytes())
        with pytest.raises(ValueError, match="pending"):
            second.consume(copied.read_bytes(), detached, policy)

    for edit in ({"limits": policy["limits"] | {"slots": 2}}, {"members": policy["members"][:1]}):
        changed = policy | edit
        request = second.issue(changed, expires_at=100)
        with pytest.raises(ValueError, match="signature verification failed"):
            second.consume(request, outstanding_signature, changed)
        with pytest.raises(ValueError, match="signature verification failed"):
            second.consume(request, tmp_path / "missing.sig", changed)

    # A second verifier has no effect on the original outstanding request.
    original.consume(outstanding, outstanding_signature, policy)

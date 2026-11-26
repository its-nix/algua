"""Offline B2 ceremony using disposable, synthetic inputs only."""

import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from algua.futures.desk_signing import NAMESPACE, DeskVerifier


class FakeClock:
    def time(self):
        return 99


@pytest.fixture
def ceremony(monkeypatch):
    monkeypatch.setattr("algua.futures.desk_signing.time", FakeClock())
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

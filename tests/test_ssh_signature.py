"""The owner-signature primitive fails closed and accepts only an enrolled, namespace-scoped key."""

import subprocess

import pytest

from algua.primitives.ssh_signature import SignatureError, verify_signature

_NS = "algua-go-live"


def _key(tmp_path, name="id"):
    key = tmp_path / name
    subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "t", "-f", str(key)],
                   check=True, capture_output=True)
    return key, (tmp_path / f"{name}.pub").read_text().split()[:2]


def _anchor(tmp_path, pub, *, scoped=True):
    path = tmp_path / "allowed_signers"
    opt = f' namespaces="{_NS}"' if scoped else ""
    path.write_text(f"owner{opt} {pub[0]} {pub[1]}\n")
    return path


def _sign(tmp_path, key, payload, namespace=_NS):
    data = tmp_path / "payload.txt"
    data.write_text(payload)
    (tmp_path / "payload.txt.sig").unlink(missing_ok=True)
    subprocess.run(["ssh-keygen", "-Y", "sign", "-n", namespace, "-f", str(key), str(data)],
                   check=True, capture_output=True)
    return (tmp_path / "payload.txt.sig").read_bytes()


def test_enrolled_key_verifies(tmp_path):
    key, pub = _key(tmp_path)
    assert verify_signature(_anchor(tmp_path, pub), "p", _sign(tmp_path, key, "p")) == "owner"


def test_tampered_payload_and_unenrolled_key_are_rejected(tmp_path):
    key, pub = _key(tmp_path)
    other, _ = _key(tmp_path, "other")
    anchor = _anchor(tmp_path, pub)
    assert verify_signature(anchor, "changed", _sign(tmp_path, key, "p")) is None
    assert verify_signature(anchor, "p", _sign(tmp_path, other, "p")) is None


def test_wrong_namespace_is_rejected(tmp_path):
    key, pub = _key(tmp_path)
    sig = _sign(tmp_path, key, "p", namespace="other-purpose")
    assert verify_signature(_anchor(tmp_path, pub), "p", sig) is None


def test_missing_anchor_and_unscoped_line_fail_closed(tmp_path):
    _, pub = _key(tmp_path)
    with pytest.raises(SignatureError):
        verify_signature(tmp_path / "missing", "p", b"sig")
    with pytest.raises(SignatureError):
        verify_signature(_anchor(tmp_path, pub, scoped=False), "p", b"sig")


def test_live_gate_re_exports_the_same_objects():
    from algua.registry import live_gate

    assert live_gate.SignatureError is SignatureError
    assert live_gate.verify_signature is verify_signature

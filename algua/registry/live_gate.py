from __future__ import annotations

import base64
import binascii
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from algua.contracts.types import LiveAuthorization, PendingLiveAuthorization
from algua.primitives.ssh_signature import (  # noqa: F401 - re-export
    SignatureError,
    verify_signature,
)
from algua.registry.challenges import ChallengeSpec, build_payload, consume, find_pending, issue
from algua.registry.repository import StrategyReader

_SPEC = ChallengeSpec(
    table="live_challenges",
    namespace="algua-go-live",
    payload_fields=("strategy", "strategy_id", "code_hash", "config_hash", "dependency_hash"),
    column_fields=("strategy_id", "code_hash", "config_hash", "dependency_hash"),
)

# The go-live trust anchor: enrolled approver PUBLIC keys, resolved from the INSTALLED source tree
# (not CWD) so the gate always reads the installed copy. Shared by the CLI and
# the trade-time verifier so there is exactly one anchor.
ALLOWED_SIGNERS_PATH = Path(__file__).resolve().parents[2] / "approvers" / "allowed_signers"


def _now() -> datetime:
    return datetime.now(UTC)


def build_challenge(strategy: str, strategy_id: int, code_hash: str, config_hash: str,
                    dependency_hash: str | None, nonce: str, expires_at: str) -> str:
    """The exact bytes the operator signs. One definition, used to both issue and verify so the
    two can never drift. Binds the go-live to a specific strategy + full artifact identity
    (code + config + locked dependencies) + single-use nonce."""
    values = {"strategy": strategy, "strategy_id": strategy_id, "code_hash": code_hash,
              "config_hash": config_hash, "dependency_hash": dependency_hash}
    return build_payload(_SPEC, values, nonce, expires_at)


def issue_challenge(conn: sqlite3.Connection, strategy_id: int, strategy: str, code_hash: str,
                    config_hash: str, dependency_hash: str | None, *,
                    now: datetime | None = None) -> dict[str, str]:
    """Create + persist a pending go-live challenge; return {nonce, challenge, expires_at}."""
    values = {"strategy": strategy, "strategy_id": strategy_id, "code_hash": code_hash,
              "config_hash": config_hash, "dependency_hash": dependency_hash}
    return issue(conn, _SPEC, values, now=now)


def find_pending_challenge(conn: sqlite3.Connection, strategy_id: int, code_hash: str,
                           config_hash: str, dependency_hash: str | None, *,
                           now: datetime | None = None) -> sqlite3.Row | None:
    """The newest unconsumed, unexpired challenge matching the strategy + recomputed identity."""
    values = {"strategy_id": strategy_id, "code_hash": code_hash, "config_hash": config_hash,
              "dependency_hash": dependency_hash}
    return find_pending(conn, _SPEC, values, now=now)


def consume_challenge(conn: sqlite3.Connection, nonce: str, *,
                      now: datetime | None = None) -> bool:
    """Mark a challenge consumed (single-use). Returns False if already consumed/missing."""
    return consume(conn, _SPEC, nonce, now=now)


def verify_pending(conn: sqlite3.Connection, strategy: str, strategy_id: int, code_hash: str,
                   config_hash: str, dependency_hash: str | None, signature: bytes,
                   allowed_signers_path: Path, *,
                   now: datetime | None = None) -> PendingLiveAuthorization | None:
    """Find the pending challenge for this artifact and verify the signature over its exact
    payload. Returns a `PendingLiveAuthorization` carrying what to persist, or None on failure.

    Performs NO writes: the challenge consume + `live_authorizations` insert are deferred to the
    SAME transaction as the stage CAS (see `apply_transition(live_authorization=...)`), so a
    raced/failed go-live can't burn the nonce or leave an orphan authorization row (#254). The
    signature itself is verified here (a slow ssh-keygen subprocess) BEFORE that write lock, so the
    crypto check never holds a transaction open."""
    now = now or _now()
    row = find_pending_challenge(conn, strategy_id, code_hash, config_hash, dependency_hash,
                                 now=now)
    if row is None:
        return None
    payload = build_challenge(strategy, strategy_id, code_hash, config_hash, dependency_hash,
                              row["nonce"], row["expires_at"])
    principal = verify_signature(allowed_signers_path, payload, signature)
    if principal is None:
        return None
    return PendingLiveAuthorization(
        nonce=row["nonce"],
        expires_at=row["expires_at"],
        principal=principal,
        signature_b64=base64.b64encode(signature).decode(),
    )


class LiveAuthorizationError(RuntimeError):
    """The current live artifact is NOT covered by a re-verifiable human go-live signature."""


def verify_live_authorization(conn: sqlite3.Connection, repo: StrategyReader, name: str,
                              allowed_signers_path: Path, *,
                              frozen_verifier=None) -> LiveAuthorization:
    """Trade-time wall: prove the strategy's CURRENT artifact is human-authorized for live by
    re-verifying a stored signature against the CURRENT trust anchor. Trusts nothing forgeable —
    not the `stage` column, not an `approvals` row. Raises LiveAuthorizationError on any failure;
    returns the authorization row on success. The future live loop calls this before every order."""
    from algua.contracts.lifecycle import Stage
    from algua.registry.approvals import compute_artifact_hashes

    rec = repo.get(name)
    if rec.stage is not Stage.LIVE:
        raise LiveAuthorizationError(f"{name} is not live (stage={rec.stage.value})")
    deployment = getattr(repo, 'active_deployment', lambda _id: None)(rec.id)
    if deployment is not None and deployment.source_kind == 'frozen':
        if frozen_verifier is None:
            raise LiveAuthorizationError("frozen verification requires the data composition seam")
        return frozen_verifier(conn, repo, name, allowed_signers_path)
    identity = compute_artifact_hashes(name)
    # Newest authorization for this strategy + recomputed identity REGARDLESS of revocation, so a
    # revoked newest row BLOCKS even if an older unrevoked one for the same artifact exists.
    row = conn.execute(
        "SELECT * FROM live_authorizations WHERE strategy_id=? AND code_hash=? AND config_hash=? "
        "AND dependency_hash IS ? ORDER BY id DESC LIMIT 1",
        (rec.id, identity.code_hash, identity.config_hash, identity.dependency_hash),
    ).fetchone()
    if row is None:
        raise LiveAuthorizationError(
            f"no live authorization matching the current artifact of {name}")
    if row["revoked_at"] is not None:
        raise LiveAuthorizationError(f"the live authorization for the current artifact of {name} "
                                     "is revoked")
    # REBUILD the canonical payload from the RECOMPUTED identity (+ strategy + the stored
    # nonce/expires_at) and re-verify the signature over THAT — never over agent-writable stored
    # bytes. A signature validates only if the human signed this exact strategy + current identity,
    # so forged identity columns paired with a foreign signature can't pass (codex CRITICAL).
    payload = build_challenge(name, rec.id, identity.code_hash, identity.config_hash,
                              identity.dependency_hash, row["nonce"], row["expires_at"])
    try:
        principal = verify_signature(allowed_signers_path, payload,
                                     base64.b64decode(row["signature"]))
    except (SignatureError, binascii.Error) as exc:
        raise LiveAuthorizationError(
            f"could not re-verify the live authorization for {name}: {exc}") from exc
    if principal is None or principal != row["principal"]:
        raise LiveAuthorizationError(
            f"live authorization signature for {name} failed re-verification against the anchor")
    return LiveAuthorization(
        strategy_id=rec.id,
        code_hash=row["code_hash"],
        config_hash=row["config_hash"],
        dependency_hash=row["dependency_hash"],
        principal=row["principal"],
        authorized_at=row["authorized_at"],
    )


def authorization_active(conn: sqlite3.Connection, authorization: LiveAuthorization) -> bool:
    """Cheap mid-tick check: does an UNREVOKED live_authorizations row matching the (already
    re-verified) authorization's identity still exist? No ssh-keygen, no hash recompute — for the
    per-order should_halt hook so a legitimate operator revocation aborts the rest of a tick.

    ADVISORY, NOT A SECURITY BOUNDARY: it matches identity columns only and does NOT re-verify the
    signature, so it trusts that `verify_live_authorization` signature-verified the row at the START
    of THIS invocation (the real wall, run every tick before any order). It is an in-tick liveness
    check for mid-tick revocation, not protection against a forged row — that is the full
    re-verify's job. (Slice 4 may tie this to the verified row id for defense in depth.)"""
    from algua.contracts.capped_live import CappedLiveAuthorization
    if isinstance(authorization,CappedLiveAuthorization):
        from algua.registry.capped_active import active
        return active(conn,authorization)
    row = conn.execute(
        "SELECT 1 FROM live_authorizations WHERE strategy_id=? AND code_hash=? AND config_hash=? "
        "AND dependency_hash IS ? AND revoked_at IS NULL LIMIT 1",
        (authorization.strategy_id, authorization.code_hash, authorization.config_hash,
         authorization.dependency_hash),
    ).fetchone()
    return row is not None

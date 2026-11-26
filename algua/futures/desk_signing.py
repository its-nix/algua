"""Disposable B2 SSHSIG experiment. This module has no trading entry point."""

import json
import secrets
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from algua.contracts.canonical import canonical_json

NAMESPACE = "algua-futures-b2-offline-v1"
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Positive = Annotated[int, Field(gt=0)]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Member(Record):
    row_sha256: Digest
    cap_cents: Annotated[int, Field(ge=2000, le=5000)]


class Limits(Record):
    slots: Positive
    contracts: Positive
    daily_loss_cents: Positive
    peak_loss_cents: Positive
    pilot_loss_cents: Positive
    incubation_floor_cents: Positive


class Desk(Record):
    account: Annotated[str, Field(pattern=r"^(DEMO-[A-Z0-9]+|synthetic-mes-b5)$")]
    executable_sha256: Digest
    dependencies_sha256: Digest
    settings_sha256: Digest
    family: Literal["MES"]
    roll_sha256: Digest
    members: Annotated[list[Member], Field(min_length=1)]
    limits: Limits
    simulator_version: Annotated[str, Field(pattern=r"^[a-zA-Z0-9._-]+$")]

    @model_validator(mode="after")
    def unique_members(self) -> "Desk":
        if len({member.row_sha256 for member in self.members}) != len(self.members):
            raise ValueError("duplicate desk member")
        return self


class DeskVerifier:
    """One volatile outstanding request. Recreating the verifier discards it."""

    def __init__(self, public_anchor: Path):
        self._anchor = public_anchor
        self._pending: bytes | None = None
        self._lock = Lock()

    def issue(self, desk: dict[str, Any], *, expires_at: int) -> bytes:
        if type(expires_at) is not int or expires_at <= 0:
            raise ValueError("expected positive Unix expiry")
        package = {
            "format": NAMESPACE,
            "desk": Desk.model_validate(desk).model_dump(),
            "expires_at": expires_at,
            "nonce": secrets.token_hex(32),
        }
        data = canonical_json(package).encode()
        with self._lock:
            self._pending = data
        return data

    def consume(self, data: bytes, signature: Path, current_desk: dict[str, Any]) -> None:
        """Check exact issued bytes against verifier-side inputs and consume once."""

        with self._verified(data, signature, current_desk):
            pass

    @contextmanager
    def _verified(
        self, data: bytes, signature: Path, current_desk: dict[str, Any]
    ) -> Iterator[str]:
        """Clear the challenge only after the consumer commits successfully."""
        with self._lock:
            if self._pending is None or data != self._pending:
                raise ValueError("no matching pending package")
            package = json.loads(data)
            if package["desk"] != Desk.model_validate(current_desk).model_dump():
                raise ValueError("desk differs from current context")
            result = subprocess.run(
                [
                    "ssh-keygen",
                    "-Y",
                    "verify",
                    "-f",
                    self._anchor,
                    "-I",
                    "b2-owner",
                    "-n",
                    NAMESPACE,
                    "-s",
                    signature,
                ],
                input=data,
                capture_output=True,
                timeout=5,
            )
            if result.returncode:
                raise ValueError("signature verification failed")
            if time.time() >= package["expires_at"]:
                raise ValueError("expired package")
            yield package["nonce"]
            self._pending = None

"""One detached signature for one trusted, in-process synthetic fixture decision."""

import hashlib
import json
import marshal
import os
import shutil
import sys
import time
from dataclasses import asdict, dataclass
from importlib.metadata import distribution
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from algua.contracts.canonical import canonical_json
from algua.futures import account, offline_desk, simulator, synthetic_worker
from algua.futures.journal import Journal, Snapshot
from algua.futures.market import MES_TICK_SIZE, MarketSchedule, MinuteBar
from algua.futures.offline_packages import JournalVerifier


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _identity(value: Any) -> str:
    return _sha(canonical_json(value).encode())


def _dependencies(root: Path) -> str:
    verifier = shutil.which("ssh-keygen")
    if verifier is None:
        raise ValueError("missing SSH signature verifier")
    installed = {}
    for name in ("pydantic", "pydantic-core", "typer", "click"):
        dist = distribution(name)
        if not dist.files:
            raise ValueError(f"missing installed file inventory for {name}")
        installed[name] = {
            str(path): _sha(path.read_binary())
            for path in dist.files
            if path.suffix in {".py", ".so", ".pyd"}
        }
    return _identity(
        {
            "uv.lock": _sha((root / "uv.lock").read_bytes()),
            "python": sys.version,
            "interpreter": _sha(Path(sys.executable).read_bytes()),
            "ssh-keygen": _sha(Path(verifier).read_bytes()),
            "installed": installed,
        }
    )


def _inputs_digest(bar: MinuteBar, ordered: offline_desk.OrderedReplies) -> str:
    return _identity(
        [
            {
                "member": member,
                "cap_cents": cap,
                "episode": offline_desk.context(member, cap, bar).episode,
                "contract": bar.contract.symbol,
                "close_ticks": int(bar.close / MES_TICK_SIZE),
                "reply_sha256": _sha(wire),
            }
            for member, cap, wire in ordered
        ]
    )


def _expected_inputs_digest(bar: MinuteBar, members: offline_desk.MemberRoster) -> str:
    ordered = []
    for member, cap in members:
        request = offline_desk.context(member, cap, bar)
        reply = synthetic_worker.fixture_reply(
            member, request.episode, request.contract, int(bar.close / MES_TICK_SIZE)
        )
        ordered.append((member, cap, json.dumps(reply).encode()))
    return _inputs_digest(bar, tuple(ordered))


def measure(
    journal: Journal,
    bar: MinuteBar,
    schedule: MarketSchedule,
    scenario: str,
    *,
    members: offline_desk.MemberRoster,
    inputs_sha256: str | None = None,
) -> dict[str, Any]:
    """Measure the paths and configuration of the built-in trusted wire fixture."""
    if journal.db.execute("SELECT account FROM desk").fetchall() != [(journal.account,)]:
        raise ValueError("journal account changed")
    if journal.account != offline_desk.ACCOUNT or scenario != "timed_exit":
        raise ValueError("unsupported signed fixture settings")
    root = Path(__file__).resolve().parents[2]
    # Include the complete futures package plus the CLI entry and canonical encoder.
    paths = [
        *Path(__file__).parent.glob("*.py"),
        root / "algua/cli/futures_cmd.py",
        root / "algua/contracts/canonical.py",
    ]
    sources = {str(p.relative_to(root)): _sha(p.read_bytes()) for p in paths}
    worker = _identity(
        {
            "source": _sha(Path(synthetic_worker.__file__).read_bytes()),
            "loaded_code": _sha(
                marshal.dumps(synthetic_worker.fixture_reply.__code__.replace(co_filename=""))
            ),
        }
    )
    return {
        "account": journal.account,
        "family": "MES",
        "executable_sha256": _identity(sources),
        "dependencies_sha256": _dependencies(root),
        "settings_sha256": _identity(
            {
                "worker_mode": "trusted_wire_fixture",
                "inputs_sha256": inputs_sha256 or _expected_inputs_digest(bar, members),
                "scenario": scenario,
                "bar": json.loads(json.dumps(asdict(bar), default=str)),
                "max_mark_age": offline_desk.MAX_MARK_AGE,
                "margin": offline_desk.FIXTURE_MARGIN,
                "opening_equity": offline_desk.OPENING_EQUITY,
            }
        ),
        "roll_sha256": _identity(json.loads(json.dumps(asdict(schedule), default=str))),
        "simulator_version": simulator.VERSION,
        "members": [
            {"row_sha256": _identity({"member": member, "worker_sha256": worker}), "cap_cents": cap}
            for member, cap in members
        ],
        "limits": {
            "slots": 1,
            "contracts": 1,
            "daily_loss_cents": account.DAILY_LOSS,
            "peak_loss_cents": account.PEAK_LOSS,
            "pilot_loss_cents": account.PILOT_LOSS,
            "incubation_floor_cents": offline_desk.OPENING_EQUITY - account.INCUBATION_LOSS,
        },
    }


def request_signature(directory: Path, data: bytes, expiry: int) -> Path:
    """Publish complete bytes once. The external disposable signer returns package.json.sig."""
    package = directory / "package.json"
    signature = directory / "package.json.sig"
    with NamedTemporaryFile(dir=directory) as f:
        f.write(data)
        f.flush()
        os.link(f.name, package)
    while time.time() < expiry:
        if signature.is_file():
            return signature
        time.sleep(0.1)
    raise ValueError("expired waiting for disposable fixture signature")


@dataclass(frozen=True)
class VerifiedDecision:
    verifier: JournalVerifier
    package: bytes
    schedule: MarketSchedule
    scenario: str

    @property
    def digest(self) -> str:
        return _sha(self.package)

    def _check(self, journal: Journal, bar: MinuteBar, inputs_sha256: str | None = None) -> None:
        signed = json.loads(self.package)
        self.verifier.require_current(journal, self.package)
        current = measure(
            journal,
            bar,
            self.schedule,
            self.scenario,
            members=offline_desk.MEMBERS,
            inputs_sha256=inputs_sha256,
        )
        if current != signed["desk"]:
            raise ValueError("fixture differs from verified policy")
        if time.time() >= signed["expires_at"]:
            raise ValueError("expired fixture policy")

    def reserve(self, journal: Journal, bar: MinuteBar) -> None:
        self._check(journal, bar)
        journal.db.execute(
            "INSERT INTO b2_decisions(digest,bar) VALUES (?,?)",
            (self.digest, int(bar.end.timestamp())),
        )

    def verify_inputs(
        self, journal: Journal, bar: MinuteBar, ordered: offline_desk.OrderedReplies
    ) -> str:
        digest = _inputs_digest(bar, ordered)
        self._check(journal, bar, digest)
        return digest

    def finish(
        self, journal: Journal, bar: MinuteBar, episode: str | None, inputs_sha256: str
    ) -> None:
        # Called inside the leg write transaction (or the flat decision transaction).
        self._check(journal, bar, inputs_sha256)
        changed = journal.db.execute(
            "UPDATE b2_decisions SET finished=1, episode=?, inputs_sha256=? "
            "WHERE digest=? AND bar=? AND finished=0",
            (episode, inputs_sha256, self.digest, int(bar.end.timestamp())),
        ).rowcount
        if changed != 1:
            raise ValueError("signed decision already finished or missing")


def authorize(
    journal: Journal,
    verifier: JournalVerifier,
    directory: Path,
    bar: MinuteBar,
    schedule: MarketSchedule,
    empty: Snapshot,
    scenario: str,
) -> VerifiedDecision:
    journal.reconcile(empty)
    journal.consume_quiescence()
    expiry = int(time.time()) + 120
    data = verifier.issue(
        measure(journal, bar, schedule, scenario, members=offline_desk.MEMBERS), expires_at=expiry
    )
    signature = request_signature(directory, data, expiry)
    journal.reconcile(empty)
    verifier.consume(
        data, signature, measure(journal, bar, schedule, scenario, members=offline_desk.MEMBERS)
    )
    return VerifiedDecision(verifier, data, schedule, scenario)

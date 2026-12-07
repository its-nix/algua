"""Deterministic synthetic observations for the P01–P13 desk-replay cards.

Prices, contract IDs, calendar dates, callbacks and account snapshots are fixtures.
No observed IBKR event enters through this module.
"""

from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .orders import build_orders

Trace = dict[str, Any]
Event = dict[str, Any]
ONE_SECOND = timedelta(seconds=1)


class Episode:
    def __init__(self, case: str, variant: str, side: str):
        day = date(2026, 1, 14)
        close = time(15)
        expiry = date(2026, 3, 20)
        if case == "P10" and variant == "summer":
            day, expiry = date(2026, 7, 15), date(2026, 9, 18)
        elif case == "P10" and variant == "early-close":
            day, close = date(2026, 11, 27), time(12)
            expiry = date(2026, 12, 18)
        episode = f"{case}-{variant}-{side}"
        self.package = build_orders(
            episode,
            side,
            day,
            datetime.combine(day, close, ZoneInfo("America/Chicago")),
            account="paper-fixture",
            con_id=int(expiry.strftime("%Y%m%d")),
            expiry=expiry,
        )
        self.gat = self.package.release
        self.deadline = self.package.deadline
        self.now = self.gat - timedelta(minutes=10)
        self.events: list[Event] = []
        self.trace: Trace = {
            "source": "simulated",
            "case": case,
            "variant": variant,
            "side": side,
            "episode": episode,
            "gat": self.gat.isoformat(),
            "deadline": self.deadline.isoformat(),
            "intended": self.package.orders,
            "contract": self.package.contract,
            "events": self.events,
            "expected_verdict": "pass",
        }
        self.sign = 1 if side == "long" else -1
        self.position = 0
        self.entry_time: datetime | None = None
        self.sent: list[str] = []
        self.terminal: set[str] = set()
        self.snapshot()

    def event(self, kind: str, *, effective: datetime | None = None, **fields: Any) -> Event:
        if kind == "snapshot":
            fields.update(
                account=self.package.orders["P"]["account"], contract=self.package.contract
            )
        if kind == "execution" and fields["role"] in self.package.orders:
            role = fields["role"]
            order = self.package.orders[role]
            fields.update(
                order_id=order["orderId"],
                order_ref=order["orderRef"],
                perm_id=1000 + "PSLTF".index(role),
            )
        event = {
            "kind": kind,
            "arrival": self.now.isoformat(),
            "time": (effective or self.now).isoformat(),
            **fields,
        }
        self.events.append(event)
        self.now += ONE_SECOND
        return event

    def status(self, role: str, status: str, *, effective: datetime | None = None) -> None:
        self.event("status", role=role, status=status, effective=effective)
        if status in {"filled", "rejected", "cancelled"}:
            self.terminal.add(role)

    def snapshot(self, complete: bool = True) -> None:
        self.event("snapshot", position=self.position, complete=complete)

    def stage(self, roles: str = "PSLT") -> None:
        for role in "PSLT":
            self.event("intent", role=role)
        for role in roles:
            self.event("send", role=role)
            self.sent.append(role)
            if role != "T":
                self.status(role, "staged")

    def echo(self, role: str, **changes: object) -> None:
        self.event(
            "echo",
            role=role,
            fields={**self.package.orders[role], **changes},
            contract=self.package.contract,
            perm_id=1000 + "PSLTF".index(role),
        )

    def accepted(self, reject: str = "", broken: str = "") -> None:
        for role in "PSLT":
            if role != reject:
                changes: dict[str, object] = {}
                if role == "S" and broken == "stripped-parent":
                    changes["parentId"] = 0
                if role == "L" and broken == "stripped-group":
                    changes["ocaGroup"] = ""
                self.echo(role, **changes)
                self.status(role, "working" if role == "P" else "held")

    def fill(self, role: str, *, effective: datetime | None = None) -> Event:
        qty = self.sign if role == "P" else -self.sign
        self.position += qty
        return self.event(
            "execution",
            role=role,
            exec_id=f"exec-{role}",
            signed_qty=qty,
            effective=effective,
            account=self.package.orders["P"]["account"],
            contract=self.package.contract,
        )

    def confirm_fill(self, role: str, *, effective: datetime | None = None) -> None:
        if role != "external":
            self.status(role, "filled", effective=effective)
        self.event("fee", exec_id=f"exec-{role}")

    def expose(self, stop_held: bool = False, *, effective: datetime | None = None) -> None:
        # The effective timestamps coincide; the individual callbacks arrive in sequence.
        self.entry_time = effective or self.now
        self.status("S", "held" if stop_held else "working", effective=self.entry_time)
        self.status("L", "working", effective=self.entry_time)
        timer_state = "time_held" if self.entry_time < self.gat else "working"
        self.status("T", timer_state, effective=self.entry_time)
        self.fill("P", effective=self.entry_time)
        self.confirm_fill("P", effective=self.entry_time)
        if effective is None:
            self.snapshot()

    def close(self, role: str, *, effective: datetime | None = None) -> None:
        if role == "T" and self.entry_time and self.entry_time < self.gat:
            self.status("T", "working", effective=self.gat)
        self.fill(role, effective=effective)
        self.confirm_fill(role, effective=effective)

    def settle(self) -> None:
        for role in self.sent:
            if role not in self.terminal:
                self.status(role, "cancelled")
        self.snapshot()

    def incident(self, reason: str) -> None:
        self.event("block", reason=reason)
        self.event("alert", reason=reason)

    def forced(self, reason: str, *, acknowledge: bool = True, repeat: bool = False) -> None:
        self.event("close_request", reason=reason)
        self.snapshot()
        self.event("intent", role="F")
        self.event("send", role="F")
        self.sent.append("F")
        if repeat:
            self.event("close_request", reason=reason)
        if acknowledge:
            self.echo("F")
            self.status("F", "working")

    def reject(self, role: str, code: int = 201, message: str = "fixture rejection") -> None:
        self.event("fault", role=role, reason=message, code=code)
        self.incident(message)
        self.status(role, "rejected")

    def outage(self, component: str) -> None:
        self.event("down", component=component)
        self.incident(f"{component} unavailable")


def _staging(e: Episode, variant: str) -> None:
    component, phase = variant.split("-", 1)
    roles = {
        "before-P": "",
        "after-P": "P",
        "after-S": "PS",
        "after-L": "PSL",
        "before-T": "PSL",
        "after-T": "PSLT",
    }[phase]
    e.stage(roles)
    if phase == "after-T":
        e.event("unknown_send", role="T")
    e.outage(component)
    e.event("up", component=component)
    if phase == "after-T":
        e.accepted()
    e.settle()


def _races(e: Episode, variant: str) -> None:
    role, timing = variant.split("-", 1)
    if timing == "known":
        e.close(role)
        e.event("close_request", reason="strategy-flat")
        e.snapshot()
    else:
        e.forced("strategy-flat", acknowledge=timing == "working")
        if role == "T":
            e.now = e.gat
        fill_time = e.now
        e.now += ONE_SECOND
        if timing == "before-ack":
            e.echo("F")
            e.status("F", "cancelled")
        elif timing == "before-ack-rejected":
            # Group has already closed on the broker. F's admission is still in flight.
            e.reject("F", message="group no longer working")
            e.trace["expected_verdict"] = "fail"
        peer = "L" if role == "S" else "S"
        e.status(peer, "pending_cancel")
        e.incident("pending cancellation while fill unknown")
        e.close(role, effective=fill_time)
    e.settle()


def _rejection(e: Episode, variant: str) -> None:
    if variant.startswith("reject-"):
        _, role, when = variant.split("-", 2)
        e.accepted(reject=role if when == "before-fill" else "")
        if when == "exposed":
            e.expose()
            if role == "F":
                e.forced("daily-limit", acknowledge=False)
        e.reject(role)
    else:
        e.accepted()
        e.expose()
        if variant == "client-cancel":
            e.event("cancel_request", role="L", initiator="external-client")
        e.status("L", "cancelled")
        e.event("fault", role="L", reason=variant)
        e.incident(variant)
        if variant == "client-cancel":
            for role in "ST":
                e.status(role, "cancelled")
    # An exposed account with broken protection stays owned for attended handling.
    if e.position:
        e.snapshot()
    else:
        e.settle()
    e.trace["expected_verdict"] = "fail"


def _ambiguous(e: Episode, variant: str) -> None:
    component = variant.removesuffix("-round-trip") if variant != "missing-history" else "gateway"
    if variant == "no-fill":
        e.event("unknown_send", role="T")
        e.outage("gateway")
        e.event("up", component="gateway")
        e.accepted()
        e.settle()
        return
    e.accepted()
    e.expose()
    e.forced("owner-close", acknowledge=False)
    e.event("unknown_send", role="F")
    e.outage(component)
    fill_time = e.now
    e.now += timedelta(minutes=1)
    e.event("up", component=component)
    e.event("snapshot", position=0, complete=False)
    if variant == "missing-history":
        e.event("history_gap", reason="missing completed orders, executions and fees")
        e.event("snapshot", position=0, complete=False)
        e.trace["expected_verdict"] = "inconclusive"
        return
    e.echo("F")
    # Replay of a working callback precedes a delayed duplicate execution and fee.
    e.status("F", "working")
    e.status("F", "working")
    fill = e.fill("S", effective=fill_time)
    e.event(
        "execution",
        role="S",
        exec_id=fill["exec_id"],
        signed_qty=-e.sign,
        effective=fill_time,
        account=fill["account"],
        contract=fill["contract"],
    )
    e.confirm_fill("S")
    e.event("status", role="S", status="working", effective=fill_time - ONE_SECOND)
    e.settle()


def _exercise(e: Episode, case: str, variant: str) -> None:
    if case == "P01":
        _staging(e, variant)
        return
    e.stage()
    if case == "P07":
        _rejection(e, variant)
        return
    if case == "P08":
        _ambiguous(e, variant)
        return
    if case == "P13":
        if variant.startswith("unsupported"):
            role, code, message = (
                ("T", 338, "Good After Time orders are disabled on this exchange")
                if variant == "unsupported-gat"
                else ("L", 10325, "OCA group not supported")
            )
            e.accepted(reject=role)
            e.reject(role, code, message)
        else:
            e.accepted(broken=variant)
            if variant == "stop-held":
                e.expose(stop_held=True)
            e.incident(variant)
        if e.position:
            e.snapshot()
        else:
            e.settle()
        e.trace["expected_verdict"] = "fail"
        return

    e.accepted()
    if case == "P09":
        e.now = e.deadline
        e.event("cutoff", deadline=e.deadline.isoformat())
        e.event("cancel_request", role="P", effective=e.deadline)
        e.status("P", "pending_cancel")
        e.incident("pending cancellation while fill unknown")
        if variant == "late-fill":
            # Both broker executions occurred just before D. Their reports arrive after
            # the cancel request; the account snapshot after recovery sees the round trip.
            e.expose(effective=e.deadline - 3 * ONE_SECOND)
            e.close("T", effective=e.deadline - ONE_SECOND)
        else:
            e.status("P", "cancelled", effective=e.deadline)
        e.settle()
        e.event("deadline", effective=e.deadline)
        e.snapshot()
        return

    if case == "P02":
        for role in "SL":
            e.event("price_cross", role=role)
    if case == "P11" and variant == "foreign-order":
        e.event("unknown_order", con_id=918273, status="working")
        e.incident("foreign account order")
        e.event("history_gap", reason="unknown working order remains unattributed")
        e.snapshot(complete=False)
        e.trace["expected_verdict"] = "inconclusive"
        return
    e.expose()
    if case == "P02":
        e.close("L")
    elif case == "P03":
        role, when = variant.split("-", 1)
        if when == "at-gat":
            e.now = e.gat
            if role != "T":
                e.status("T", "working", effective=e.gat)
            e.event("price_cross", role="L", effective=e.gat)
            e.event("price_cross", role="S", effective=e.gat)
        else:
            e.event("price_cross", role=role)
        e.close(role, effective=e.gat if when == "at-gat" else None)
    elif case == "P04":
        component = variant.split("-")[0]
        e.outage(component)
        e.now = e.deadline + timedelta(minutes=1)
        e.event("up", component=component)
        e.close("T", effective=e.gat + ONE_SECOND)
    elif case == "P05":
        e.forced(variant, repeat=True)
        e.close("F")
    elif case == "P06":
        _races(e, variant)
        return
    elif case == "P10":
        e.now = e.gat
        e.close("T")
        e.settle()
        e.now = e.deadline
        e.event("cutoff", deadline=e.deadline.isoformat())
        e.event("deadline", effective=e.deadline)
        e.snapshot()
        return
    elif case == "P11":
        e.fill("external")
        e.incident(variant)
        e.confirm_fill("external")
        e.snapshot()
        e.status("T", "time_held")
        for role in "SLT":
            e.event("cancel_request", role=role)
    elif case == "P12":
        e.event("halt")
        e.now = e.deadline
        e.event("deadline")
        e.incident("deadline breached while halted")
        e.now = e.deadline + timedelta(minutes=3)
        e.event("resume")
        e.close("T")
        e.trace["expected_verdict"] = "fail"
    e.settle()


def scenarios() -> Iterator[Trace]:
    """Yield fresh, independently replayable episodes in stable card/variant/side order."""
    variants = {
        "P01": [
            f"{c}-{p}"
            for c in ("executor", "gateway")
            for p in ("before-P", "after-P", "after-S", "after-L", "before-T", "after-T")
        ],
        "P02": ["unfilled-price-cross"],
        "P03": ["S-before-gat", "L-before-gat", "S-at-gat", "L-at-gat", "T-at-gat"],
        "P04": ["executor-down", "gateway-down"],
        "P05": ["daily-limit", "strategy-flat", "owner-close"],
        "P06": [
            f"{r}-{t}"
            for r in "SL"
            for t in ("known", "before-ack", "before-ack-rejected", "working")
        ]
        + ["T-working"],
        "P07": [f"reject-{r}-before-fill" for r in "PSLT"]
        + [f"reject-{r}-exposed" for r in "SLTF"]
        + ["system-cancel", "client-cancel"],
        "P08": [f"{c}-round-trip" for c in ("disconnect", "reset", "restart", "weekly-login")]
        + ["no-fill", "missing-history"],
        "P09": ["expired", "late-fill"],
        "P10": ["winter", "summer", "early-close"],
        "P11": ["manual", "liquidation", "foreign-order"],
        "P12": ["halt-through-deadline"],
        "P13": [
            "unsupported-gat",
            "unsupported-oca",
            "stripped-parent",
            "stripped-group",
            "stop-held",
        ],
    }
    for case, names in variants.items():
        for name in names:
            for side in ("long", "short"):
                episode = Episode(case, name, side)
                _exercise(episode, case, name)
                yield episode.trace

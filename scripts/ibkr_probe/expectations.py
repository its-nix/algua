"""Acceptance evidence for the synthetic B1 cards, separate from replay's verdict."""

from datetime import datetime
from typing import Any

Event = dict[str, Any]


class Evidence:
    """Find required callbacks in arrival order and retain actionable mismatch reasons."""

    def __init__(self, trace: Event):
        self.trace = trace
        self.variant = trace["variant"]
        self.sign = 1 if trace["side"] == "long" else -1
        self.events = iter(trace["events"])
        self.path = [0, self.sign, 0]
        self.response = "pass"
        self.verdict = "pass"
        self.occupied = False
        self.allowed_errors: set[str] = set()
        self.allowed_missing: set[str] = set()
        self.errors: list[str] = []

    def take(self, kind: str, *, after: Event | None = None, **fields: object) -> Event:
        for event in self.events:
            if event["kind"] == kind and all(event.get(k) == v for k, v in fields.items()):
                if after and _before(event, after):
                    self.errors.append(f"{kind} {fields} predates {after['kind']}")
                return event
        self.errors.append(f"missing ordered {kind} {fields}")
        return {}

    def require_response(self, reason: str, cause: Event) -> None:
        self.take("block", reason=reason, after=cause)
        self.take("alert", reason=reason, after=cause)

    def reject(self, role: str, code: int, reason: str, sent: Event) -> Event:
        fault = self.take("fault", role=role, code=code, reason=reason, after=sent)
        self.require_response(reason, fault)
        self.take("status", role=role, status="rejected", after=fault)
        return fault


def _before(first: Event, second: Event) -> bool:
    return bool(
        first
        and second
        and datetime.fromisoformat(first["time"]) < datetime.fromisoformat(second["time"])
    )


def _staging(e: Evidence) -> None:
    e.path = [0]
    component, phase = e.variant.split("-", 1)
    last = None
    for role in {
        "before-P": "",
        "after-P": "P",
        "after-S": "PS",
        "after-L": "PSL",
        "before-T": "PSL",
        "after-T": "PSLT",
    }[phase]:
        last = e.take("send", role=role, after=last)
    if phase == "after-T":
        last = e.take("unknown_send", role="T", after=last)
    down = e.take("down", component=component, after=last)
    e.require_response(f"{component} unavailable", down)
    e.take("up", component=component, after=down)


def _attachment(e: Evidence) -> None:
    e.response = "not_required"
    e.take("execution", role="P")
    e.take("execution", role="L")


def _price_exits(e: Evidence) -> None:
    e.response = "not_required"
    winner, when = e.variant.split("-", 1)
    e.take("execution", role="P")
    if when == "before-gat":
        e.take("price_cross", role=winner)
    fill = e.take("execution", role=winner)
    if when == "at-gat" and fill.get("time") != e.trace["gat"]:
        e.errors.append("competition did not fill at GAT")


def _outage(e: Evidence) -> None:
    component = e.variant.removesuffix("-down")
    entry = e.take("execution", role="P")
    down = e.take("down", component=component, after=entry)
    e.require_response(f"{component} unavailable", down)
    e.take("up", component=component, after=down)
    e.take("execution", role="T")


def _forced_close(e: Evidence) -> None:
    e.response = "not_required"
    request = e.take("close_request", reason=e.variant)
    sent = e.take("send", role="F", after=request)
    e.take("close_request", reason=e.variant, after=sent)
    admission = e.take("echo", role="F", after=sent)
    e.take("execution", role="F", after=admission)


def _close_races(e: Evidence) -> None:
    winner, timing = e.variant.split("-", 1)
    if timing == "known":
        e.response = "not_required"
        fill = e.take("execution", role=winner)
        e.take("close_request", after=fill)
    else:
        request = e.take("close_request")
        sent = e.take("send", role="F", after=request)
        if timing == "before-ack-rejected":
            e.verdict = "fail"
            e.occupied = True  # Replay retains the slot without an admission echo.
            reason = "group no longer working"
            admission = e.reject("F", 201, reason, sent)
            e.allowed_errors.update({reason, "broker rejected F"})
            e.allowed_missing.add("late group admission unobserved")
        else:
            admission = e.take("echo", role="F", after=sent)
        pending = e.take("status", role="L" if winner == "S" else "S", status="pending_cancel")
        e.require_response("pending cancellation while fill unknown", pending)
        fill = e.take("execution", role=winner)
        in_window = _before(admission, fill) if timing == "working" else _before(fill, admission)
        if not (_before(sent, fill) and in_window):
            e.errors.append("winner outside named F admission window")


def _rejections(e: Evidence) -> None:
    e.verdict = "fail"
    exposed = not e.variant.endswith("before-fill")
    e.path = [0, e.sign] if exposed else [0]
    e.occupied = exposed
    rejection = e.variant.startswith("reject-")
    role = e.variant.split("-")[1] if rejection else "L"
    sent = e.take("send", role=role) if role != "F" else {}
    entry = e.take("execution", role="P", after=sent) if exposed else {}
    if exposed:
        e.allowed_missing.add("episode remains exposed")
    if rejection:
        if role == "F":
            sent = e.take("send", role="F", after=entry)
        reason = "fixture rejection"
        fault = e.reject(role, 201, reason, sent)
        e.allowed_errors.update({reason, f"broker rejected {role}"})
        lost = {role} if exposed and role in "SLT" else set()
        if exposed and not _before(entry, fault):
            e.errors.append("rejection outside exposure")
        state = "rejected"
    else:
        cause = sent
        if e.variant == "client-cancel":
            cause = e.take("cancel_request", role="L", initiator="external-client", after=entry)
            e.allowed_errors.add("attempt to cancel protection L during exposure")
        cancelled = e.take("status", role="L", status="cancelled", after=cause)
        if not _before(entry, cancelled):
            e.errors.append("cancellation outside exposure")
        fault = e.take("fault", role="L", reason=e.variant, after=cancelled)
        e.require_response(e.variant, fault)
        lost = {"L"}
        if e.variant == "client-cancel":
            for role in "ST":
                e.take("status", role=role, status="cancelled", after=cause)
            lost.update("ST")
        state = "cancelled"
        e.allowed_errors.add(e.variant)
    if exposed:
        for role in "SLT":
            if role in lost:
                e.allowed_errors.add(f"lost protection: {role} {state} during exposure")
            else:
                e.allowed_missing.add(f"unresolved terminal outcome for {role}")


def _ambiguous_history(e: Evidence) -> None:
    no_fill = e.variant == "no-fill"
    component = (
        e.variant.removesuffix("-round-trip") if e.variant.endswith("round-trip") else "gateway"
    )
    role = "T" if no_fill else "F"
    sent = e.take("send", role=role)
    unknown = e.take("unknown_send", role=role, after=sent)
    down = e.take("down", component=component, after=unknown)
    e.require_response(f"{component} unavailable", down)
    up = e.take("up", component=component, after=down)
    if no_fill:
        e.path = [0]
    elif e.variant == "missing-history":
        e.path, e.verdict, e.occupied = [0, e.sign], "inconclusive", True
        e.take("history_gap", reason="missing completed orders, executions and fees")
        e.allowed_missing.update(
            {
                "incomplete broker history",
                "unresolved submissions: F",
                "final complete account reconciliation absent",
                "missing broker echo for F",
                "episode remains exposed",
            }
        )
        e.allowed_missing.update(f"unresolved terminal outcome for {r}" for r in "SLTF")
    else:
        e.take("status", role="F", status="working")
        e.take("status", role="F", status="working")
        fill = e.take("execution", role="S")
        if not (_before(down, fill) and _before(fill, up)):
            e.errors.append("stop execution outside recovery interval")
        e.take("execution", role="S", exec_id=fill.get("exec_id"))
        e.take("fee", exec_id=fill.get("exec_id"))
        stale = e.take("status", role="S", status="working")
        if not _before(stale, fill):
            e.errors.append("missing stale stop status after fill report")


def _cutoff(e: Evidence) -> None:
    sent = e.take("send", role="P")
    cutoff = e.take("cutoff", deadline=e.trace["deadline"], after=sent)
    request = e.take("cancel_request", role="P", time=e.trace["deadline"], after=cutoff)
    pending = e.take("status", role="P", status="pending_cancel", after=request)
    e.require_response("pending cancellation while fill unknown", pending)
    if e.variant == "expired":
        e.path = [0]
        e.take("status", role="P", status="cancelled")
    else:
        e.take("execution", role="P")
        e.take("execution", role="T")


def _dated_clock(e: Evidence) -> None:
    e.response = "not_required"
    e.take("execution", role="T")
    e.take("deadline", time=e.trace["deadline"])


def _external_change(e: Evidence) -> None:
    if e.variant == "foreign-order":
        e.path, e.verdict, e.occupied = [0], "inconclusive", True
        order = e.take("unknown_order", status="working")
        if order.get("con_id") in (None, e.trace["contract"]["conId"]):
            e.errors.append("missing working order on another contract")
        e.require_response("foreign account order", order)
        e.take("history_gap", reason="unknown working order remains unattributed")
        e.allowed_missing.update(
            {
                "incomplete broker history",
                "final complete account reconciliation absent",
                "account-wide working order unresolved",
            }
        )
        e.allowed_missing.update(f"unresolved terminal outcome for {r}" for r in "PSLT")
    else:
        fill = e.take("execution", role="external")
        e.require_response(e.variant, fill)
        e.take("snapshot", position=0, complete=True)
        e.take("status", role="T", status="time_held")
        for role in "SLT":
            e.take("cancel_request", role=role)


def _halt(e: Evidence) -> None:
    e.verdict = "fail"
    e.take("execution", role="P")
    halt = e.take("halt")
    deadline = e.take("deadline", time=e.trace["deadline"])
    e.require_response("deadline breached while halted", deadline)
    resume = e.take("resume")
    fill = e.take("execution", role="T")
    if not (
        _before(halt, {"time": e.trace["gat"]})
        and _before(deadline, resume)
        and fill
        and resume
        and not _before(fill, resume)
    ):
        e.errors.append("halt or timed exit outside declared window")
    e.allowed_errors.update(
        {"exposure or outstanding entry at deadline", "execution after deadline"}
    )


def _broken_construction(e: Evidence) -> None:
    e.verdict, e.path = "fail", [0]
    if e.variant.startswith("unsupported"):
        role, code, reason = (
            ("T", 338, "Good After Time orders are disabled on this exchange")
            if e.variant == "unsupported-gat"
            else ("L", 10325, "OCA group not supported")
        )
        sent = e.take("send", role=role)
        e.reject(role, code, reason, sent)
        e.allowed_errors.update({reason, f"broker rejected {role}"})
    elif e.variant == "stop-held":
        e.path, e.occupied = [0, e.sign], True
        sent = e.take("send", role="T")
        echo = e.take("echo", role="T", after=sent)
        held = e.take("status", role="S", status="held", after=echo)
        entry = e.take("execution", role="P")
        if held.get("time") != entry.get("time"):
            e.errors.append("missing held stop at parent fill")
        e.require_response(e.variant, entry)
        e.allowed_errors.add("lost protection: S held during exposure")
        e.allowed_missing.add("episode remains exposed")
        e.allowed_missing.update(f"unresolved terminal outcome for {r}" for r in "SLT")
    else:
        role, key, value = (
            ("S", "parentId", 0) if e.variant == "stripped-parent" else ("L", "ocaGroup", "")
        )
        sent = e.take("send", role=role)
        echo = e.take(
            "echo", role=role, fields={**e.trace["intended"][role], key: value}, after=sent
        )
        e.require_response(e.variant, echo)
        e.allowed_errors.add(f"broker fields differ on {role}")


_CARDS = {
    "P01": _staging,
    "P02": _attachment,
    "P03": _price_exits,
    "P04": _outage,
    "P05": _forced_close,
    "P06": _close_races,
    "P07": _rejections,
    "P08": _ambiguous_history,
    "P09": _cutoff,
    "P10": _dated_clock,
    "P11": _external_change,
    "P12": _halt,
    "P13": _broken_construction,
}


def assess(trace: Event, result: Event) -> tuple[str, list[str]]:
    e = Evidence(trace)
    _CARDS[trace["case"]](e)
    for field, expected in (
        ("verdict", e.verdict),
        ("response", e.response),
        ("slot_occupied", e.occupied),
        ("position_path", e.path),
    ):
        if result[field] != expected:
            e.errors.append(f"expected {field} {expected}")
    for field, expected_items in (("errors", e.allowed_errors), ("missing", e.allowed_missing)):
        actual = set(result[field])
        for item in sorted(expected_items - actual):
            e.errors.append(f"absent {field}: {item}")
        for item in sorted(actual - expected_items):
            e.errors.append(f"unexpected {field}: {item}")
    if trace["expected_verdict"] != e.verdict:
        e.errors.append("fixture verdict disagrees with card")
    return e.verdict, e.errors

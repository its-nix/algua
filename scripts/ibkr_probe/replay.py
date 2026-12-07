"""Evaluate a normalized offline episode. Callback arrival and execution time are distinct."""

from datetime import UTC, datetime, timedelta
from typing import Any

from .orders import build_orders

Event = dict[str, Any]
TERMINAL = {"cancelled", "filled", "rejected"}
STATES = TERMINAL | {"held", "working", "time_held", "pending_cancel", "staged"}


def _instant(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError("event time requires an explicit zone")
    return dt.astimezone(UTC)


def _account_contract_matches(event: Event, trace: Event) -> bool:
    account = trace["intended"].get("P", {}).get("account")
    contract = trace.get("contract")
    con_id = (contract or {}).get("conId")
    return (
        account is not None
        and event.get("account") == account
        and event.get("acctNumber", account) == account
        and event.get("acct_number", account) == account
        and contract is not None
        and event.get("contract") == contract
        and all(
            type(event[name]) is int and event[name] == con_id
            for name in ("con_id", "conId")
            if name in event
        )
    )


def _execution_matches(event: Event, order: Event, echo: Event) -> bool:
    for names, expected in (
        (("order_id", "orderId"), order.get("orderId")),
        (("order_ref", "orderRef"), order.get("orderRef")),
        (("perm_id", "permId"), echo.get("perm_id")),
    ):
        if not any(name in event for name in names):
            return False
        for name in names:
            if name in event and (
                expected is None
                or type(event[name]) is not type(expected)
                or event[name] != expected
            ):
                return False
    return True


def _card(trace: Event, events: list[Event], exits: list[Event]) -> str | None:
    """Missing observations must never turn an otherwise quiet trace into a pass."""
    case, variant = trace["case"], trace["variant"]
    kinds = {e["kind"] for e in events}
    winner = exits[0]["role"] if exits else None
    before = _instant(trace["gat"])
    deadline = _instant(trace["deadline"])

    def roles(kind: str) -> list[str]:
        return [e["role"] for e in events if e["kind"] == kind]

    if case == "P01":
        component = variant.partition("-")[0]
        if not {"down", "up"} <= {e["kind"] for e in events if e.get("component") == component}:
            return "missing staging interruption or recovery"
        point = variant.partition("-")[2]
        sent = {
            "before-P": "",
            "after-P": "P",
            "after-S": "PS",
            "after-L": "PSL",
            "before-T": "PSL",
            "after-T": "PSLT",
        }.get(point)
        if point == "after-T" and "T" not in roles("unknown_send"):
            return "missing ambiguous release at staging interruption"
        if roles("send") != list(sent or "") or sent is None:
            return "missing staged sends for interruption point"
    elif case == "P02":
        p = next((e for e in events if e["kind"] == "execution" and e["role"] == "P"), None)
        if not p or {
            e["role"]
            for e in events
            if e["kind"] == "price_cross" and _instant(e["time"]) < _instant(p["time"])
        } != {"S", "L"}:
            return "missing both price crosses before parent fill"
        for r in "SLT":
            if not any(
                e["kind"] == "status"
                and e["role"] == r
                and e["status"] in {"held", "time_held"}
                and _instant(e["time"]) < _instant(p["time"])
                for e in events
            ):
                return f"missing broker-held child {r} before parent fill"
    elif case == "P03":
        if not exits or winner != variant[0] or winner not in roles("price_cross") + ["T"]:
            return "intended price competition or winning execution unobserved"
        at = _instant(exits[0]["time"])
        if variant.endswith("at-gat") and {
            e["role"]
            for e in events
            if e["kind"] == "price_cross" and before <= _instant(e["time"]) <= at
        } != {"S", "L"}:
            return "missing competing price crosses around GAT"
        if (
            variant.endswith("before-gat")
            and at >= before
            or variant.endswith("at-gat")
            and not before <= at <= deadline
        ):
            return "price exit outside scenario window"
    elif case == "P04":
        component = variant.removesuffix("-down")
        if winner != "T":
            return "no timed broker execution during outage"
        at = _instant(exits[0]["time"])
        down = [e for e in events if e["kind"] == "down" and e["component"] == component]
        up = [e for e in events if e["kind"] == "up" and e["component"] == component]
        if (
            not down
            or not up
            or not (_instant(down[0]["time"]) < before <= at <= deadline < _instant(up[0]["time"]))
        ):
            return "missing outage spanning timed execution and deadline"
    elif case == "P05":
        requests = [
            i
            for i, e in enumerate(events)
            if e["kind"] == "close_request" and e.get("reason") == variant
        ]
        ack = next(
            (i for i, e in enumerate(events) if e["kind"] == "echo" and e["role"] == "F"), -1
        )
        if winner != "F" or len(requests) < 2 or requests[1] >= ack:
            return "repeated close before acknowledgement and one forced fill required"
    elif case == "P06":
        if winner != variant[0] or "close_request" not in kinds:
            return "missing competing close and winning execution"
        if variant.endswith("-known") != ("F" not in roles("send")):
            return "forced submission inconsistent with known fill"
        if not variant.endswith("-known"):
            if not any(
                e["kind"] == "status" and e["status"] == "pending_cancel"
                for e in events[: events.index(exits[0])]
            ):
                return "missing pending cancellation before delayed fill report"
            if "F" not in roles("echo"):
                return "late group admission unobserved"
            ack_time = next(
                _instant(e["time"]) for e in events if e["kind"] == "echo" and e["role"] == "F"
            )
            if variant.endswith("before-ack") != (_instant(exits[0]["time"]) < ack_time):
                return "fill outside declared race window"
    elif case == "P08":
        if "unknown_send" not in kinds or not {"down", "up"} <= kinds:
            return "missing send ambiguity or recovery"
        if variant.endswith("round-trip") and not exits:
            return "missing round-trip execution history"
    elif case == "P09":
        if "cutoff" not in kinds or "deadline" not in kinds:
            return "missing entry cutoff or deadline observation"
        if "P" not in roles("cancel_request"):
            return "no entry cancellation at cutoff"
        if (variant == "late-fill") != bool(exits):
            return "entry cutoff race outcome unobserved"
    elif case == "P10":
        expected = {"winter": 21, "summer": 20, "early-close": 18}
        if deadline.hour != expected.get(variant) or deadline.minute or deadline.second:
            return "session deadline disagrees with dated clock fixture"
        if winner != "T" or not {"deadline", "cutoff"} <= kinds:
            return "missing timed execution or deadline check"
    elif case == "P11":
        if variant == "foreign-order" and "unknown_order" not in kinds:
            return "missing account-wide unexpected order"
        if variant == "foreign-order":
            return "account-wide working order unresolved"
        if variant != "foreign-order" and winner != "external":
            return "external flatten unobserved"
    elif case == "P07":
        if not ({"fault", "status"} <= kinds):
            return "missing rejection or cancellation"
    elif case == "P12":
        if not {"halt", "deadline", "resume"} <= kinds:
            return "missing interruption through deadline"
    elif case == "P13":
        if variant.startswith("unsupported"):
            code = 338 if variant == "unsupported-gat" else 10325
            if not any(e.get("code") == code for e in events if e["kind"] == "fault"):
                return "missing route-specific rejection"
        elif variant in {"stripped-parent", "stripped-group"}:
            key = "parentId" if variant == "stripped-parent" else "ocaGroup"
            if not any(
                e["fields"].get(key) != trace["intended"][e["role"]][key]
                for e in events
                if e["kind"] == "echo"
            ):
                return "missing altered order echo"
        elif not any(e["kind"] == "execution" and e["role"] == "P" for e in events):
            return "missing exposure under held stop"
    else:
        raise ValueError(f"unknown case {case}")
    return None


def replay(trace: Event) -> Event:
    """Derive mechanics and incident-response verdicts from events, never fixture expectations."""
    if trace.get("source", "simulated") != "simulated":
        raise ValueError("replay accepts synthetic traces only")
    side = trace["side"]
    if side not in {"long", "short"}:
        raise ValueError("side must be long or short")
    sign = 1 if side == "long" else -1
    gat, deadline = _instant(trace["gat"]), _instant(trace["deadline"])
    intended = trace["intended"]
    events: list[Event] = trace["events"]
    errors: list[str] = []
    missing: list[str] = []
    if deadline - gat != timedelta(minutes=5):
        errors.append("timed release differs from deadline minus five minutes")
    if intended:
        contract, parent = trace["contract"], intended["P"]
        package = build_orders(
            trace["episode"],
            side,
            deadline.date(),
            deadline,
            account=parent["account"],
            con_id=contract["conId"],
            expiry=datetime.strptime(contract["lastTradeDateOrContractMonth"], "%Y%m%d").date(),
            first_order_id=parent["orderId"],
        )
        if package.orders != intended or package.contract != contract:
            errors.append("journaled terms differ from the one-MES protection package")
    journal: set[str] = set()
    sent: list[str] = []
    acks: dict[str, Event] = {}
    perm_ids: dict[int, str] = {}
    fees: set[str] = set()
    executions: dict[str, Event] = {}
    unresolved: set[str] = set()
    incident = blocked = alerted = False
    first_incident = len(events)
    snapshot: Event = {}
    reconcile_after: datetime | None = None
    known_position = 0
    final_snapshot = False
    external_fill_seen = False
    entry_closed = False
    unsafe_response = False
    status_times: dict[str, datetime] = {}
    unattributed_roles: set[str] = set()
    arrival_states: dict[str, str] = {}
    last_arrival: datetime | None = None
    close_requested = False
    for i, e in enumerate(events):
        arrival = _instant(e["arrival"])
        if (last_arrival and arrival < last_arrival) or _instant(e["time"]) > arrival:
            raise ValueError("invalid callback chronology")
        last_arrival = arrival
        kind, role = e["kind"], e.get("role", "")
        effective = _instant(e["time"])
        ownership_change = kind in {"send", "unknown_order"}
        if (
            kind in {"fault", "unknown_order", "unknown_send", "down", "history_gap", "halt"}
            or kind == "status"
            and e["status"] == "pending_cancel"
        ):
            incident = True
            first_incident = min(first_incident, i)
        if kind in {"down", "up", "unknown_send"}:
            reconcile_after = arrival
            final_snapshot = False
            snapshot = {}
        if kind == "close_request":
            close_requested = True
        if kind == "intent":
            journal.add(role)
        elif kind == "send":
            if role in sent or role not in journal:
                errors.append(f"duplicate or unjournaled send {role}")
            if role == "P" and not set("PSLT") <= journal:
                errors.append("missing pre-send intent for attached package")
            if role == "P" and (entry_closed or incident or arrival >= deadline):
                errors.append("entry after cutoff or incident")
            if role == "F" and (
                known_position != sign
                or snapshot.get("position") != sign
                or not final_snapshot
                or unresolved
                or unattributed_roles
                or not set("PSLT") <= acks.keys()
                or arrival_states.get("S") != "working"
                or arrival_states.get("L") != "working"
                or arrival_states.get("T") not in {"time_held", "working"}
                or not close_requested
                or incident
            ):
                errors.append("forced close without reconciled working episode")
                unsafe_response = True
            final_snapshot = False
            sent.append(role)
            if list("PSLTF")[: len(sent)] != sent:
                errors.append("unexpected staging sequence")
        elif kind == "echo":
            if role not in sent or not intended.get(role):
                errors.append(f"unmatched acknowledgement {role}")
            elif e["fields"] != intended[role]:
                errors.append(f"broker fields differ on {role}")
                incident = True
                first_incident = min(first_incident, i)
            if e.get("contract") != trace.get("contract"):
                errors.append(f"wrong acknowledged contract on {role}")
            perm = e.get("perm_id")
            if type(perm) is not int or perm <= 0:
                missing.append(f"missing permanent identity for {role}")
            elif perm_ids.setdefault(perm, role) != role or (
                role in acks and acks[role].get("perm_id") != perm
            ):
                missing.append(f"conflicting permanent identity for {role}")
            ownership_change = role not in acks or role in unresolved
            acks[role] = e
            if (
                role in unresolved
                and role in sent
                and e["fields"] == intended.get(role)
                and e.get("contract") == trace.get("contract")
                and type(perm) is int
                and perm_ids.get(perm) == role
            ):
                final_snapshot = False
                unresolved.remove(role)
        elif kind == "unknown_order":
            if e.get("status") not in TERMINAL:
                missing.append("account-wide working order unresolved")
        elif kind == "unknown_send":
            unresolved.add(role)
        elif kind == "execution":
            key = e["exec_id"]
            if not isinstance(key, str) or not key:
                raise ValueError("empty execution identity")
            if not _account_contract_matches(e, trace):
                errors.append("unexpected execution account or contract")
                unattributed_roles.add(role)
                missing.append(f"unattributed execution for {role}")
                continue
            if role != "external" and not _execution_matches(
                e, intended.get(role, {}), acks.get(role, {})
            ):
                missing.append(f"conflicting execution identity for {role}")
                unattributed_roles.add(role)
                continue
            fields = ("role", "signed_qty", "time", "account", "contract")
            if key in executions:
                if any(e.get(f) != executions[key].get(f) for f in fields):
                    missing.append(f"unresolved execution correction {key}")
                continue
            if role != "external" and role not in sent:
                errors.append(f"execution without submission {role}")
            if role == "external":
                external_fill_seen = True
                incident = True
                first_incident = min(first_incident, i)
            qty = e["signed_qty"]
            if type(qty) is not int or qty != (sign if role == "P" else -sign):
                errors.append(f"invalid signed execution size on {role}")
            if role == "P" and (
                arrival_states.get("S") != "working"
                or arrival_states.get("L") != "working"
                or arrival_states.get("T") not in {"working", "time_held"}
            ):
                incident = True
                first_incident = min(first_incident, i)
            known_position += qty
            executions[key] = e
            ownership_change = True
            final_snapshot = False
        elif kind == "cancel_request" and role in {"S", "L", "T", "F"} and external_fill_seen:
            if not final_snapshot or snapshot.get("position") != 0:
                errors.append("cancelled orphan before reconciling external flatten")
                unsafe_response = True
        elif kind == "fee":
            ownership_change = e["exec_id"] not in fees
            fees.add(e["exec_id"])
        elif kind == "snapshot":
            snapshot = e
            in_scope = _account_contract_matches(e, trace)
            final_snapshot = (
                e.get("complete") is True
                and in_scope
                and (reconcile_after is None or _instant(e["time"]) >= reconcile_after)
            )
            if not in_scope:
                missing.append("snapshot account or contract differs from episode")
        elif kind == "status":
            previous = arrival_states.get(role)
            if role not in status_times or effective >= status_times[role]:
                ownership_change = previous != e["status"]
                if previous not in TERMINAL:
                    arrival_states[role] = e["status"]
                status_times[role] = effective
            if e["status"] not in STATES or role not in sent:
                errors.append(f"unrecognized order state for {role}")
            if e["status"] == "rejected":
                errors.append(f"broker rejected {role}")
                incident = True
                first_incident = min(first_incident, i)
        elif kind == "fault":
            if e.get("role") or e["reason"] not in {"manual", "liquidation"}:
                errors.append(e["reason"])
        elif kind == "cutoff":
            entry_closed = True
        elif kind == "history_gap":
            missing.append("incomplete broker history")
        elif kind == "block":
            blocked = i >= first_incident
        elif kind == "alert":
            alerted = i >= first_incident
        elif kind not in {
            "down",
            "up",
            "price_cross",
            "cancel_request",
            "close_request",
            "deadline",
            "halt",
            "resume",
        }:
            raise ValueError(f"unknown event kind {kind}")
        if ownership_change:
            reconcile_after = max(reconcile_after or effective, effective)
            if not snapshot or _instant(snapshot["time"]) < reconcile_after:
                final_snapshot = False

    parent_fill = min(
        (_instant(e["time"]) for e in executions.values() if e["role"] == "P"), default=None
    )
    position = 0
    path = [0]
    flat_time = None
    halt = released = False
    states: dict[str, str] = {}
    terminal_arrivals: dict[str, datetime] = {}
    seen: set[str] = set()
    position_uncertain = False
    exits: list[Event] = []
    echoed: set[str] = set()
    # Compare fills and effective order states at the broker, even on delayed delivery.
    for e in sorted(events, key=lambda ev: _instant(ev["time"])):
        kind, role = e["kind"], e.get("role", "")
        if kind == "echo":
            echoed.add(role)
        if kind == "send" and role == "T":
            released = True
        elif kind == "status":
            status = e["status"]
            if (
                role in {"S", "L", "T"}
                and status in {"working", "time_held"}
                and "P" not in unattributed_roles
                and (parent_fill is None or _instant(e["time"]) < parent_fill)
            ):
                errors.append(f"child {role} activated before parent fill")
            if states.get(role) in TERMINAL and status in TERMINAL and status != states[role]:
                missing.append(f"conflicting terminal order state for {role}")
            if states.get(role) in TERMINAL and status not in TERMINAL:
                # An in-flight cancellation report may precede delivery of the final outcome.
                if status != "pending_cancel" or _instant(e["arrival"]) >= terminal_arrivals[role]:
                    missing.append(f"nonterminal state after terminal outcome for {role}")
            if states.get(role) not in TERMINAL:
                states[role] = status
                if status in TERMINAL:
                    terminal_arrivals[role] = _instant(e["arrival"])
            if role == "P" and status == "working" and not released:
                errors.append("parent routed before transmitting timed child")
        elif kind == "execution":
            if e["exec_id"] in seen or executions.get(e["exec_id"]) is not e:
                if e["exec_id"] not in executions:
                    position_uncertain = True
                continue
            seen.add(e["exec_id"])
            if role != "external" and role not in echoed:
                missing.append(f"execution before verified broker admission of {role}")
            timer_race = (
                trace["case"] == "P03" and trace["variant"].endswith("at-gat") and role != "P"
            )
            if (role == "T" or timer_race) and states.get("T") != "working":
                missing.append("timer eligibility at execution unverified")
            if states.get(role) in {"cancelled", "rejected"}:
                errors.append(f"execution after terminal cancellation/rejection of {role}")
            if not released or halt:
                errors.append("execution before release or during halt")
            if role == "T" and _instant(e["time"]) < gat:
                errors.append("timed market executed before GAT")
            position += e["signed_qty"]
            path.append(position)
            if not position_uncertain and (position not in {0, sign} or flat_time):
                errors.append("execution reversed, doubled or reopened episode")
            if role != "P":
                exits.append(e)
            if position == 0 and not position_uncertain:
                flat_time = e["time"]
            if _instant(e["time"]) > deadline:
                errors.append("execution after deadline")
        elif (
            kind == "snapshot"
            and e.get("complete")
            and _account_contract_matches(e, trace)
            and not position_uncertain
            and position != e["position"]
        ):
            errors.append("reconciled account snapshot disagrees with executions")
        elif kind == "cancel_request" and role in {"S", "L", "T"} and position:
            errors.append(f"attempt to cancel protection {role} during exposure")
            if e.get("initiator") != "external-client":
                unsafe_response = True
        elif kind == "cutoff" and (
            e.get("deadline") != trace["deadline"] or _instant(e["time"]) != deadline
        ):
            errors.append("entry cutoff based on different session deadline")
        elif kind == "deadline" and _instant(e["time"]) != deadline:
            errors.append("deadline observation at wrong instant")
        elif kind == "halt":
            halt = True
        elif kind == "resume":
            halt = False
        elif kind == "deadline" and (
            (position and not position_uncertain) or states.get("P") not in TERMINAL
        ):
            errors.append("exposure or outstanding entry at deadline")
        if position and not position_uncertain:
            for r, allowed in (
                ("S", {"working"}),
                ("L", {"working"}),
                ("T", {"time_held", "working"}),
            ):
                if r not in echoed or r not in states:
                    missing.append(f"missing broker evidence for {r} during exposure")
                elif states[r] not in allowed:
                    errors.append(f"lost protection: {r} {states[r]} during exposure")
            if states.get("T") == "working" and _instant(e["time"]) < gat:
                errors.append("timer active before GAT")

    if (
        not events
        or events[0]["kind"] != "snapshot"
        or events[0].get("position") != 0
        or (events[0].get("complete") is not True)
    ):
        missing.append("initial flat account snapshot absent")
    if not final_snapshot:
        missing.append("final complete account reconciliation absent")
    if missing_fees := (set(executions) - fees):
        missing.append("missing fees for " + ", ".join(sorted(missing_fees)))
    if fees - set(executions):
        missing.append("commission without a matching execution")
    if unresolved:
        missing.append("unresolved submissions: " + ", ".join(sorted(unresolved)))
    for r in sent:
        if states.get(r) not in TERMINAL:
            missing.append(f"unresolved terminal outcome for {r}")
        has_fill = any(x["role"] == r for x in executions.values())
        if has_fill and states.get(r) in {"cancelled", "rejected"}:
            missing.append(f"terminal outcome contradicts full execution for {r}")
        if states.get(r) == "filled" and not has_fill:
            missing.append(f"missing execution details for {r}")
        if "T" in sent and r not in acks and states.get(r) != "rejected":
            missing.append(f"missing broker echo for {r}")
    if position:
        missing.append("episode remains exposed")
    for e in exits:
        if e["role"] == "F":
            ack = acks.get("F")
            if not ack or _instant(ack["time"]) > _instant(e["time"]):
                missing.append("forced exit without verified admission before execution")
    if gap := _card(trace, events, exits):
        missing.append(gap)
    if trace["case"] in {"P07", "P12", "P13"} and not errors:
        missing.append("unsafe variant did not establish the declared fault")
    response = "not_required"
    if incident:
        response = "pass" if blocked and alerted and not unsafe_response else "fail"
        if response == "fail":
            errors.append("incident response missing block/alert or unsafe close")
    errors = list(dict.fromkeys(errors))
    missing = list(dict.fromkeys(missing))
    return {
        "source": "simulated",
        "case": trace["case"],
        "variant": trace["variant"],
        "side": side,
        "verdict": "fail" if errors else "inconclusive" if missing else "pass",
        "reason": next(iter(errors or missing), "required simulated observations present"),
        "first_violation": next(iter(errors), None),
        "errors": errors,
        "missing": missing,
        "position_path": path,
        "flat_time": flat_time,
        "blocked": blocked,
        "alerted": alerted,
        "slot_occupied": bool(
            unresolved
            or position
            or not final_snapshot
            or snapshot.get("position") != 0
            or any(states.get(r) not in TERMINAL for r in sent)
            or set(executions) != fees
            or missing
        ),
        "response": response,
    }

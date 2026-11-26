"""Inspect one private capture_paper_session JSONL file offline."""

import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from .capture import ACCOUNT_FIELDS, CALLBACKS, CAPTURE_SOURCE, DECODER_VERSION, PAPER_ACCOUNT_ALIAS

MAX_RECORD_BYTES = 1024 * 1024


class InvalidCapture(ValueError):
    """Only fixed, public diagnostic codes may reach the summary."""


def _object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidCapture("duplicate_field")
        result[key] = value
    return result


def _invalid_constant(_: str) -> None:
    raise InvalidCapture("invalid_json")


def _header(record: dict) -> None:
    header = record["payload"]
    if record.get("source") != CAPTURE_SOURCE or not isinstance(header, dict):
        raise InvalidCapture("invalid_start")
    if header.get("ib_async") != DECODER_VERSION:
        raise InvalidCapture("unsupported_decoder_version")
    if (
        not isinstance(header.get("case"), str)
        or not re.fullmatch(r"P(0[1-9]|1[0-3])", header["case"])
        or header.get("side") not in ("long", "short")
        or any(
            not isinstance(header.get(k), str) or not header[k].strip()
            for k in ("variant", "gateway_version", "presets")
        )
        or type(header.get("server_version")) is not int
    ):
        raise InvalidCapture("invalid_start")
    intended = header.get("intended")
    if not isinstance(intended, dict) or not isinstance(intended.get("contract"), dict):
        raise InvalidCapture("invalid_intended_package")
    for field in ("deadline", "release"):
        stamp = intended.get(field)
        if not isinstance(stamp, str) or datetime.fromisoformat(stamp).utcoffset() is None:
            raise InvalidCapture("invalid_intended_package")
    orders = intended.get("orders")
    if not isinstance(orders, dict) or set(orders) != {"P", "S", "L", "T", "F"}:
        raise InvalidCapture("invalid_intended_package")
    if any(
        not isinstance(o, dict) or o.get("account") != PAPER_ACCOUNT_ALIAS for o in orders.values()
    ):
        raise InvalidCapture("invalid_intended_account")


def read_capture(path: Path) -> dict:
    """Return public labels and callback counts for the validated prefix."""
    counts: Counter[str] = Counter()
    summary: dict[str, object] = {
        "capture_status": "invalid",
        "construction_verdict": "unassessed",
        "callback_counts": counts,
        "episode_attribution": "unverified",
        "missing_evidence": [
            "pre_send_execution_journal",
            "independent_outage_interval",
            "dated_exchange_session_schedule",
            "complete_account_wide_reconciliation",
        ],
    }
    started = ended = False
    stop = None
    failed = False
    try:
        with path.open("rb") as stream:
            while line := stream.readline(MAX_RECORD_BYTES + 1):
                if len(line) > MAX_RECORD_BYTES:
                    raise InvalidCapture("record_too_large")
                if not line.endswith(b"\n"):
                    raise InvalidCapture("truncated_record")
                record = json.loads(
                    line.decode(), object_pairs_hook=_object, parse_constant=_invalid_constant
                )
                if not isinstance(record, dict) or "payload" not in record:
                    raise InvalidCapture("invalid_record")
                arrival = record.get("arrival")
                if not isinstance(arrival, str) or datetime.fromisoformat(
                    arrival
                ).utcoffset() != timedelta(0):
                    raise InvalidCapture("invalid_arrival")
                kind = record.get("kind")
                extra = {"source"} if kind == "start" else set()
                if kind == "end":
                    extra = {"callback_capture_failed", "construction_verdict"}
                if record.keys() != {"kind", "arrival", "payload"} | extra:
                    raise InvalidCapture("invalid_record_fields")
                payload = record["payload"]
                if not started:
                    if kind != "start":
                        raise InvalidCapture("missing_start")
                    _header(record)
                    summary.update(
                        declared_source=CAPTURE_SOURCE, case=payload["case"], side=payload["side"]
                    )
                    started = True
                elif ended or (stop and kind != "end"):
                    raise InvalidCapture("record_after_stop")
                elif kind == "end":
                    capture_failed = record.get("callback_capture_failed")
                    if (
                        type(capture_failed) is not bool
                        or payload is not None
                        or record.get("construction_verdict") != "unassessed"
                        or (stop == "identity_lost" and not capture_failed)
                    ):
                        raise InvalidCapture("invalid_end")
                    failed = capture_failed
                    ended = True
                elif kind in ("identity_lost", "disconnectedEvent") and payload is None:
                    stop = kind
                elif isinstance(kind, str) and kind in CALLBACKS and isinstance(payload, dict):
                    if kind in ACCOUNT_FIELDS:
                        container, field = ACCOUNT_FIELDS[kind]
                        fields = payload.get(container) if container else payload
                        if not isinstance(fields, dict) or fields.get(field) != PAPER_ACCOUNT_ALIAS:
                            raise InvalidCapture("invalid_callback_account")
                    counts[kind] += 1
                else:
                    raise InvalidCapture("unexpected_record")
        if not ended:
            raise InvalidCapture("missing_end" if started else "missing_start")
        summary["capture_status"] = stop or ("callback_capture_failed" if failed else "complete")
    except InvalidCapture as exc:
        summary["error"] = str(exc)
    except (ValueError, RecursionError, OverflowError):
        summary["error"] = "malformed_record"
    except OSError:
        summary["error"] = "unreadable_capture"
    scoped = sum(counts[kind] for kind in ACCOUNT_FIELDS)
    summary.update(
        account_scoped_callbacks=scoped, callbacks_requiring_correlation=counts.total() - scoped
    )
    return summary


def main() -> int:
    if len(sys.argv) != 2:
        print(json.dumps({"error": "expected_one_capture_file"}))
        return 2
    summary = read_capture(Path(sys.argv[1]))
    print(json.dumps(summary))
    return 0 if summary["capture_status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())

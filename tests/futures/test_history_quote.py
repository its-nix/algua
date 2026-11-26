import json
from decimal import Decimal

import pytest

from algua.futures import history_quote

HEADER = "trade_date,opens_at,closes_at,symbol,expiry,roll_date,raw_symbol\n"
ROW = (
    "2026-03-16,2026-03-15T17:00:00-05:00,2026-03-16T16:00:00-05:00,"
    "MESM2026,2026-06-18,2026-06-15,MESM6\n"
)


def test_quote_uses_only_exact_metadata_requests(tmp_path, monkeypatch):
    path = tmp_path / "sessions.csv"
    path.write_text(HEADER + ROW)
    calls = []

    def metadata(method, query, key):
        calls.append((method, query))
        return 1200 if method == "get_record_count" else Decimal("200.00001")

    monkeypatch.setattr(history_quote, "_metadata", metadata)
    result = history_quote.quote_sessions(path, "test-key")
    assert [method for method, _ in calls] == ["get_record_count", "get_cost"]
    assert (
        calls[0][1]
        == calls[1][1]
        == dict(
            dataset="GLBX.MDP3",
            schema="ohlcv-1m",
            stype_in="raw_symbol",
            symbols="MESM6",
            start="2026-03-15T22:00:00+00:00",
            end="2026-03-16T21:00:00+00:00",
        )
    )
    assert result["estimated_usd"] == "200.00001"
    assert result["within_200_usd"] is False
    assert "test-key" not in json.dumps(result)


@pytest.mark.parametrize(
    "rows,reason",
    [
        ("", "empty"),
        (ROW + ROW, "duplicate exchange"),
        (ROW.replace("MESM6\n", "MES.c.0\n"), "raw_symbol"),
    ],
)
def test_invalid_manifest_fails_before_network(tmp_path, rows, reason):
    path = tmp_path / "sessions.csv"
    path.write_text(HEADER + rows)
    with pytest.raises(ValueError, match=reason):
        history_quote.quote_sessions(path, "")


def test_missing_key_and_empty_coverage(tmp_path, monkeypatch):
    path = tmp_path / "sessions.csv"
    path.write_text(HEADER + ROW)
    with pytest.raises(ValueError, match="DATABENTO_API_KEY"):
        history_quote.quote_sessions(path, "")
    monkeypatch.setattr(history_quote, "_metadata", lambda *_: 0)
    with pytest.raises(ValueError, match="no positive record count"):
        history_quote.quote_sessions(path, "test-key")


def test_vendor_warning_blocks_partial_quote(monkeypatch):
    from unittest.mock import Mock

    connection = Mock()
    monkeypatch.setattr(history_quote, "HTTPSConnection", lambda *args, **kwargs: connection)
    response = connection.getresponse.return_value
    response.status = 200
    response.getheader.return_value = '["partial coverage"]'
    with pytest.raises(ValueError, match="Databento warning for MESM6"):
        history_quote._metadata(
            "get_record_count", {"symbols": "MESM6", "start": "2026-03-15"}, "test-key"
        )
    assert connection.request.call_args.args == ("POST", "/v0/metadata.get_record_count")
    connection.close.assert_called_once()


# Synthetic boundary inputs based on the existing March fixture. These exercise
# the holiday shape without claiming a historical MES contract mapping.
SOURCED = HEADER.rstrip() + ",source\n"
FIRST = (
    "2026-03-16,2026-03-14T17:00:00-05:00,2026-03-15T12:00:00-05:00,"
    "MESM2026,2026-06-18,2026-06-15,MESM6,test fixture\n"
)
LAST = ROW.rstrip() + ",test fixture\n"


@pytest.mark.parametrize("reopen", ["17:00:00", "12:00:00"])
def test_exact_split_or_touching_intervals(tmp_path, monkeypatch, reopen):
    path = tmp_path / "sessions.csv"
    last = LAST.replace("T17:00:00", f"T{reopen}").replace("16T16:00", "16T08:30")
    path.write_text(SOURCED + last + FIRST)
    calls = []

    def metadata(method, query, key):
        calls.append((method, query["start"], query["end"]))
        return 1 if method == "get_record_count" else Decimal("1.25")

    monkeypatch.setattr(history_quote, "_metadata", metadata)
    result = history_quote.quote_sessions(path, "test")
    assert result["estimated_usd"] == "2.50"
    assert [r["source"] for r in result["sessions"]] == ["test fixture"] * 2
    reopen_utc = "22:00" if reopen == "17:00:00" else "17:00"
    assert calls == [
        (method, start, end)
        for start, end in [
            ("2026-03-14T22:00:00+00:00", "2026-03-15T17:00:00+00:00"),
            (f"2026-03-15T{reopen_utc}:00+00:00", "2026-03-16T13:30:00+00:00"),
        ]
        for method in ("get_record_count", "get_cost")
    ]


@pytest.mark.parametrize(
    "rows,reason",
    [
        (LAST + LAST, "overlapping"),
        (
            FIRST + LAST.replace("17:00:00-05:00", "16:59:00Z").replace("16T16:", "16T08:"),
            "overlapping",
        ),
        (
            LAST
            + LAST.replace("16,2026-", "17,2026-", 1)
            .replace("16T16:", "17T15:")
            .replace("15T17:", "16T15:"),
            "overlapping",
        ),
        (FIRST + LAST.replace(",MESM6,", ",MESM26,"), "one dated contract"),
        (FIRST + LAST.replace("MESM", "MESU").replace("-06-", "-09-"), "one dated contract"),
        (FIRST + LAST.replace("06-18", "06-19"), "conflicting expiry"),
        (FIRST + LAST.replace("test fixture", " "), "requires a source"),
        (FIRST, "final interval"),
        (LAST.replace("15T17:00", "16T16:00"), "invalid tradable interval"),
        (LAST.replace("15T17:00", "14T17:00"), "invalid tradable interval"),
        (LAST.replace("16T16:00", "17T16:00"), "invalid tradable interval"),
        (LAST.replace("17:00:00-05:00", "17:00:01-05:00"), "minute boundary"),
        (LAST.replace("17:00:00-05:00", "17:00:00"), "explicit timezone"),
        (LAST.replace("06-15", "03-16"), "ineligible"),
    ],
)
def test_invalid_sourced_intervals_fail_before_request(tmp_path, rows, reason):
    path = tmp_path / "sessions.csv"
    path.write_text(SOURCED + rows)
    with pytest.raises(ValueError, match=reason):
        history_quote.quote_sessions(path, "")

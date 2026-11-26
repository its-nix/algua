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

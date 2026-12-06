"""Knowledge search/findings forwarding; no sockets or CLI processes."""
from __future__ import annotations

import backend.main as main
import httpx
import pytest


async def _client_calls(monkeypatch, *urls):
    calls = []

    async def fake(*args, **kwargs):
        calls.append(args)
        return {"ok": True, "data": {"hits": []}, "stale": False}

    monkeypatch.setattr(main, "run_cli", fake)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),
                                 base_url="http://test") as client:
        statuses = [(await client.get(url)).status_code for url in urls]
    return statuses, calls


async def test_search_and_findings_forward_validated_argv(monkeypatch):
    statuses, calls = await _client_calls(
        monkeypatch,
        "/api/knowledge/search?q=--help%20momentum&kind=finding&kind=negative_result"
        "&family=momentum&limit=5",
        "/api/knowledge/findings?family=momentum&limit=7")
    assert statuses == [200, 200]
    assert calls == [
        ("research", "knowledge", "search", "--limit=5", "--kind=finding",
         "--kind=negative_result", "--family=momentum", "--", "--help momentum"),
        ("research", "knowledge", "finding", "list", "--limit=7", "--family=momentum"),
    ]


@pytest.mark.parametrize("url", [
    "/api/knowledge/search?q=",
    "/api/knowledge/search?q=" + "x" * 201,
    "/api/knowledge/search?q=a%0Ab",
    "/api/knowledge/search?q=a&kind=secrets",
    "/api/knowledge/search?q=a&family=--all",
    "/api/knowledge/search?q=a&limit=101",
    "/api/knowledge/findings?limit=0",
])
async def test_bad_knowledge_params_never_reach_cli(monkeypatch, url):
    async def forbidden(*args, **kwargs):
        pytest.fail("invalid knowledge request reached CLI")

    monkeypatch.setattr(main, "run_cli", forbidden)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),
                                 base_url="http://test") as client:
        result = await client.get(url)
    assert result.status_code == 422 and result.json()["ok"] is False

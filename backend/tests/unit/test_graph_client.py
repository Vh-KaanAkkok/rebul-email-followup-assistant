from __future__ import annotations

import asyncio

import pytest

from src.integrations import graph_client


def test_graph_client_acquires_token_with_msal_client_credentials(monkeypatch):
    calls = {}

    class FakeConfidentialClientApplication:
        def __init__(self, *, client_id, authority, client_credential):
            calls["client"] = (client_id, authority, client_credential)

        def acquire_token_for_client(self, *, scopes):
            calls["scopes"] = scopes
            return {"access_token": "graph-token"}

    monkeypatch.setattr(
        graph_client,
        "ConfidentialClientApplication",
        FakeConfidentialClientApplication,
    )
    client = graph_client.GraphReadOnlyClient()
    try:
        token = asyncio.run(client._acquire_token())
    finally:
        asyncio.run(client.aclose())

    assert token == "graph-token"
    assert calls["scopes"] == ["https://graph.microsoft.com/.default"]


def test_graph_client_reports_msal_token_errors(monkeypatch):
    class FakeConfidentialClientApplication:
        def __init__(self, *, client_id, authority, client_credential):
            pass

        def acquire_token_for_client(self, *, scopes):
            return {"error": "invalid_client"}

    monkeypatch.setattr(
        graph_client,
        "ConfidentialClientApplication",
        FakeConfidentialClientApplication,
    )
    client = graph_client.GraphReadOnlyClient()
    try:
        with pytest.raises(RuntimeError, match="invalid_client"):
            asyncio.run(client._acquire_token())
    finally:
        asyncio.run(client.aclose())

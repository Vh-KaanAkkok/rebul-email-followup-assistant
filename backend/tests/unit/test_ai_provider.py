"""AzureProvider (OpenAI SDK / AsyncAzureOpenAI) birim testleri."""
from __future__ import annotations

import json
from typing import Any

import anyio
import httpx2
from openai import AsyncAzureOpenAI
from src.ai.provider import AzureProvider
from tests.conftest import run


def _make_sdk_client(handler, *, max_retries: int = 3) -> AsyncAzureOpenAI:
    return AsyncAzureOpenAI(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        max_retries=max_retries,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )


def _chat_completion_response(content: str, model: str = "gpt-5.4") -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 1735300000,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        },
    )


def test_azure_provider_creates_async_azure_openai_client_with_sdk_retries():
    prov = AzureProvider(
        api_key="secret-key",
        azure_endpoint="https://rebul-test.openai.azure.com/",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-5.4",
    )
    client = prov.get_client()
    assert isinstance(client, AsyncAzureOpenAI)
    assert client.max_retries == 3
    assert prov.get_client() is client
    run(prov.aclose())

    custom_prov = AzureProvider(
        api_key="secret-key",
        azure_endpoint="https://rebul-test.openai.azure.com/",
        max_retries=5,
    )
    assert custom_prov.get_client().max_retries == 5
    run(custom_prov.aclose())


def test_generate_json_sends_reasoning_effort_for_gpt5_and_parses_response():
    captured: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append((str(request.url), dict(request.headers), json.loads(request.content.decode())))
        return _chat_completion_response('{"status": "ok", "topics": []}')

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-5.4",
        reasoning_effort="medium",
        max_completion_tokens=2048,
        client=_make_sdk_client(handler),
    )

    result = run(prov.generate_json(system="Sistem promptu", user="Kullanıcı mesajı"))
    run(prov.aclose())

    assert result == {"status": "ok", "topics": []}
    assert len(captured) == 1
    url, headers, body = captured[0]
    assert "/openai/deployments/gpt-5.4/chat/completions" in url
    assert "api-version=2024-12-01-preview" in url
    assert headers.get("api-key") == "test-key"
    assert body["model"] == "gpt-5.4"
    assert body["max_completion_tokens"] == 2048
    assert body["reasoning_effort"] == "medium"
    assert body["response_format"] == {"type": "json_object"}
    assert "temperature" not in body
    assert body["messages"] == [
        {"role": "system", "content": "Sistem promptu"},
        {"role": "user", "content": "Kullanıcı mesajı"},
    ]


def test_generate_text_uses_temperature_for_non_reasoning_model():
    captured: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(json.loads(request.content.decode()))
        return _chat_completion_response("Kısa yanıt metni", model="gpt-4o")

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-4o",
        reasoning_effort="low",
        client=_make_sdk_client(handler),
    )

    result = run(prov.generate_text(system="Sys", user="Merhaba"))
    run(prov.aclose())

    assert result == "Kısa yanıt metni"
    assert len(captured) == 1
    assert captured[0]["temperature"] == 0.1
    assert "reasoning_effort" not in captured[0]
    assert "response_format" not in captured[0]


def test_generate_embedding_returns_vector_and_skips_when_deployment_missing():
    captured: list[tuple[str, dict[str, Any]]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append((str(request.url), json.loads(request.content.decode())))
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": [{"object": "embedding", "index": 0, "embedding": [0.25, -0.5, 0.75]}],
                "model": "text-embedding-3-small",
                "usage": {"prompt_tokens": 3, "total_tokens": 3},
            },
        )

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        embedding_deployment="text-embedding-3-small",
        client=_make_sdk_client(handler),
    )

    vec = run(prov.generate_embedding(text="Zara sipariş takibi"))
    assert vec == [0.25, -0.5, 0.75]
    assert len(captured) == 1
    assert "/openai/deployments/text-embedding-3-small/embeddings" in captured[0][0]
    assert captured[0][1]["input"] == "Zara sipariş takibi"
    run(prov.aclose())

    no_dep_prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        embedding_deployment="",
        client=_make_sdk_client(handler),
    )
    assert run(no_dep_prov.generate_embedding(text="test")) is None
    assert len(captured) == 1
    run(no_dep_prov.aclose())


def test_sdk_retry_on_429_and_503_respects_retry_after_and_recovers(monkeypatch):
    sleeps: list[float] = []
    attempts = 0

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(anyio, "sleep", fake_sleep)

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx2.Response(
                429,
                headers={"Retry-After": "2"},
                json={"error": {"message": "Rate limit exceeded"}},
            )
        if attempts == 2:
            return httpx2.Response(503, json={"error": {"message": "Service unavailable"}})
        return _chat_completion_response('{"recovered": true}')

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-5.4",
        client=_make_sdk_client(handler, max_retries=3),
    )

    result = run(prov.generate_json(system="s", user="u"))
    run(prov.aclose())

    assert result == {"recovered": True}
    assert attempts == 3
    assert len(sleeps) == 2
    assert sleeps[0] == 2.0


def test_sdk_retry_exhausted_falls_back_to_none(monkeypatch):
    attempts = 0

    async def fake_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(anyio, "sleep", fake_sleep)

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        return httpx2.Response(429, json={"error": {"message": "Too many requests"}})

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-5.4",
        client=_make_sdk_client(handler, max_retries=2),
    )

    result = run(prov.generate_json(system="s", user="u"))
    run(prov.aclose())

    assert result is None
    assert attempts == 3  # 1 ilk istek + 2 SDK retry


def test_non_retryable_400_returns_none_without_retrying(monkeypatch):
    sleeps: list[float] = []
    attempts = 0

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(anyio, "sleep", fake_sleep)

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        return httpx2.Response(400, json={"error": {"message": "Invalid parameter"}})

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-5.4",
        client=_make_sdk_client(handler, max_retries=3),
    )

    result = run(prov.generate_json(system="s", user="u"))
    run(prov.aclose())

    assert result is None
    assert attempts == 1
    assert sleeps == []


def test_retry_on_connection_error_recovers(monkeypatch):
    attempts = 0

    async def fake_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(anyio, "sleep", fake_sleep)

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx2.ConnectError("transient network error", request=request)
        return _chat_completion_response("bağlantı sonrası yanıt")

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-5.4",
        client=_make_sdk_client(handler, max_retries=3),
    )

    result = run(prov.generate_text(system="s", user="u"))
    run(prov.aclose())

    assert result == "bağlantı sonrası yanıt"
    assert attempts == 2


def test_generate_json_invalid_json_falls_back_to_none():
    def handler(_request: httpx2.Request) -> httpx2.Response:
        return _chat_completion_response("bu geçerli json değil")

    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
        chat_deployment="gpt-5.4",
        client=_make_sdk_client(handler),
    )

    assert run(prov.generate_json(system="s", user="u")) is None
    run(prov.aclose())


def test_aclose_closes_sdk_client_and_handles_uninitialized_client():
    prov = AzureProvider(
        api_key="test-key",
        azure_endpoint="https://rebul-test.openai.azure.com",
        api_version="2024-12-01-preview",
    )
    run(prov.aclose())

    client = prov.get_client()
    assert not client.is_closed()
    run(prov.aclose())
    assert client.is_closed()

"""LLM Sağlayıcı katmanı — Kurumsal Azure OpenAI GPT-5.4 + Deterministik Yedek.

Azure OpenAI GPT-5.4 (`max_completion_tokens` + `reasoning_effort`) ile çalışır;
Trupt_kopya'daki 429 exponential backoff + toplam retry bütçesini devralır.
`.env` içinde Azure anahtarı verilmediğinde (ör. çevrimdışı test/pytest) tüm PoC
akışının deterministik çalışması için `HeuristicLLMProvider` devreye girer.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from abc import ABC, abstractmethod
from typing import Any

import httpx

from src.core.config import settings

logger = logging.getLogger(__name__)

_RETRY_STATUS = {429, 500, 502, 503, 504}
_RETRY_MAX_ATTEMPTS = 4
_RETRY_CAP_SECONDS = 20.0
_RETRY_TOTAL_BUDGET_SECONDS = 40.0


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def generate_json(self, *, system: str, user: str) -> dict[str, Any] | None:
        """Yapılandırılmış JSON yanıtı üretir; başarısızsa None döner."""

    @abstractmethod
    async def generate_text(self, *, system: str, user: str) -> str | None:
        """Serbest metin yanıtı üretir; başarısızsa None döner."""

    async def aclose(self) -> None:
        return None


class AzureGPT54Provider(LLMProvider):
    """Azure OpenAI GPT-5.4 istemcisi (pazarlama_poc + Trupt_kopya uyumlu)."""

    name = "azure-gpt-5.4"

    def __init__(self) -> None:
        self._endpoint = settings.AZURE_OPENAI_ENDPOINT.rstrip("/")
        self._key = settings.AZURE_OPENAI_API_KEY
        self._deployment = settings.AZURE_OPENAI_CHAT_DEPLOYMENT
        self._api_version = settings.AZURE_OPENAI_API_VERSION
        self._effort = settings.AZURE_OPENAI_REASONING_EFFORT
        self._max_tokens = int(settings.AZURE_OPENAI_MAX_COMPLETION_TOKENS)
        self._client = httpx.AsyncClient(
            timeout=120.0,
            headers={"api-key": self._key, "Content-Type": "application/json"},
        )

    def _chat_url(self) -> str:
        return (
            f"{self._endpoint}/openai/deployments/{self._deployment}"
            f"/chat/completions?api-version={self._api_version}"
        )

    async def _post_with_retry(self, payload: dict[str, Any]) -> httpx.Response:
        delay = 1.0
        started = time.monotonic()
        resp: httpx.Response | None = None
        for attempt in range(_RETRY_MAX_ATTEMPTS):
            resp = await self._client.post(self._chat_url(), json=payload)
            if resp.status_code not in _RETRY_STATUS:
                return resp
            if attempt == _RETRY_MAX_ATTEMPTS - 1:
                break
            wait = delay
            ra = resp.headers.get("retry-after")
            if ra:
                try:
                    wait = max(wait, float(ra))
                except ValueError:
                    pass
            wait = min(wait, _RETRY_CAP_SECONDS) + random.uniform(0.0, 0.5)
            remaining = _RETRY_TOTAL_BUDGET_SECONDS - (time.monotonic() - started)
            if remaining <= 0 or wait > remaining:
                break
            logger.warning("Azure HTTP %d (deneme %d/%d) — %.1fs sonra retry", resp.status_code, attempt + 1, _RETRY_MAX_ATTEMPTS, wait)
            await asyncio.sleep(wait)
            delay = min(delay * 2, _RETRY_CAP_SECONDS)
        return resp  # type: ignore[return-value]

    def _build_payload(self, *, system: str, user: str, json_mode: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_completion_tokens": self._max_tokens,
        }
        if "gpt-5" in self._deployment.lower() or "o1" in self._deployment.lower() or "o3" in self._deployment.lower():
            if self._effort:
                payload["reasoning_effort"] = self._effort
        else:
            payload["temperature"] = 0.1
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    async def generate_json(self, *, system: str, user: str) -> dict[str, Any] | None:
        try:
            resp = await self._post_with_retry(self._build_payload(system=system, user=user, json_mode=True))
            if resp.status_code >= 400:
                logger.warning("Azure JSON çağrısı hata döndü: HTTP %d — %s", resp.status_code, resp.text[:300])
                return None
            raw = resp.json()["choices"][0]["message"]["content"]
            return json.loads(raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Azure JSON çağrısı başarısız, deterministik yedeğe düşülüyor: %s", exc)
            return None

    async def generate_text(self, *, system: str, user: str) -> str | None:
        try:
            resp = await self._post_with_retry(self._build_payload(system=system, user=user, json_mode=False))
            if resp.status_code >= 400:
                logger.warning("Azure metin çağrısı hata döndü: HTTP %d — %s", resp.status_code, resp.text[:300])
                return None
            return resp.json()["choices"][0]["message"]["content"]
        except Exception as exc:  # noqa: BLE001
            logger.warning("Azure metin çağrısı başarısız, deterministik yedeğe düşülüyor: %s", exc)
            return None

    async def aclose(self) -> None:
        await self._client.aclose()


class HeuristicLLMProvider(LLMProvider):
    """Çevrimdışı testler ve `.env` öncesi PoC doğrulaması için deterministik sağlayıcı."""

    name = "heuristic-fallback"

    async def generate_json(self, *, system: str, user: str) -> dict[str, Any] | None:
        return None  # Servisler None aldığında deterministik iş kurallarını çalıştırır

    async def generate_text(self, *, system: str, user: str) -> str | None:
        return None


_PROVIDER: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    global _PROVIDER
    if _PROVIDER is not None:
        return _PROVIDER
    mode = (settings.LLM_PROVIDER or "auto").strip().lower()
    if mode == "heuristic":
        _PROVIDER = HeuristicLLMProvider()
    elif mode == "azure" or (mode == "auto" and settings.azure_configured):
        if settings.azure_configured:
            _PROVIDER = AzureGPT54Provider()
        else:
            logger.warning("LLM_PROVIDER=azure seçili ancak Azure .env eksik; heuristic yedeğe geçildi.")
            _PROVIDER = HeuristicLLMProvider()
    else:
        _PROVIDER = HeuristicLLMProvider()
    return _PROVIDER


def reset_llm_provider() -> None:
    global _PROVIDER
    _PROVIDER = None

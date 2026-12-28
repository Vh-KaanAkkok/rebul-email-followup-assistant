from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any

from openai import APIStatusError, AsyncAzureOpenAI, OpenAIError

from src.core.config import settings

logger = logging.getLogger(__name__)

_REASONING_MODEL_MARKERS = ("gpt-5", "o1", "o3", "o4")
_PROVIDER: LLMProvider | None = None


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def generate_json(self, *, system: str, user: str) -> dict[str, Any] | None:
        """Yapılandırılmış JSON yanıtı üretir; başarısızsa None döner."""

    @abstractmethod
    async def generate_text(self, *, system: str, user: str) -> str | None:
        """Serbest metin yanıtı üretir; başarısızsa None döner."""

    async def generate_embedding(self, *, text: str) -> list[float] | None:
        """Metin için embedding vektörü üretir; desteklenmiyorsa veya başarısızsa None döner."""
        return None

    async def aclose(self) -> None:
        return None


class AzureProvider(LLMProvider):
    """OpenAI SDK (`AsyncAzureOpenAI`) tabanlı Azure OpenAI istemcisi."""

    name = "azure"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        azure_endpoint: str | None = None,
        api_version: str | None = None,
        chat_deployment: str | None = None,
        embedding_deployment: str | None = None,
        reasoning_effort: str | None = None,
        max_completion_tokens: int | None = None,
        timeout: float = 120.0,
        max_retries: int = 3,
        client: AsyncAzureOpenAI | None = None,
    ) -> None:
        self._endpoint = (
            azure_endpoint if azure_endpoint is not None else settings.AZURE_OPENAI_ENDPOINT
        ).rstrip("/")
        self._key = api_key if api_key is not None else settings.AZURE_OPENAI_API_KEY
        self._deployment = (
            chat_deployment if chat_deployment is not None else settings.AZURE_OPENAI_CHAT_DEPLOYMENT
        )
        self._embedding_deployment = (
            embedding_deployment
            if embedding_deployment is not None
            else settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT
        )
        self._api_version = (
            api_version if api_version is not None else settings.AZURE_OPENAI_API_VERSION
        )
        self._effort = (
            reasoning_effort
            if reasoning_effort is not None
            else settings.AZURE_OPENAI_REASONING_EFFORT
        )
        self._max_tokens = int(
            max_completion_tokens
            if max_completion_tokens is not None
            else settings.AZURE_OPENAI_MAX_COMPLETION_TOKENS
        )
        self._timeout = timeout
        self._max_retries = max_retries
        self._client: AsyncAzureOpenAI | None = client

    def get_client(self) -> AsyncAzureOpenAI:
        if self._client is None:
            self._client = AsyncAzureOpenAI(
                api_key=self._key,
                azure_endpoint=self._endpoint,
                api_version=self._api_version,
                timeout=self._timeout,
                max_retries=self._max_retries,
            )
        return self._client

    def _build_chat_params(self, *, system: str, user: str, json_mode: bool) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self._deployment,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_completion_tokens": self._max_tokens,
        }
        if any(m in self._deployment.lower() for m in _REASONING_MODEL_MARKERS):
            if self._effort:
                params["reasoning_effort"] = self._effort
        else:
            params["temperature"] = 0.1
        if json_mode:
            params["response_format"] = {"type": "json_object"}
        return params

    async def generate_json(self, *, system: str, user: str) -> dict[str, Any] | None:
        try:
            resp = await self.get_client().chat.completions.create(
                **self._build_chat_params(system=system, user=user, json_mode=True)
            )
            content = resp.choices[0].message.content if resp.choices else None
            if content is None:
                logger.warning("Azure JSON çağrısı boş yanıt döndü, deterministik yedeğe düşülüyor.")
                return None
            return json.loads(content)
        except APIStatusError as exc:
            logger.warning("Azure JSON çağrısı hata döndü: HTTP %d — %s", exc.status_code, str(exc)[:300])
            return None
        except (OpenAIError, json.JSONDecodeError, ValueError) as exc:
            logger.warning("Azure JSON çağrısı başarısız, deterministik yedeğe düşülüyor: %s", exc)
            return None

    async def generate_text(self, *, system: str, user: str) -> str | None:
        try:
            resp = await self.get_client().chat.completions.create(
                **self._build_chat_params(system=system, user=user, json_mode=False)
            )
            if not resp.choices:
                logger.warning("Azure metin çağrısı boş yanıt döndü, deterministik yedeğe düşülüyor.")
                return None
            return resp.choices[0].message.content
        except APIStatusError as exc:
            logger.warning("Azure metin çağrısı hata döndü: HTTP %d — %s", exc.status_code, str(exc)[:300])
            return None
        except (OpenAIError, ValueError) as exc:
            logger.warning("Azure metin çağrısı başarısız, deterministik yedeğe düşülüyor: %s", exc)
            return None

    async def generate_embedding(
        self,
        *,
        text: str,
        dimensions: int | None = None,
    ) -> list[float] | None:
        if not self._embedding_deployment:
            logger.warning("AZURE_OPENAI_EMBEDDING_DEPLOYMENT tanımlı değil; embedding atlanıyor.")
            return None
        params: dict[str, Any] = {"model": self._embedding_deployment, "input": text}
        if dimensions is not None:
            params["dimensions"] = dimensions
        try:
            resp = await self.get_client().embeddings.create(**params)
            if not resp.data:
                logger.warning("Azure gömme çağrısı boş yanıt döndü, deterministik yedeğe düşülüyor.")
                return None
            return list(resp.data[0].embedding)
        except APIStatusError as exc:
            logger.warning("Azure gömme çağrısı hata döndü: HTTP %d — %s", exc.status_code, str(exc)[:300])
            return None
        except (OpenAIError, ValueError) as exc:
            logger.warning("Azure gömme çağrısı başarısız, deterministik yedeğe düşülüyor: %s", exc)
            return None

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None


class HeuristicLLMProvider(LLMProvider):
    """Çevrimdışı testler ve `.env` öncesi PoC doğrulaması için deterministik sağlayıcı."""

    name = "heuristic-fallback"

    async def generate_json(self, *, system: str, user: str) -> dict[str, Any] | None:
        return None  # Servisler None aldığında deterministik iş kurallarını çalıştırır

    async def generate_text(self, *, system: str, user: str) -> str | None:
        return None


def get_llm_provider() -> LLMProvider:
    global _PROVIDER
    if _PROVIDER is not None:
        return _PROVIDER
    mode = (settings.LLM_PROVIDER or "auto").strip().lower()
    if mode == "heuristic":
        _PROVIDER = HeuristicLLMProvider()
    elif mode == "azure" or (mode == "auto" and settings.azure_configured):
        if settings.azure_configured:
            _PROVIDER = AzureProvider()
        else:
            logger.warning("LLM_PROVIDER=azure seçili ancak Azure .env eksik; heuristic yedeğe geçildi.")
            _PROVIDER = HeuristicLLMProvider()
    else:
        _PROVIDER = HeuristicLLMProvider()
    return _PROVIDER


def reset_llm_provider() -> None:
    global _PROVIDER
    _PROVIDER = None

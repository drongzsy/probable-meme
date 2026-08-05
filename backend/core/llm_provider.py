"""LLM Provider抽象层"""
import json
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Optional

import httpx

from core.config import get_settings
from core.logger import get_logger

logger = get_logger("ai")


class LLMProvider(ABC):
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        ...

    @abstractmethod
    async def stream(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        ...

    @property
    def name(self) -> str:
        return self.__class__.__name__


class OllamaProvider(LLMProvider):
    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ):
        settings = get_settings()
        self.base_url = base_url or settings.llm_base_url
        self.model = model or settings.llm_model
        self.default_max_tokens = settings.llm_max_tokens
        self.default_temperature = settings.llm_temperature
        self._client = httpx.AsyncClient(timeout=120)

    async def close(self):
        await self._client.aclose()

    def _build_payload(
        self,
        prompt: str,
        system: Optional[str],
        max_tokens: Optional[int],
        temperature: Optional[float],
        stream: bool,
    ) -> dict:
        return {
            "model": self.model,
            "prompt": prompt,
            "system": system or "",
            "stream": stream,
            "options": {
                "num_predict": max_tokens if max_tokens is not None else self.default_max_tokens,
                "temperature": temperature if temperature is not None else self.default_temperature,
            },
        }

    async def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        payload = self._build_payload(prompt, system, max_tokens, temperature, stream=False)
        resp = await self._client.post(f"{self.base_url}/api/generate", json=payload)
        resp.raise_for_status()
        return resp.json().get("response", "")

    async def stream(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        payload = self._build_payload(prompt, system, max_tokens, temperature, stream=True)
        async with self._client.stream("POST", f"{self.base_url}/api/generate", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line:
                    chunk = json.loads(line)
                    token = chunk.get("response", "")
                    if token:
                        yield token
                    if chunk.get("done", False):
                        break

    async def health_check(self) -> bool:
        try:
            resp = await self._client.get(f"{self.base_url}/api/tags", timeout=10)
            return resp.status_code == 200
        except Exception as e:
            logger.warning("ollama_health_check_failed", error=str(e))
            return False


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        settings = get_settings()
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.api_base_url = self.base_url if self.base_url.endswith("/v1") else f"{self.base_url}/v1"
        self.model = model or settings.llm_model
        self.api_key = api_key or settings.llm_api_key
        self.default_max_tokens = settings.llm_max_tokens
        self.default_temperature = settings.llm_temperature
        self._client = httpx.AsyncClient(timeout=120)

    async def close(self):
        await self._client.aclose()

    async def health_check(self) -> bool:
        try:
            resp = await self._client.get(
                f"{self.api_base_url}/models",
                headers=self._build_headers(),
                timeout=10
            )
            return resp.status_code == 200
        except Exception:
            return False

    def _build_headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def _build_messages(
        self, prompt: str, system: Optional[str]
    ) -> list[dict]:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return messages

    def _build_payload(
        self,
        prompt: str,
        system: Optional[str],
        max_tokens: Optional[int],
        temperature: Optional[float],
        stream: bool,
    ) -> dict:
        return {
            "model": self.model,
            "messages": self._build_messages(prompt, system),
            "max_tokens": max_tokens if max_tokens is not None else self.default_max_tokens,
            "temperature": temperature if temperature is not None else self.default_temperature,
            "stream": stream,
        }

    async def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        payload = self._build_payload(prompt, system, max_tokens, temperature, stream=False)
        resp = await self._client.post(
            f"{self.api_base_url}/chat/completions",
            json=payload,
            headers=self._build_headers(),
        )
        resp.raise_for_status()
        message = resp.json()["choices"][0]["message"]
        content = message.get("content") or ""
        if not content:
            content = message.get("reasoning_content") or ""
        return content

    async def stream(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        payload = self._build_payload(prompt, system, max_tokens, temperature, stream=True)
        async with self._client.stream(
            "POST",
            f"{self.api_base_url}/chat/completions",
            json=payload,
            headers=self._build_headers(),
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break
                    chunk = json.loads(data_str)
                    delta = chunk["choices"][0].get("delta", {})
                    content = delta.get("content") or delta.get("reasoning_content") or ""
                    if content:
                        yield content

    async def health_check(self) -> bool:
        try:
            resp = await self._client.get(
                f"{self.api_base_url}/models",
                headers=self._build_headers(),
                timeout=10,
            )
            return resp.status_code == 200
        except Exception as e:
            logger.warning("openai_health_check_failed", error=str(e))
            return False


class FallbackProvider(LLMProvider):
    """降级Provider：LLM不可用时返回静态模板"""

    def __init__(self, primary: LLMProvider, fallback_message: Optional[str] = None):
        self.primary = primary
        self.fallback_message = fallback_message or "当前AI服务不可用，请稍后重试。"

    @property
    def name(self) -> str:
        return self.primary.name

    async def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        try:
            return await self.primary.generate(prompt, system, max_tokens, temperature)
        except Exception as e:
            logger.warning("llm_fallback", error=str(e))
            return self.fallback_message

    async def stream(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        try:
            async for chunk in self.primary.stream(prompt, system, max_tokens, temperature):
                yield chunk
        except Exception as e:
            logger.warning("llm_stream_fallback", error=str(e))
            yield self.fallback_message

    async def health_check(self) -> bool:
        return await self.primary.health_check()


def _normalize_provider_name(provider_name: str) -> str:
    return provider_name.strip().lower().replace("-", "_")


def _resolve_override(overrides: dict[str, Any] | None, key: str, default: Any) -> Any:
    if not overrides:
        return default
    value = overrides.get(key, default)
    if value is None:
        return default
    if isinstance(value, str) and value.strip() == "":
        return default
    return value


def create_llm_provider(overrides: Optional[dict[str, Any]] = None) -> LLMProvider:
    settings = get_settings()
    provider_name = _normalize_provider_name(
        str(_resolve_override(overrides, "llm_provider", settings.llm_provider))
    )
    base_url = _resolve_override(overrides, "llm_base_url", settings.llm_base_url)
    model = _resolve_override(overrides, "llm_model", settings.llm_model)
    api_key = _resolve_override(overrides, "llm_api_key", settings.llm_api_key)

    if provider_name in {"ollama", "local", "internal"}:
        primary = OllamaProvider(base_url=base_url, model=model)
    elif provider_name in {"openai_compatible", "openai"}:
        primary = OpenAICompatibleProvider(base_url=base_url, model=model, api_key=api_key)
    else:
        raise ValueError(f"不支持的LLM Provider: {provider_name}")
    return FallbackProvider(primary)

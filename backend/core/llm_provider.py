"""LLM Provider抽象层"""
from abc import ABC, abstractmethod
from typing import AsyncIterator
import httpx
from core.config import get_settings
from core.logger import get_logger

logger = get_logger("ai")


class LLMProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> str:
        ...

    @abstractmethod
    async def stream(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> AsyncIterator[str]:
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        ...


class OllamaProvider(LLMProvider):
    def __init__(self, base_url: str = None, model: str = None):
        settings = get_settings()
        self.base_url = base_url or settings.llm_base_url
        self.model = model or settings.llm_model
        self.default_max_tokens = settings.llm_max_tokens
        self.default_temperature = settings.llm_temperature

    async def generate(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> str:
        payload = {
            "model": self.model, "prompt": prompt, "system": system or "",
            "stream": False,
            "options": {"num_predict": max_tokens or self.default_max_tokens, "temperature": temperature or self.default_temperature}
        }
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(f"{self.base_url}/api/generate", json=payload)
            resp.raise_for_status()
            return resp.json().get("response", "")

    async def stream(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> AsyncIterator[str]:
        payload = {
            "model": self.model, "prompt": prompt, "system": system or "",
            "stream": True,
            "options": {"num_predict": max_tokens or self.default_max_tokens, "temperature": temperature or self.default_temperature}
        }
        async with httpx.AsyncClient(timeout=120) as client:
            async with client.stream("POST", f"{self.base_url}/api/generate", json=payload) as resp:
                resp.raise_for_status()
                import json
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
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, base_url: str = None, model: str = None, api_key: str = None):
        settings = get_settings()
        self.base_url = base_url or settings.llm_base_url
        self.model = model or settings.llm_model
        self.api_key = api_key or settings.llm_api_key
        self.default_max_tokens = settings.llm_max_tokens
        self.default_temperature = settings.llm_temperature

    async def generate(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {"model": self.model, "messages": messages, "max_tokens": max_tokens or self.default_max_tokens, "temperature": temperature or self.default_temperature, "stream": False}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(f"{self.base_url}/v1/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    async def stream(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> AsyncIterator[str]:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {"model": self.model, "messages": messages, "max_tokens": max_tokens or self.default_max_tokens, "temperature": temperature or self.default_temperature, "stream": True}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        async with httpx.AsyncClient(timeout=120) as client:
            async with client.stream("POST", f"{self.base_url}/v1/chat/completions", json=payload, headers=headers) as resp:
                resp.raise_for_status()
                import json
                async for line in resp.aiter_lines():
                    if line.startswith("data: "):
                        data_str = line[6:]
                        if data_str == "[DONE]":
                            break
                        chunk = json.loads(data_str)
                        delta = chunk["choices"][0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            yield content

    async def health_check(self) -> bool:
        try:
            headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(f"{self.base_url}/v1/models", headers=headers)
                return resp.status_code == 200
        except Exception:
            return False


class FallbackProvider(LLMProvider):
    """降级Provider：LLM不可用时返回静态模板"""
    def __init__(self, primary: LLMProvider, fallback_message: str = None):
        self.primary = primary
        self.fallback_message = fallback_message or "当前AI服务不可用，请稍后重试。"

    async def generate(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> str:
        try:
            return await self.primary.generate(prompt, system, max_tokens, temperature)
        except Exception as e:
            logger.warning("llm_fallback", error=str(e))
            return self.fallback_message

    async def stream(self, prompt: str, system: str = None, max_tokens: int = None, temperature: float = None) -> AsyncIterator[str]:
        try:
            async for chunk in self.primary.stream(prompt, system, max_tokens, temperature):
                yield chunk
        except Exception as e:
            logger.warning("llm_stream_fallback", error=str(e))
            yield self.fallback_message

    async def health_check(self) -> bool:
        return await self.primary.health_check()


def create_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "ollama":
        primary = OllamaProvider()
    elif settings.llm_provider == "openai_compatible":
        primary = OpenAICompatibleProvider()
    else:
        raise ValueError(f"不支持的LLM Provider: {settings.llm_provider}")
    return FallbackProvider(primary)

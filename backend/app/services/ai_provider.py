
from abc import ABC, abstractmethod

import httpx

from app.core.config import settings


class AIProviderError(Exception):
    """Raised when an AI provider cannot complete a request."""


class BaseAIProvider(ABC):
    """Common interface for all AI providers."""

    @abstractmethod
    async def generate(self, prompt: str) -> str:
        pass

    @abstractmethod
    async def check_connection(self) -> dict:
        pass


class OllamaProvider(BaseAIProvider):
    def __init__(self):
        self.base_url = settings.ai_base_url.rstrip("/")
        self.model = settings.ai_model
        self.timeout = settings.ai_timeout_seconds

    async def generate(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an assistant for completing application forms. "
                        "Use only the supplied knowledge. Never invent facts. "
                        "If information is unavailable, say so clearly. "
                        "Give only the final answer, without reasoning."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "think": False,
            "options": {
                "temperature": settings.ai_temperature,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()

            content = data.get("message", {}).get("content", "")
            if not content.strip():
                raise AIProviderError("Ollama returned an empty response.")

            return content.strip()

        except httpx.TimeoutException as exc:
            raise AIProviderError(
                "Ollama request timed out. Try again or increase AI_TIMEOUT_SECONDS."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise AIProviderError(
                f"Ollama returned HTTP {exc.response.status_code}: "
                f"{exc.response.text[:500]}"
            ) from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                "Cannot connect to Ollama. Check that Ollama is running."
            ) from exc

    async def check_connection(self) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                data = response.json()

            models = [
                item.get("name")
                for item in data.get("models", [])
                if item.get("name")
            ]

            return {
                "available": self.model in models,
                "provider": "ollama",
                "model": self.model,
                "installed_models": models,
                "message": (
                    "Model is available."
                    if self.model in models
                    else "Ollama is running, but the configured model is not installed."
                ),
            }

        except (httpx.HTTPError, ValueError):
            return {
                "available": False,
                "provider": "ollama",
                "model": self.model,
                "installed_models": [],
                "message": "Cannot connect to Ollama.",
            }


def get_ai_provider() -> BaseAIProvider:
    provider_name = settings.ai_provider.lower().strip()

    if provider_name == "ollama":
        return OllamaProvider()

    raise AIProviderError(
        f"Provider '{provider_name}' is not implemented yet. "
        "Currently available: ollama."
    )

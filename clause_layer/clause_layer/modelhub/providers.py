"""Provider adapters — the pluggable backends the model-hub can talk to.

Every provider implements ``chat()``; ``embed()`` is optional (Anthropic has no
embeddings API, so it raises ``EmbeddingUnsupported``). Clients are injectable so
the adapters unit-test offline without any SDK, network, or API key.

Add a new backend by writing a class with ``chat``/``embed`` and registering it
in ``_KINDS``. Gemini works today as an ``openai_compatible`` entry pointing at
Google's OpenAI-compatible base_url; a native adapter can be added here later.
"""
from __future__ import annotations

import os
from typing import Protocol, runtime_checkable


class ProviderError(Exception):
    """Base class for provider failures."""


class EmbeddingUnsupported(ProviderError):
    """This provider has no embeddings API (e.g. Anthropic)."""


@runtime_checkable
class Provider(Protocol):
    def chat(self, system: str, user: str, *, model: str, temperature: float = 0.0) -> str: ...
    def embed(self, texts: list[str], *, model: str) -> list[list[float]]: ...


class OpenAICompatibleProvider:
    """Any OpenAI-compatible endpoint: FPT, OpenAI, Ollama(/v1), vLLM, LM Studio…

    ``client`` is injectable (must expose ``.chat.completions.create`` and
    ``.embeddings.create``) so tests run without the ``openai`` SDK.
    """

    def __init__(self, base_url: str, api_key: str | None, *, client=None):
        self._base_url = base_url
        self._api_key = api_key or "not-needed"  # local servers ignore the key
        self._client = client

    def _c(self):
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(api_key=self._api_key, base_url=self._base_url)
        return self._client

    def chat(self, system: str, user: str, *, model: str, temperature: float = 0.0) -> str:
        resp = self._c().chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            temperature=temperature,
            stream=False,
        )
        return resp.choices[0].message.content or ""

    def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        resp = self._c().embeddings.create(model=model, input=texts)
        return [d.embedding for d in resp.data]


class AnthropicProvider:
    """Native Anthropic Messages API. Chat only — no embeddings.

    ``client`` is injectable (must expose ``.messages.create``) for offline tests.
    """

    def __init__(self, base_url: str | None, api_key: str | None, *, client=None,
                 max_tokens: int = 4096):
        self._base_url = base_url
        self._api_key = api_key
        self._client = client
        self._max_tokens = max_tokens

    def _c(self):
        if self._client is None:
            from anthropic import Anthropic

            kwargs = {"api_key": self._api_key}
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = Anthropic(**kwargs)
        return self._client

    def chat(self, system: str, user: str, *, model: str, temperature: float = 0.0) -> str:
        msg = self._c().messages.create(
            model=model,
            system=system,
            max_tokens=self._max_tokens,
            temperature=temperature,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(
            getattr(b, "text", "") for b in msg.content
            if getattr(b, "type", None) == "text"
        )

    def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        raise EmbeddingUnsupported(
            "Anthropic không có API embeddings — cấu hình embedding sang provider khác."
        )


# provider kind → factory(base_url, api_key, **extra)
_KINDS = {
    "openai_compatible": OpenAICompatibleProvider,
    "anthropic": AnthropicProvider,
}


def build_provider(kind: str, base_url: str | None, api_key: str | None, **extra) -> Provider:
    """Instantiate a provider by kind. Raises ValueError for unknown kinds."""
    factory = _KINDS.get(kind)
    if factory is None:
        raise ValueError(f"Provider chưa hỗ trợ: {kind!r}. Có: {sorted(_KINDS)}")
    return factory(base_url, api_key, **extra)


def resolve_api_key(api_key_env: str | None) -> str | None:
    """Read the provider's API key from the named env var (secrets stay in env)."""
    return os.environ.get(api_key_env) if api_key_env else None

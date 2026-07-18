"""Model-hub — pluggable LLM/embedding providers, chosen at deploy or runtime.

The deploying business registers models in a config file (``config/models.yaml``)
and end users pick a chat model at runtime. One OpenAI-compatible adapter covers
FPT / OpenAI / Ollama / vLLM / LM Studio / Groq / Together (API *or* local); a
native Anthropic adapter is included; more can be added behind the Provider API.
"""
from .hub import ModelHub, ModelSpec, get_hub  # noqa: F401
from .providers import (  # noqa: F401
    AnthropicProvider,
    EmbeddingUnsupported,
    OpenAICompatibleProvider,
    Provider,
    build_provider,
)

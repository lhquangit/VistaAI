"""Model registry + hub facade.

Loads a catalogue of models from ``config/models.yaml`` (path overridable via
``MODELS_CONFIG``); API keys are read from env, never the file. End users pick a
CHAT model at runtime; the EMBEDDING model is deploy-time fixed (the clause index
is built with one embedding space — querying it with another returns garbage, so
switching embeddings requires a re-index, not a runtime toggle).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .providers import Provider, build_provider, resolve_api_key

_DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config" / "models.yaml"


@dataclass
class ModelSpec:
    id: str
    provider: str                      # openai_compatible | anthropic
    label: str = ""
    base_url: str | None = None
    api_key_env: str | None = None
    chat_model: str | None = None
    embedding_model: str | None = None
    extra: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.label:
            self.label = self.id

    @property
    def can_chat(self) -> bool:
        return bool(self.chat_model)

    @property
    def can_embed(self) -> bool:
        return bool(self.embedding_model)


class ModelHub:
    def __init__(
        self,
        specs: list[ModelSpec],
        *,
        default_chat: str,
        default_embedding: str | None,
        provider_builder=build_provider,
    ):
        self._specs: dict[str, ModelSpec] = {s.id: s for s in specs}
        self._default_chat = default_chat
        self._default_embedding = default_embedding
        self._builder = provider_builder
        self._providers: dict[str, Provider] = {}
        if default_chat not in self._specs:
            raise ValueError(f"default_chat {default_chat!r} không có trong registry")

    # --- introspection (for GET /models; never leaks secrets) ---------------
    def list_models(self) -> list[dict]:
        return [
            {
                "id": s.id, "label": s.label, "provider": s.provider,
                "can_chat": s.can_chat, "can_embed": s.can_embed,
                "is_default_chat": s.id == self._default_chat,
            }
            for s in self._specs.values()
        ]

    @property
    def default_chat_id(self) -> str:
        return self._default_chat

    @property
    def default_embedding_id(self) -> str | None:
        return self._default_embedding

    def has(self, model_id: str) -> bool:
        return model_id in self._specs

    # --- resolution ----------------------------------------------------------
    def _provider_for(self, spec: ModelSpec) -> Provider:
        if spec.id not in self._providers:
            key = resolve_api_key(spec.api_key_env)
            self._providers[spec.id] = self._builder(
                spec.provider, spec.base_url, key, **spec.extra)
        return self._providers[spec.id]

    def _resolve_chat_spec(self, model_id: str | None) -> ModelSpec:
        sid = model_id or self._default_chat
        spec = self._specs.get(sid)
        if spec is None:
            raise KeyError(f"model_id không có trong registry: {sid!r}")
        if not spec.can_chat:
            raise ValueError(f"Model {sid!r} không hỗ trợ chat.")
        return spec

    # --- calls ---------------------------------------------------------------
    def chat(self, system: str, user: str, *, model_id: str | None = None,
             temperature: float = 0.0) -> str:
        spec = self._resolve_chat_spec(model_id)
        return self._provider_for(spec).chat(
            system, user, model=spec.chat_model, temperature=temperature)

    def embed(self, texts: list[str], *, model_id: str | None = None) -> list[list[float]]:
        # Runtime chat pick does NOT change embeddings. Use model_id only if it is
        # itself embedding-capable; otherwise fall back to the fixed embedding model.
        spec = self._specs.get(model_id) if model_id else None
        if spec is None or not spec.can_embed:
            spec = self._specs.get(self._default_embedding) if self._default_embedding else None
        if spec is None or not spec.can_embed:
            raise ValueError(
                "Không có embedding model khả dụng (default_embedding chưa cấu hình đúng).")
        return self._provider_for(spec).embed(texts, model=spec.embedding_model)


def load_registry(path: str | os.PathLike | None = None) -> ModelHub:
    import yaml

    cfg_path = Path(path or os.getenv("MODELS_CONFIG") or _DEFAULT_CONFIG)
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    specs = [ModelSpec(**m) for m in data.get("models", [])]
    default_chat = data.get("default_chat") or (specs[0].id if specs else None)
    default_embedding = data.get("default_embedding")
    return ModelHub(specs, default_chat=default_chat, default_embedding=default_embedding)


# --- process-wide singleton (llm.py delegates here) --------------------------
_HUB: ModelHub | None = None


def get_hub() -> ModelHub:
    global _HUB
    if _HUB is None:
        _HUB = load_registry()
    return _HUB


def set_hub(hub: ModelHub | None) -> None:
    """Override the singleton (tests, or programmatic config)."""
    global _HUB
    _HUB = hub

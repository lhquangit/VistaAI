"""Model-hub tests (offline) — provider adapters, registry, hub, llm facade."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from clause_layer import llm
from clause_layer.modelhub import hub as hubmod
from clause_layer.modelhub.hub import ModelHub, ModelSpec, load_registry
from clause_layer.modelhub.providers import (
    AnthropicProvider,
    EmbeddingUnsupported,
    OpenAICompatibleProvider,
    build_provider,
)


# --- fake SDK clients --------------------------------------------------------
def _fake_oai(content="hello", vectors=None):
    def cc_create(**kw):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    def emb_create(**kw):
        vs = vectors or [[0.1, 0.2, 0.3]]
        return SimpleNamespace(data=[SimpleNamespace(embedding=v) for v in vs])

    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=cc_create)),
        embeddings=SimpleNamespace(create=emb_create))


def _fake_anthropic(text="hi there"):
    def create(**kw):
        return SimpleNamespace(content=[
            SimpleNamespace(type="text", text=text),
            SimpleNamespace(type="other", text="IGNORED"),
        ])

    return SimpleNamespace(messages=SimpleNamespace(create=create))


# --- provider adapters -------------------------------------------------------
def test_openai_compatible_chat_and_embed():
    p = OpenAICompatibleProvider("http://x", "k", client=_fake_oai(content="ok", vectors=[[1, 2]]))
    assert p.chat("s", "u", model="m") == "ok"
    assert p.embed(["a"], model="e") == [[1, 2]]


def test_anthropic_chat_joins_text_blocks_only():
    p = AnthropicProvider(None, "k", client=_fake_anthropic("answer"))
    assert p.chat("s", "u", model="claude") == "answer"  # 'other' block excluded


def test_anthropic_embed_unsupported():
    p = AnthropicProvider(None, "k", client=_fake_anthropic())
    with pytest.raises(EmbeddingUnsupported):
        p.embed(["a"], model="claude")


def test_build_provider_unknown_kind():
    with pytest.raises(ValueError):
        build_provider("mystery", "http://x", "k")


# --- hub ---------------------------------------------------------------------
def _hub_with_fake():
    calls = {"chat": [], "embed": []}

    class FakeProvider:
        def chat(self, s, u, *, model, temperature=0.0):
            calls["chat"].append(model)
            return f"chat::{model}"

        def embed(self, texts, *, model):
            calls["embed"].append(model)
            return [[9.0] for _ in texts]

    fake = FakeProvider()
    specs = [
        ModelSpec(id="chatA", provider="openai_compatible", chat_model="A-1"),
        ModelSpec(id="chatB", provider="anthropic", chat_model="B-1"),
        ModelSpec(id="emb", provider="openai_compatible", embedding_model="E-1"),
    ]
    hub = ModelHub(specs, default_chat="chatA", default_embedding="emb",
                   provider_builder=lambda *a, **k: fake)
    return hub, calls


def test_list_models_marks_default_and_capabilities():
    hub, _ = _hub_with_fake()
    rows = {m["id"]: m for m in hub.list_models()}
    assert rows["chatA"]["is_default_chat"] is True
    assert rows["chatA"]["can_chat"] and not rows["chatA"]["can_embed"]
    assert rows["emb"]["can_embed"] and not rows["emb"]["can_chat"]


def test_chat_uses_selected_model_then_default():
    hub, calls = _hub_with_fake()
    assert hub.chat("s", "u", model_id="chatB") == "chat::B-1"
    assert hub.chat("s", "u") == "chat::A-1"                 # default
    assert calls["chat"] == ["B-1", "A-1"]


def test_chat_unknown_model_raises():
    hub, _ = _hub_with_fake()
    with pytest.raises(KeyError):
        hub.chat("s", "u", model_id="nope")


def test_chat_on_embedding_only_model_raises():
    hub, _ = _hub_with_fake()
    with pytest.raises(ValueError):
        hub.chat("s", "u", model_id="emb")


def test_embed_ignores_chat_pick_uses_fixed_embedding():
    hub, calls = _hub_with_fake()
    # even if a chat model_id is passed, embed must use the deploy-time embedding model
    hub.embed(["x", "y"], model_id="chatB")
    assert calls["embed"] == ["E-1"]


# --- registry file -----------------------------------------------------------
def test_load_registry_from_shipped_yaml():
    hub = load_registry()  # config/models.yaml
    ids = {m["id"] for m in hub.list_models()}
    assert {"fpt-deepseek", "fpt-embed", "ollama-local"} <= ids
    assert hub.default_chat_id == "fpt-deepseek"
    assert hub.default_embedding_id == "fpt-embed"


# --- llm facade delegates to the hub -----------------------------------------
def test_llm_facade_delegates_to_active_hub():
    hub, calls = _hub_with_fake()
    hubmod.set_hub(hub)
    try:
        assert llm.chat("s", "u", model="chatB") == "chat::B-1"
        assert llm.embed(["z"]) == [[9.0]]
        assert calls["embed"] == ["E-1"]
    finally:
        hubmod.set_hub(None)  # reset singleton

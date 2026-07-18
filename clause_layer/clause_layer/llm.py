"""LLM facade — delegates to the model-hub (see ``modelhub/``).

Kept as a thin, stable surface so callers (``extract/frame.py`` → ``chat_json``,
``store.py`` → ``embed``) and tests (which inject ``chat_fn``/``chat_json``) don't
change. The actual backend — FPT, OpenAI, a local Ollama/vLLM model, Anthropic —
is chosen from ``config/models.yaml`` at deploy time and per-request at runtime.

``model_id`` (optional) selects a registered CHAT model; omit it for the default.
Embeddings always use the deploy-time-fixed embedding model (the index is built
with one embedding space).
"""
from __future__ import annotations

import json
import re

try:  # tự nạp .env nếu có (tiện cho dev; test inject chat_fn nên không cần)
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
except ImportError:
    pass

DEFAULT_BASE_URL = "https://mkp-api.fptcloud.com"  # kept for reference/back-compat


def chat(system: str, user: str, *, model: str | None = None, temperature: float = 0.0) -> str:
    """Chat completion via the active/selected model. ``model`` = a hub model_id."""
    from .modelhub import get_hub

    return get_hub().chat(system, user, model_id=model, temperature=temperature)


def embed(texts: list[str], *, model: str | None = None) -> list[list[float]]:
    """Embed via the deploy-time embedding model (``model`` normally left None)."""
    from .modelhub import get_hub

    return get_hub().embed(texts, model_id=model)


def parse_json(text: str) -> dict:
    """Bóc JSON từ output LLM một cách bền: bỏ ```fences```, lấy khối {…} đầu tiên."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.MULTILINE).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, flags=re.DOTALL)
        if not m:
            raise ValueError(f"Không tìm thấy JSON trong output LLM: {text[:200]}")
        return json.loads(m.group(0))


def chat_json(system: str, user: str, *, model: str | None = None) -> dict:
    """Gọi LLM và ép parse JSON (structured output qua prompt + parse bền)."""
    return parse_json(chat(system, user, model=model))

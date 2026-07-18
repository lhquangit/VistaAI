"""LLM client — FPT AI Inference (OpenAI-compatible).

Docs: https://ai-docs.fptcloud.com/api-reference/ai-marketplace
  base_url = https://mkp-api.fptcloud.com  · auth = Bearer  · endpoint /chat/completions

Cấu hình qua .env:
  FPT_API_KEY   (bắt buộc)
  FPT_BASE_URL  (mặc định https://mkp-api.fptcloud.com)
  FPT_MODEL     (id model, vd 'SaoLa-Llama3.1-planner' — lấy từ dashboard FPT)

Mọi hàm nhận `chat_fn` injectable → test offline không cần API key.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache

try:  # tự nạp .env nếu có (tiện cho dev; test inject chat_fn nên không cần)
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
except ImportError:
    pass

DEFAULT_BASE_URL = "https://mkp-api.fptcloud.com"


@lru_cache(maxsize=1)
def _client():
    from openai import OpenAI  # import trễ để test injectable không cần key
    key = os.environ.get("FPT_API_KEY")
    if not key:
        raise RuntimeError("Thiếu FPT_API_KEY trong môi trường (.env).")
    return OpenAI(api_key=key, base_url=os.getenv("FPT_BASE_URL", DEFAULT_BASE_URL))


def chat(system: str, user: str, *, model: str | None = None, temperature: float = 0.0) -> str:
    """Gọi FPT chat/completions, trả nội dung text."""
    mdl = model or os.environ.get("FPT_MODEL")
    if not mdl:
        raise RuntimeError("Thiếu FPT_MODEL trong môi trường (.env).")
    resp = _client().chat.completions.create(
        model=mdl,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=temperature,
        stream=False,
    )
    return resp.choices[0].message.content or ""


def embed(texts: list[str], *, model: str | None = None) -> list[list[float]]:
    """Nhúng danh sách text qua FPT embeddings (mặc định Vietnamese_Embedding)."""
    mdl = model or os.environ.get("FPT_EMBEDDING_MODEL", "Vietnamese_Embedding")
    resp = _client().embeddings.create(model=mdl, input=texts)
    return [d.embedding for d in resp.data]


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

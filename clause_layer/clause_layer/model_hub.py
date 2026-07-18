from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


def _parse_json_content(content: str) -> dict[str, Any]:
    value = content.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if lines and lines[0].strip().lower() in {"```", "```json"}:
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        value = "\n".join(lines).strip()
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("Model Hub structured response must be an object")
    return parsed


class FptStructuredModelHub:
    """Application-owned structured-output boundary for FPT model traffic."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://mkp-api.fptcloud.com",
        model: str = "SaoLa3.1-medium",
        timeout_seconds: float = 300,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_env_file(cls, path: Path) -> "FptStructuredModelHub":
        values = _read_env(path)
        return cls(
            api_key=values["API_KEY"],
            base_url=values.get(
                "FPT_API_BASE_URL",
                "https://mkp-api.fptcloud.com",
            ),
            model=values.get("FPT_LLM_MODEL", "SaoLa3.1-medium"),
        )

    def complete_json(
        self,
        *,
        purpose: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": purpose.replace("-", "_"),
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout_seconds,
        )
        if response.status_code >= 400:
            # Some FPT models reject strict xgrammar schemas. The request still
            # stays inside ModelHub and falls back to JSON-object mode.
            payload["response_format"] = {"type": "json_object"}
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=self.timeout_seconds,
            )
        response.raise_for_status()
        body = response.json()
        content = body["choices"][0]["message"].get("content", "")
        if not isinstance(content, str):
            raise ValueError("Model Hub response content is not text")
        return _parse_json_content(content)


class TraceReplayModelHub:
    """Replay captured per-Article responses for deterministic audit runs."""

    def __init__(
        self,
        responses: dict[tuple[str, str], dict[str, Any]],
    ) -> None:
        self.responses = responses

    @classmethod
    def from_trace(cls, path: Path) -> "TraceReplayModelHub":
        payload = json.loads(path.read_text(encoding="utf-8"))
        responses: dict[tuple[str, str], dict[str, Any]] = {}
        for document in payload:
            document_code = document["document_code"]
            for article in document.get("article_responses", []):
                responses[(document_code, article["article_no"])] = article
        return cls(responses)

    def complete_json(
        self,
        *,
        purpose: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        del purpose, schema
        prompt = messages[-1]["content"]
        document = re.search(
            r"thông tư nguồn code:\s*(\S+)",
            prompt,
            re.IGNORECASE,
        )
        article = re.search(r"^Điều:\s*(\S+)", prompt, re.MULTILINE)
        if not document or not article:
            raise ValueError("Replay prompt lacks document/article routing")
        entry = self.responses[(document.group(1), article.group(1))]
        if "REPAIR REQUIRED:" in prompt:
            return entry.get("repair_response") or entry["model_response"]
        return entry["model_response"]


class ContentRewriteReplayModelHub:
    """Replay accepted full-unit rewrites and call a live hub only for misses."""

    def __init__(
        self,
        responses: dict[tuple[str, str], dict[str, Any]],
        *,
        fallback: FptStructuredModelHub | None = None,
    ) -> None:
        self.responses = responses
        self.fallback = fallback

    @classmethod
    def from_trace(
        cls,
        path: Path,
        *,
        fallback: FptStructuredModelHub | None = None,
    ) -> "ContentRewriteReplayModelHub":
        payload = json.loads(path.read_text(encoding="utf-8"))
        responses: dict[tuple[str, str], dict[str, Any]] = {}
        for item in payload:
            if (
                item.get("status") != "REWRITTEN"
                or not item.get("model_response")
                or not item.get("resolved_unit_key")
                or not item.get("original_version_id")
            ):
                continue
            responses[
                (
                    item["resolved_unit_key"],
                    item["original_version_id"],
                )
            ] = item["model_response"]
        return cls(responses, fallback=fallback)

    def complete_json(
        self,
        *,
        purpose: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        prompt = messages[-1]["content"]
        if purpose == "legal_content_rewrite":
            unit = re.search(
                r"Mã đơn vị phải tạo phiên bản:\s*(\S+)",
                prompt,
            )
            version = re.search(
                r"Version hiện hành:\s*(\S+)",
                prompt,
            )
            if unit and version:
                replay = self.responses.get(
                    (unit.group(1), version.group(1))
                )
                if replay is not None:
                    return replay
        if self.fallback is not None:
            return self.fallback.complete_json(
                purpose=purpose,
                messages=messages,
                schema=schema,
            )
        raise ValueError(
            "Không có kết quả tạo nội dung hợp lệ để replay cho request này"
        )

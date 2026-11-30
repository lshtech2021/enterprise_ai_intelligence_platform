"""OpenAI-compatible chat helper with fake mode for tests."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx


def _openai_compatible_url(base: str, path: str) -> str:
    root = base.rstrip("/")
    suffix = path.lstrip("/")
    if root.endswith("/v1"):
        return f"{root}/{suffix}"
    return f"{root}/v1/{suffix}"


def should_use_fake_llm(
    *,
    api_key: str | None = None,
    fake_flag: bool | None = None,
) -> bool:
    """True when EAIP_FAKE_LLM is set or no API key is configured."""
    if fake_flag is True:
        return True
    env = os.environ.get("EAIP_FAKE_LLM", "").strip().lower()
    if env in {"1", "true", "yes", "on"}:
        return True
    if fake_flag is False and api_key:
        return False
    return not bool(api_key and str(api_key).strip())


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    base_url: str = "http://localhost:4000",
    api_key: str = "",
    model: str = "gpt-4o-mini",
    fake: bool | None = None,
    temperature: float = 0.2,
) -> str:
    """
    Return assistant content from a custom OpenAI-compatible endpoint, or a fake reply.

    ``base_url``, ``api_key``, and ``model`` are expected to come from Settings
    (``llm_api_base``, ``llm_api_key``, ``llm_model``).
    """
    if should_use_fake_llm(api_key=api_key, fake_flag=fake):
        return _fake_completion(messages)

    url = _openai_compatible_url(base_url, "chat/completions")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("LLM returned no choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str):
        raise RuntimeError("LLM returned empty content")
    return content


def _fake_completion(messages: list[dict[str, str]]) -> str:
    """Template-based synthesis used when no API key / EAIP_FAKE_LLM=1."""
    user_text = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            user_text = msg.get("content") or ""
            break
    # Prefer structured JSON when the prompt asks for a report.
    if "JSON" in user_text or "report" in user_text.lower():
        return json.dumps(
            {
                "title": "Research Report",
                "summary": "Synthesized from retrieved evidence (fake LLM).",
                "sections": [
                    {
                        "heading": "Findings",
                        "body": "Evidence was retrieved and summarized without an external LLM.",
                    }
                ],
            }
        )
    return f"[fake-llm] {user_text[:500]}"

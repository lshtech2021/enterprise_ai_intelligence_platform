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


def _provider_error_detail(response: httpx.Response) -> str:
    """Extract the provider's error message so a 4xx is diagnosable."""
    text = response.text.strip()
    try:
        body = response.json()
    except ValueError:
        return text[:1000] or "<empty response body>"
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            parts = [error.get("code") or error.get("type"), error.get("message")]
            detail = ": ".join(str(part) for part in parts if part)
            if detail:
                return detail[:1000]
        for key in ("message", "code", "error"):
            value = body.get(key)
            if isinstance(value, str) and value:
                return value[:1000]
    return text[:1000] or "<empty response body>"


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    base_url: str = "http://localhost:4000",
    api_key: str = "",
    model: str = "gpt-4o-mini",
    fake: bool | None = None,
    temperature: float = 0.2,
    thinking: str | None = None,
    user: str | None = None,
    metadata: dict[str, Any] | None = None,
    client: httpx.AsyncClient | None = None,
) -> str:
    """
    Return assistant content from a custom OpenAI-compatible endpoint, or a fake reply.

    ``base_url``, ``api_key``, and ``model`` are expected to come from Settings
    (``llm_api_base``, ``llm_api_key``, ``llm_model``). ``thinking`` is the
    DeepSeek-style ``thinking.type`` switch ("enabled"/"disabled"); leave it
    unset for providers that do not support that parameter.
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
    if thinking:
        payload["thinking"] = {"type": thinking}
    # PRD §5.4 tenant attribution for LiteLLM budgets / Langfuse.
    if user:
        payload["user"] = user
    if metadata:
        payload["metadata"] = metadata

    owned_client = client is None
    http = client or httpx.AsyncClient(timeout=60.0)
    try:
        response = await http.post(url, headers=headers, json=payload)
    finally:
        if owned_client:
            await http.aclose()
    if response.is_error:
        raise RuntimeError(
            f"LLM request failed: HTTP {response.status_code} from {url} "
            f"(model={model!r}): {_provider_error_detail(response)}"
        )
    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("LLM returned no choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str):
        raise RuntimeError("LLM returned empty content")
    try:
        from eaip_api.observability.langfuse_client import trace_llm_generation

        trace_llm_generation(
            name="research.synthesize",
            user_id=user,
            metadata=metadata,
            input_payload=messages,
            output=content,
            model=model,
        )
    except Exception:
        pass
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

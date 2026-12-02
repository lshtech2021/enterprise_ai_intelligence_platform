"""Langfuse client is a silent no-op without credentials."""

from __future__ import annotations

import os

from eaip_api.observability.langfuse_client import (
    get_langfuse,
    langfuse_enabled,
    record_eval_score,
    reset_langfuse_client,
    trace_llm_generation,
)


def test_langfuse_disabled_without_keys(monkeypatch) -> None:
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    reset_langfuse_client()
    assert langfuse_enabled() is False
    assert get_langfuse() is None


def test_record_and_trace_noop_without_client(monkeypatch) -> None:
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    reset_langfuse_client()
    record_eval_score(name="citation", item_id="q1", value=1.0)
    trace_llm_generation(
        name="agent",
        user_id="u1",
        metadata={"tenant_id": "t"},
        input_payload={"q": "hi"},
        output="hello",
        model="fake",
    )


def test_langfuse_enabled_requires_both_keys(monkeypatch) -> None:
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    reset_langfuse_client()
    assert langfuse_enabled() is False
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    assert langfuse_enabled() is True
    # Avoid real network init in CI even if keys look set.
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    reset_langfuse_client()
    assert os.environ.get("LANGFUSE_PUBLIC_KEY") == ""

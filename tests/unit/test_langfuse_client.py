"""Langfuse client is a silent no-op without credentials."""

from __future__ import annotations

import os
from unittest.mock import MagicMock

from eaip_api.observability.langfuse_client import (
    get_langfuse,
    langfuse_enabled,
    record_eval_score,
    reset_langfuse_client,
    trace_llm_generation,
    trace_rag_retrieve,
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
    trace_rag_retrieve(
        user_id="u1",
        trace_id="tr-1",
        metadata={"tenant_id": "t"},
        stages={"total": {"duration_ms": 1.0, "returned": 0}},
        input_query="q",
        output_hits=[],
    )


def test_trace_rag_retrieve_emits_spans_when_client_present(monkeypatch) -> None:
    span = MagicMock()
    trace = MagicMock()
    trace.span.return_value = span
    client = MagicMock()
    client.trace.return_value = trace
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    reset_langfuse_client()
    monkeypatch.setattr(
        "eaip_api.observability.langfuse_client.get_langfuse",
        lambda: client,
    )

    stages = {
        "embed": {"duration_ms": 1.0, "ok": True},
        "total": {"duration_ms": 5.0, "returned": 1},
    }
    trace_rag_retrieve(
        user_id="u1",
        trace_id="tr-rag",
        metadata={"tenant_id": "t"},
        stages=stages,
        input_query="net sales",
        output_hits=[{"chunk_id": "c1", "score": 0.9}],
    )

    client.trace.assert_called_once()
    kwargs = client.trace.call_args.kwargs
    assert kwargs["name"] == "rag.retrieve"
    assert kwargs["id"] == "tr-rag"
    assert kwargs["input"] == {"query": "net sales"}
    assert trace.span.call_count == 2
    client.flush.assert_called_once()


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

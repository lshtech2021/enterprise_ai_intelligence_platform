"""Langfuse client wrapper — no-op when credentials are unset (CI-safe)."""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

_client: Any | None = None
_init_attempted = False


def langfuse_enabled() -> bool:
    public = (os.environ.get("LANGFUSE_PUBLIC_KEY") or "").strip()
    secret = (os.environ.get("LANGFUSE_SECRET_KEY") or "").strip()
    return bool(public and secret)


def get_langfuse() -> Any | None:
    """Return a Langfuse client or None when unconfigured/unavailable."""
    global _client, _init_attempted
    if _client is not None:
        return _client
    if _init_attempted:
        return None
    _init_attempted = True
    if not langfuse_enabled():
        return None
    try:
        from langfuse import Langfuse  # type: ignore[import-untyped]

        _client = Langfuse(
            public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
            secret_key=os.environ["LANGFUSE_SECRET_KEY"],
            host=os.environ.get("LANGFUSE_HOST") or "https://cloud.langfuse.com",
        )
        return _client
    except Exception:
        logger.debug("Langfuse client init failed", exc_info=True)
        return None


def record_eval_score(
    *,
    name: str,
    item_id: str,
    value: float,
    comment: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Record an EVAL-01 score. Silent no-op without Langfuse credentials."""
    client = get_langfuse()
    if client is None:
        return
    try:
        trace = client.trace(name=f"eval:{name}", id=item_id, metadata=metadata or {})
        trace.score(name=name, value=value, comment=comment)
        client.flush()
    except Exception:
        logger.debug("Langfuse score failed", exc_info=True)


def trace_llm_generation(
    *,
    name: str,
    user_id: str | None,
    metadata: dict[str, Any] | None,
    input_payload: Any,
    output: str,
    model: str,
) -> None:
    """Attach an LLM generation span when Langfuse is configured."""
    client = get_langfuse()
    if client is None:
        return
    try:
        trace = client.trace(
            name=name,
            user_id=user_id,
            metadata=metadata or {},
        )
        trace.generation(
            name=name,
            model=model,
            input=input_payload,
            output=output,
            metadata=metadata or {},
        )
        client.flush()
    except Exception:
        logger.debug("Langfuse generation trace failed", exc_info=True)


def trace_rag_retrieve(
    *,
    name: str = "rag.retrieve",
    user_id: str | None,
    trace_id: str | None,
    metadata: dict[str, Any] | None,
    stages: dict[str, Any],
    input_query: str,
    output_hits: list[dict[str, Any]],
) -> None:
    """Record hybrid retrieve (+ optional rerank) stage timings in Langfuse."""
    client = get_langfuse()
    if client is None:
        return
    try:
        meta = dict(metadata or {})
        meta["stages"] = stages
        kwargs: dict[str, Any] = {
            "name": name,
            "user_id": user_id,
            "metadata": meta,
            "input": {"query": input_query},
            "output": output_hits,
        }
        if trace_id:
            kwargs["id"] = trace_id
        trace = client.trace(**kwargs)
        for stage_name, stage_meta in stages.items():
            if not isinstance(stage_meta, dict):
                continue
            span = trace.span(
                name=f"rag.{stage_name}",
                metadata=stage_meta,
            )
            if hasattr(span, "end"):
                span.end()
        client.flush()
    except Exception:
        logger.debug("Langfuse RAG retrieve trace failed", exc_info=True)


def reset_langfuse_client() -> None:
    """Test helper to clear cached client."""
    global _client, _init_attempted
    _client = None
    _init_attempted = False

"""Cohere/LiteLLM-compatible /v1/rerank client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from eaip_api.providers.rerank import rerank_documents
from eaip_api.settings import Settings


@pytest.mark.asyncio
async def test_rerank_documents_orders_by_relevance_score() -> None:
    settings = Settings(
        rerank_enabled=True,
        rerank_model="rerank-english-v3.0",
        llm_api_base="http://litellm:4000",
        llm_api_key="test-key",
    )
    response = MagicMock()
    response.is_error = False
    response.json.return_value = {
        "results": [
            {"index": 2, "relevance_score": 0.95},
            {"index": 0, "relevance_score": 0.4},
            {"index": 1, "relevance_score": 0.1},
        ]
    }
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.aclose = AsyncMock()

    with patch("eaip_api.providers.rerank.httpx.AsyncClient", return_value=client):
        ranked = await rerank_documents(
            "net sales",
            ["a", "b", "c"],
            top_n=2,
            settings=settings,
        )

    assert ranked == [(2, 0.95), (0, 0.4)]
    call_kwargs = client.post.await_args
    assert call_kwargs.args[0].endswith("/v1/rerank")
    payload = call_kwargs.kwargs["json"]
    assert payload["model"] == "rerank-english-v3.0"
    assert payload["query"] == "net sales"
    assert payload["documents"] == ["a", "b", "c"]
    assert payload["top_n"] == 2


@pytest.mark.asyncio
async def test_rerank_documents_returns_none_on_timeout() -> None:
    settings = Settings(
        rerank_enabled=True,
        llm_api_base="http://litellm:4000",
        llm_api_key="test-key",
    )
    client = AsyncMock()
    client.post = AsyncMock(side_effect=httpx.TimeoutException("timed out"))
    client.aclose = AsyncMock()

    with patch("eaip_api.providers.rerank.httpx.AsyncClient", return_value=client):
        ranked = await rerank_documents(
            "q",
            ["only"],
            top_n=1,
            settings=settings,
        )

    assert ranked is None


@pytest.mark.asyncio
async def test_rerank_skipped_when_disabled() -> None:
    settings = Settings(rerank_enabled=False, llm_api_key="test-key")
    ranked = await rerank_documents("q", ["a"], top_n=1, settings=settings)
    assert ranked is None

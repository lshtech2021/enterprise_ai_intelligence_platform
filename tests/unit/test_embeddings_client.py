"""Embedding client: batching, dimensions, ordering, and provider errors."""

import json
from typing import Any

import httpx
import pytest
from eaip_api.providers.embeddings import embed_texts
from eaip_api.settings import Settings


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "llm_api_key": "sk-test",
        "fake_embeddings": False,
        "embedding_api_base": "https://embed.example/v1",
        "embedding_api_key": "sk-embed",
        "embedding_model": "text-embedding-v4",
        "embedding_dim": 1536,
        "embedding_batch_size": 2,
        "embedding_send_dimensions": True,
    }
    values.update(overrides)
    return Settings(**values)


def _embedding_handler(requests: list[dict[str, Any]]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests.append(payload)
        inputs = payload["input"]
        rows = [
            {"index": index, "embedding": [float(ord(text))] * 1536}
            for index, text in enumerate(inputs)
        ]
        # Out-of-order rows are legal; the client must sort by index.
        return httpx.Response(200, json={"data": list(reversed(rows))})

    return httpx.MockTransport(handler)


async def test_embed_texts_batches_and_preserves_order() -> None:
    requests: list[dict[str, Any]] = []
    transport = _embedding_handler(requests)

    async with httpx.AsyncClient(transport=transport) as client:
        vectors = await embed_texts(["a", "b", "c"], settings=_settings(), client=client)

    assert [payload["input"] for payload in requests] == [["a", "b"], ["c"]]
    assert all(payload["dimensions"] == 1536 for payload in requests)
    assert vectors == [
        [97.0] * 1536,
        [98.0] * 1536,
        [99.0] * 1536,
    ]


async def test_embed_texts_can_omit_dimensions() -> None:
    requests: list[dict[str, Any]] = []
    transport = _embedding_handler(requests)

    async with httpx.AsyncClient(transport=transport) as client:
        await embed_texts(
            ["a", "b", "c"],
            settings=_settings(embedding_send_dimensions=False),
            client=client,
        )

    assert all("dimensions" not in payload for payload in requests)


async def test_embed_texts_reports_provider_error_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "error": {
                    "code": "InvalidParameter",
                    "message": "batch size must not be larger than 10",
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError) as excinfo:
            await embed_texts(["a", "b", "c"], settings=_settings(), client=client)

    message = str(excinfo.value)
    assert "HTTP 400" in message
    assert "InvalidParameter" in message
    assert "batch size must not be larger than 10" in message


async def test_embed_texts_rejects_dimension_not_matching_pgvector() -> None:
    with pytest.raises(RuntimeError, match=r"vector\(1536\)"):
        await embed_texts(["a"], settings=_settings(embedding_dim=1024))


async def test_embed_texts_rejects_dimension_mismatch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [0.1, 0.2, 0.3]}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match="dimension mismatch"):
            await embed_texts(["a"], settings=_settings(), client=client)

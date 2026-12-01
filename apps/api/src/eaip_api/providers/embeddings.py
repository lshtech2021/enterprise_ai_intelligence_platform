"""Embedding helpers: OpenAI-compatible gateway or deterministic fake unit vectors."""

from __future__ import annotations

import hashlib
import math
import os
from collections.abc import Sequence

import httpx

from eaip_api.settings import Settings, get_settings, openai_compatible_url

# Keep in sync with document_chunks.embedding (vector(1536)).
EMBEDDING_DIM = 1536


def should_use_fake_embeddings(settings: Settings | None = None) -> bool:
    cfg = settings or get_settings()
    if cfg.fake_embeddings:
        return True
    if not cfg.resolved_embedding_api_key:
        return True
    flag = os.environ.get("EAIP_FAKE_EMBEDDINGS", "").strip().lower()
    return flag in {"1", "true", "yes", "on"}


def fake_embed(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic hash-based unit vector (dim=1536 by default)."""
    if dim <= 0:
        raise ValueError("dim must be positive")
    values: list[float] = []
    seed = hashlib.sha256(text.encode("utf-8")).digest()
    while len(values) < dim:
        seed = hashlib.sha256(seed).digest()
        for offset in range(0, len(seed), 4):
            if len(values) >= dim:
                break
            n = int.from_bytes(seed[offset : offset + 4], "big")
            values.append((n / 0xFFFFFFFF) * 2.0 - 1.0)
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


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


async def _embed_batch(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    cfg: Settings,
    batch: list[str],
) -> list[list[float]]:
    payload: dict[str, object] = {
        "model": cfg.embedding_model,
        "input": batch,
    }
    if cfg.embedding_send_dimensions:
        payload["dimensions"] = cfg.embedding_dim

    response = await client.post(url, headers=headers, json=payload)
    if response.is_error:
        raise RuntimeError(
            f"Embedding request failed: HTTP {response.status_code} from {url} "
            f"(model={cfg.embedding_model!r}, inputs={len(batch)}): "
            f"{_provider_error_detail(response)}"
        )

    try:
        rows = response.json()["data"]
        ordered = sorted(rows, key=lambda row: int(row["index"]))
        vectors = [list(row["embedding"]) for row in ordered]
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(
            f"Embedding provider returned an unexpected response "
            f"(model={cfg.embedding_model!r}): {response.text[:1000]!r}"
        ) from exc

    if len(vectors) != len(batch):
        raise RuntimeError(
            f"Embedding provider returned {len(vectors)} vectors for {len(batch)} inputs "
            f"(model={cfg.embedding_model!r})"
        )
    for vector in vectors:
        if len(vector) != cfg.embedding_dim:
            raise RuntimeError(
                f"Embedding dimension mismatch: model {cfg.embedding_model!r} returned "
                f"{len(vector)} values, but EMBEDDING_DIM={cfg.embedding_dim}. "
                "The document_chunks.embedding column is vector(1536); set "
                "EMBEDDING_DIM to the model's output size or enable the provider's "
                "dimensions parameter (EMBEDDING_SEND_DIMENSIONS=1)."
            )
    return vectors


async def embed_texts(
    texts: Sequence[str],
    settings: Settings | None = None,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[list[float]]:
    """
    Embed texts via the configured OpenAI-compatible endpoint, or fake vectors.

    Inputs are sent in batches because hosted providers cap the number of
    inputs per request (Alibaba Model Studio text-embedding-v4 allows 10).
    Reads endpoint / model / API key from Settings (embedding_* with LLM fallback).
    """
    if not texts:
        return []
    cfg = settings or get_settings()
    if cfg.embedding_dim != EMBEDDING_DIM:
        raise RuntimeError(
            f"EMBEDDING_DIM={cfg.embedding_dim} does not match the "
            f"document_chunks.embedding column (vector({EMBEDDING_DIM})). "
            f"Set EMBEDDING_DIM={EMBEDDING_DIM} and make the embedding model "
            f"return {EMBEDDING_DIM} values."
        )
    if should_use_fake_embeddings(cfg):
        return [fake_embed(t, dim=EMBEDDING_DIM) for t in texts]

    url = openai_compatible_url(cfg.resolved_embedding_api_base, "embeddings")
    headers = {
        "Authorization": f"Bearer {cfg.resolved_embedding_api_key}",
        "Content-Type": "application/json",
    }
    owned_client = client is None
    http = client or httpx.AsyncClient(timeout=60.0)
    vectors: list[list[float]] = []
    try:
        for start in range(0, len(texts), cfg.embedding_batch_size):
            batch = list(texts[start : start + cfg.embedding_batch_size])
            vectors.extend(await _embed_batch(http, url, headers, cfg, batch))
    finally:
        if owned_client:
            await http.aclose()
    return vectors

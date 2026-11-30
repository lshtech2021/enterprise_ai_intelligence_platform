"""Embedding helpers: OpenAI-compatible gateway or deterministic fake unit vectors."""

from __future__ import annotations

import hashlib
import math
import os
from typing import Sequence

import httpx

from eaip_api.settings import Settings, get_settings, openai_compatible_url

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


async def embed_texts(
    texts: Sequence[str],
    settings: Settings | None = None,
) -> list[list[float]]:
    """
    Embed texts via the configured OpenAI-compatible endpoint, or fake vectors.

    Reads endpoint / model / API key from Settings (embedding_* with LLM fallback).
    """
    if not texts:
        return []
    cfg = settings or get_settings()
    dim = cfg.embedding_dim or EMBEDDING_DIM
    if should_use_fake_embeddings(cfg):
        return [fake_embed(t, dim=dim) for t in texts]

    url = openai_compatible_url(cfg.resolved_embedding_api_base, "embeddings")
    headers = {
        "Authorization": f"Bearer {cfg.resolved_embedding_api_key}",
        "Content-Type": "application/json",
    }
    payload = {"model": cfg.embedding_model, "input": list(texts)}
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        body = response.json()
    data = sorted(body["data"], key=lambda row: row["index"])
    return [list(row["embedding"]) for row in data]

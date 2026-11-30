"""Embedding helpers: LiteLLM gateway or deterministic fake unit vectors."""

from __future__ import annotations

import hashlib
import math
import os

from eaip_api.settings import Settings, get_settings

EMBEDDING_DIM = 1536


def should_use_fake_embeddings(settings: Settings | None = None) -> bool:
    cfg = settings or get_settings()
    if cfg.fake_embeddings or not cfg.litellm_api_key:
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

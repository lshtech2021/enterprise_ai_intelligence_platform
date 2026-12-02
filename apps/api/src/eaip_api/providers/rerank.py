"""Cohere / LiteLLM-compatible document rerank client."""

from __future__ import annotations

import logging
from typing import Sequence

import httpx

from eaip_api.settings import Settings, get_settings, openai_compatible_url

logger = logging.getLogger(__name__)


async def rerank_documents(
    query: str,
    documents: Sequence[str],
    *,
    top_n: int,
    settings: Settings | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[tuple[int, float]] | None:
    """
    Rerank documents via POST /v1/rerank.

    Returns (original_index, relevance_score) ordered by score descending,
    or None when rerank is disabled / fails (caller keeps prior ranking).
    """
    cfg = settings or get_settings()
    if not cfg.rerank_enabled:
        return None
    if not documents:
        return []
    if top_n <= 0:
        return []

    api_key = cfg.resolved_rerank_api_key
    if not api_key:
        logger.warning("Rerank enabled but no API key; skipping")
        return None

    url = openai_compatible_url(cfg.resolved_rerank_api_base, "rerank")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg.rerank_model,
        "query": query,
        "documents": list(documents),
        "top_n": min(top_n, len(documents)),
    }

    owned = client is None
    http = client or httpx.AsyncClient(timeout=cfg.rerank_timeout_seconds)
    try:
        response = await http.post(url, headers=headers, json=payload)
        if response.is_error:
            body = (response.text or "")[:300]
            logger.warning(
                "Rerank request failed: HTTP %s from %s: %s",
                response.status_code,
                url,
                body,
            )
            return None
        data = response.json()
        results = data.get("results")
        if not isinstance(results, list):
            logger.warning("Rerank response missing results list")
            return None
        ranked: list[tuple[int, float]] = []
        for row in results:
            if not isinstance(row, dict):
                continue
            try:
                idx = int(row["index"])
                score = float(row["relevance_score"])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= idx < len(documents):
                ranked.append((idx, score))
        if not ranked:
            logger.warning("Rerank response had no usable results")
            return None
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked[: payload["top_n"]]
    except Exception:
        logger.warning("Rerank request failed; falling back to prior ranking", exc_info=True)
        return None
    finally:
        if owned:
            await http.aclose()

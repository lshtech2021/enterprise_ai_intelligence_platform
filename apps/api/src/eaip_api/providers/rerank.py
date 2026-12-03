"""Document rerank clients: LiteLLM/Cohere (/v1/rerank) and HuggingFace TEI (/rerank)."""

from __future__ import annotations

import logging
from typing import Any, Sequence

import httpx

from eaip_api.settings import Settings, get_settings, openai_compatible_url

logger = logging.getLogger(__name__)


def _tei_rerank_url(base: str) -> str:
    root = base.rstrip("/")
    if root.endswith("/rerank"):
        return root
    return f"{root}/rerank"


def _parse_http_results(
    data: Any,
    *,
    n_docs: int,
    top_n: int,
) -> list[tuple[int, float]] | None:
    if not isinstance(data, dict):
        logger.warning("Rerank response missing results object")
        return None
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
        if 0 <= idx < n_docs:
            ranked.append((idx, score))
    if not ranked:
        logger.warning("Rerank response had no usable results")
        return None
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked[:top_n]


def _parse_tei_results(
    data: Any,
    *,
    n_docs: int,
    top_n: int,
) -> list[tuple[int, float]] | None:
    # TEI returns a bare list: [{"index": 0, "score": 0.9}, ...]
    results = data if isinstance(data, list) else None
    if results is None and isinstance(data, dict):
        maybe = data.get("results")
        if isinstance(maybe, list):
            results = maybe
    if not isinstance(results, list):
        logger.warning("TEI rerank response missing results list")
        return None
    ranked: list[tuple[int, float]] = []
    for row in results:
        if not isinstance(row, dict):
            continue
        try:
            idx = int(row["index"])
            score = float(row.get("score", row.get("relevance_score")))
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= idx < n_docs:
            ranked.append((idx, score))
    if not ranked:
        logger.warning("TEI rerank response had no usable results")
        return None
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked[:top_n]


async def rerank_documents(
    query: str,
    documents: Sequence[str],
    *,
    top_n: int,
    settings: Settings | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[tuple[int, float]] | None:
    """
    Rerank documents via HTTP (Cohere/LiteLLM) or TEI native /rerank.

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

    provider = (cfg.rerank_provider or "http").strip().lower()
    api_key = cfg.resolved_rerank_api_key
    top = min(top_n, len(documents))

    if provider == "tei":
        base = cfg.resolved_rerank_api_base
        if not base:
            logger.warning("TEI rerank enabled but RERANK_API_BASE is empty; skipping")
            return None
        url = _tei_rerank_url(base)
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload: dict[str, Any] = {
            "query": query,
            "texts": list(documents),
        }
        parse = _parse_tei_results
    else:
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
            "top_n": top,
        }
        parse = _parse_http_results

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
        return parse(response.json(), n_docs=len(documents), top_n=top)
    except Exception:
        logger.warning("Rerank request failed; falling back to prior ranking", exc_info=True)
        return None
    finally:
        if owned:
            await http.aclose()

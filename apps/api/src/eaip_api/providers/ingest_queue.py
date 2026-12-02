"""Async ingest job queue helpers (Valkey when available, else in-process)."""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from eaip_api.settings import Settings, get_settings

logger = logging.getLogger(__name__)


def _redis_client(settings: Settings):
    try:
        import redis  # type: ignore[import-untyped]
    except ImportError:
        return None
    url = (settings.valkey_url or "").strip()
    if not url:
        return None
    try:
        return redis.Redis.from_url(url, decode_responses=True)
    except Exception:
        logger.debug("Valkey unavailable for ingest queue", exc_info=True)
        return None


def job_key(job_id: str) -> str:
    return f"eaip:ingest:{job_id}"


def set_job_status(
    job_id: str,
    *,
    status: str,
    document_id: UUID | str | None = None,
    error: str | None = None,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    client = _redis_client(cfg)
    payload: dict[str, Any] = {"status": status}
    if document_id is not None:
        payload["document_id"] = str(document_id)
    if error:
        payload["error"] = error
    if client is None:
        return
    try:
        client.set(job_key(job_id), json.dumps(payload), ex=86_400)
    except Exception:
        logger.debug("Failed to write ingest job status", exc_info=True)


def get_job_status(job_id: str, settings: Settings | None = None) -> dict[str, Any] | None:
    cfg = settings or get_settings()
    client = _redis_client(cfg)
    if client is None:
        return None
    try:
        raw = client.get(job_key(job_id))
        return json.loads(raw) if raw else None
    except Exception:
        logger.debug("Failed to read ingest job status", exc_info=True)
        return None

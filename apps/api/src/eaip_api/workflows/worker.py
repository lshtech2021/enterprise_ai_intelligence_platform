"""Temporal worker entrypoint for EAIP workflows."""

from __future__ import annotations

import asyncio
import logging

from eaip_api.settings import get_settings

logger = logging.getLogger(__name__)


async def run_worker() -> None:
    try:
        from temporalio.client import Client
        from temporalio.worker import Worker
    except ImportError as exc:
        raise SystemExit(
            "temporalio is required for the worker: pip install 'eaip[workflow]'"
        ) from exc

    from eaip_api.workflows.document_ingest import (
        DocumentIngestWorkflow,
        ingest_document_activity,
    )

    settings = get_settings()
    client = await Client.connect(
        settings.temporal_host,
        namespace=settings.temporal_namespace,
    )
    worker = Worker(
        client,
        task_queue=settings.temporal_task_queue,
        workflows=[DocumentIngestWorkflow],
        activities=[ingest_document_activity],
    )
    logger.info(
        "Temporal worker listening on %s / %s",
        settings.temporal_host,
        settings.temporal_task_queue,
    )
    await worker.run()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()

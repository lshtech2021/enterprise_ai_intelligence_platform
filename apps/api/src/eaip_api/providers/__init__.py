"""Knowledge, analytics, and workflow providers."""

from eaip_api.providers.analytics import PostgresSupersetAnalyticsProvider
from eaip_api.providers.chunking import TextChunk, chunk_text
from eaip_api.providers.docling_pgvector import DoclingPgVectorProvider
from eaip_api.providers.embeddings import (
    EMBEDDING_DIM,
    embed_texts,
    fake_embed,
    should_use_fake_embeddings,
)
from eaip_api.providers.workflow import (
    InMemoryWorkflowProvider,
    TemporalWorkflowProvider,
    get_workflow_provider,
)

__all__ = [
    "DoclingPgVectorProvider",
    "EMBEDDING_DIM",
    "InMemoryWorkflowProvider",
    "PostgresSupersetAnalyticsProvider",
    "TemporalWorkflowProvider",
    "TextChunk",
    "chunk_text",
    "embed_texts",
    "fake_embed",
    "get_workflow_provider",
    "should_use_fake_embeddings",
]

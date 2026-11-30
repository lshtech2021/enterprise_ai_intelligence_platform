"""Unit tests for deterministic fake embeddings (INGEST-01)."""

import math

from eaip_api.providers.embeddings import EMBEDDING_DIM, fake_embed, should_use_fake_embeddings
from eaip_api.settings import Settings, openai_compatible_url


def test_fake_embed_dimension_and_unit_norm() -> None:
    vec = fake_embed("warehouse throughput")
    assert len(vec) == EMBEDDING_DIM
    norm = math.sqrt(sum(v * v for v in vec))
    assert abs(norm - 1.0) < 1e-6


def test_fake_embed_deterministic() -> None:
    a = fake_embed("same input")
    b = fake_embed("same input")
    c = fake_embed("different input")
    assert a == b
    assert a != c


def test_should_use_fake_when_no_api_key() -> None:
    assert should_use_fake_embeddings(Settings(llm_api_key="", fake_embeddings=False)) is True


def test_should_use_fake_flag() -> None:
    assert (
        should_use_fake_embeddings(Settings(llm_api_key="sk-test", fake_embeddings=True))
        is True
    )
    assert (
        should_use_fake_embeddings(Settings(llm_api_key="sk-test", fake_embeddings=False))
        is False
    )


def test_embedding_inherits_llm_endpoint_and_key() -> None:
    cfg = Settings(
        llm_api_base="https://llm.example/v1",
        llm_api_key="sk-llm",
        embedding_api_base="",
        embedding_api_key="",
        embedding_model="text-embedding-3-small",
    )
    assert cfg.resolved_embedding_api_base == "https://llm.example/v1"
    assert cfg.resolved_embedding_api_key == "sk-llm"
    assert cfg.embedding_model == "text-embedding-3-small"


def test_embedding_can_override_endpoint_model_key() -> None:
    cfg = Settings(
        llm_api_base="https://llm.example",
        llm_api_key="sk-llm",
        embedding_api_base="https://embed.example/v1",
        embedding_api_key="sk-embed",
        embedding_model="custom-embed",
    )
    assert cfg.resolved_embedding_api_base == "https://embed.example/v1"
    assert cfg.resolved_embedding_api_key == "sk-embed"
    assert cfg.embedding_model == "custom-embed"


def test_openai_compatible_url_handles_v1_suffix() -> None:
    assert (
        openai_compatible_url("https://api.example", "embeddings")
        == "https://api.example/v1/embeddings"
    )
    assert (
        openai_compatible_url("https://api.example/v1", "chat/completions")
        == "https://api.example/v1/chat/completions"
    )

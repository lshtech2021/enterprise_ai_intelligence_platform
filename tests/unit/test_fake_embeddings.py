"""Unit tests for deterministic fake embeddings (INGEST-01)."""

import math

from eaip_api.providers.embeddings import EMBEDDING_DIM, fake_embed, should_use_fake_embeddings
from eaip_api.settings import Settings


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
    assert should_use_fake_embeddings(Settings(litellm_api_key="", fake_embeddings=False)) is True


def test_should_use_fake_flag() -> None:
    assert (
        should_use_fake_embeddings(Settings(litellm_api_key="sk-test", fake_embeddings=True))
        is True
    )
    assert (
        should_use_fake_embeddings(Settings(litellm_api_key="sk-test", fake_embeddings=False))
        is False
    )

"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def openai_compatible_url(base: str, path: str) -> str:
    """Join an OpenAI-compatible API base with a route (chat/completions, embeddings, …)."""
    root = base.rstrip("/")
    suffix = path.lstrip("/")
    if root.endswith("/v1"):
        return f"{root}/{suffix}"
    return f"{root}/v1/{suffix}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Core
    app_name: str = "eaip-api"
    debug: bool = False

    # Databases
    database_url: str = "postgresql+asyncpg://eaip_app:eaip_app@localhost:5432/eaip_core"
    analytical_ro_url: str = (
        "postgresql+asyncpg://eaip_analytics_ro:eaip_ro@localhost:5432/eaip_analytics"
    )

    # Cache / queue (Valkey — Redis protocol)
    valkey_url: str = "redis://localhost:6379/0"
    # When true, document upload returns pending and ingests in a background task.
    async_ingest: bool = Field(
        default=True,
        validation_alias=AliasChoices("EAIP_ASYNC_INGEST", "async_ingest"),
    )
    # When set (e.g. temporal:7233), use TemporalWorkflowProvider instead of in-memory.
    temporal_host: str = Field(
        default="",
        validation_alias=AliasChoices("TEMPORAL_HOST", "temporal_host"),
    )
    temporal_namespace: str = Field(
        default="default",
        validation_alias=AliasChoices("TEMPORAL_NAMESPACE", "temporal_namespace"),
    )
    temporal_task_queue: str = Field(
        default="eaip-ingest",
        validation_alias=AliasChoices("TEMPORAL_TASK_QUEUE", "temporal_task_queue"),
    )
    # Prefer Temporal for document ingest when host is configured.
    temporal_ingest: bool = Field(
        default=True,
        validation_alias=AliasChoices("EAIP_TEMPORAL_INGEST", "temporal_ingest"),
    )

    # Object storage (SeaweedFS S3)
    s3_endpoint: str = "http://localhost:8333"
    s3_access_key: str = "eaip_s3_access"
    s3_secret_key: str = "eaip_s3_secret"
    s3_bucket: str = "eaip-documents"
    s3_region: str = "us-east-1"

    # Document intelligence
    docling_base_url: str = "http://localhost:5001"
    docling_timeout_seconds: float = Field(
        default=300.0,
        validation_alias=AliasChoices("DOCLING_TIMEOUT_SECONDS", "docling_timeout_seconds"),
    )

    # Chunking (structure-aware markdown splitter)
    chunk_size: int = Field(
        default=1200,
        validation_alias=AliasChoices("CHUNK_SIZE", "chunk_size"),
    )
    chunk_overlap: int = Field(
        default=150,
        validation_alias=AliasChoices("CHUNK_OVERLAP", "chunk_overlap"),
    )

    # Hybrid retrieve: pull this many candidates per channel before RRF
    retrieve_candidate_multiplier: int = Field(
        default=3,
        validation_alias=AliasChoices(
            "RETRIEVE_CANDIDATE_MULTIPLIER",
            "retrieve_candidate_multiplier",
        ),
    )
    retrieve_rrf_k: int = Field(
        default=60,
        validation_alias=AliasChoices("RETRIEVE_RRF_K", "retrieve_rrf_k"),
    )

    # Cross-encoder rerank after RRF. Off by default.
    # provider=http → LiteLLM/Cohere POST /v1/rerank; provider=tei → TEI POST /rerank.
    rerank_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("RERANK_ENABLED", "rerank_enabled"),
    )
    rerank_provider: str = Field(
        default="http",
        validation_alias=AliasChoices("RERANK_PROVIDER", "rerank_provider"),
    )
    rerank_model: str = Field(
        default="rerank-english-v3.0",
        validation_alias=AliasChoices("RERANK_MODEL", "rerank_model"),
    )
    rerank_api_base: str = Field(
        default="",
        validation_alias=AliasChoices("RERANK_API_BASE", "rerank_api_base"),
    )
    rerank_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("RERANK_API_KEY", "rerank_api_key"),
    )
    rerank_candidates: int = Field(
        default=20,
        validation_alias=AliasChoices("RERANK_CANDIDATES", "rerank_candidates"),
    )
    rerank_timeout_seconds: float = Field(
        default=15.0,
        validation_alias=AliasChoices(
            "RERANK_TIMEOUT_SECONDS",
            "rerank_timeout_seconds",
        ),
    )

    # LLM — OpenAI-compatible custom endpoint (LiteLLM, Azure, vendor proxy, …)
    llm_api_base: str = Field(
        default="http://localhost:4000",
        validation_alias=AliasChoices("LLM_API_BASE", "LITELLM_BASE_URL", "llm_api_base"),
    )
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_API_KEY", "LITELLM_API_KEY", "llm_api_key"),
    )
    llm_model: str = Field(
        default="gpt-4o-mini",
        validation_alias=AliasChoices("LLM_MODEL", "llm_model"),
    )
    # Optional DeepSeek-style thinking switch; leave blank for providers that do
    # not support the top-level `thinking` parameter.
    llm_thinking: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_THINKING", "llm_thinking"),
    )

    # Embeddings — same OpenAI-compatible pattern; blank base/key inherit from LLM
    embedding_api_base: str = Field(
        default="",
        validation_alias=AliasChoices("EMBEDDING_API_BASE", "embedding_api_base"),
    )
    embedding_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("EMBEDDING_API_KEY", "embedding_api_key"),
    )
    embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias=AliasChoices("EMBEDDING_MODEL", "embedding_model"),
    )
    embedding_dim: int = Field(
        default=1536,
        validation_alias=AliasChoices("EMBEDDING_DIM", "embedding_dim"),
    )
    # Most hosted APIs cap the number of inputs per embedding request
    # (Alibaba Model Studio text-embedding-v4: 10). Keep the default safe for
    # those providers and raise it for endpoints that accept larger batches.
    embedding_batch_size: int = Field(
        default=10,
        validation_alias=AliasChoices("EMBEDDING_BATCH_SIZE", "embedding_batch_size"),
    )
    # OpenAI-compatible APIs that support Matryoshka embeddings (OpenAI
    # text-embedding-3-*, Alibaba text-embedding-v3/v4, …) use this to force
    # the vector width to match the pgvector column.
    embedding_send_dimensions: bool = Field(
        default=True,
        validation_alias=AliasChoices("EMBEDDING_SEND_DIMENSIONS", "embedding_send_dimensions"),
    )

    # Identity
    keycloak_issuer: str = "http://localhost:8080/realms/eaip"
    keycloak_audience: str = "eaip-api"
    auth_disabled: bool = Field(default=False, validation_alias="EAIP_AUTH_DISABLED")
    # Optional confidential client for OAuth2 Token Exchange (agent delegation).
    keycloak_exchange_client_id: str = Field(
        default="",
        validation_alias=AliasChoices(
            "KEYCLOAK_EXCHANGE_CLIENT_ID",
            "keycloak_exchange_client_id",
        ),
    )
    keycloak_exchange_client_secret: str = Field(
        default="",
        validation_alias=AliasChoices(
            "KEYCLOAK_EXCHANGE_CLIENT_SECRET",
            "keycloak_exchange_client_secret",
        ),
    )

    # Embeddings / LLM fakes
    fake_embeddings: bool = Field(default=False, validation_alias="EAIP_FAKE_EMBEDDINGS")
    fake_llm: bool = Field(default=False, validation_alias="EAIP_FAKE_LLM")

    # BI / Superset
    superset_internal_url: str = "http://localhost:8088"
    fake_superset: bool = Field(default=False, validation_alias="EAIP_FAKE_SUPERSET")
    superset_guest_secret: str = Field(
        default="eaip-dev-superset-guest-secret",
        validation_alias="SUPERSET_GUEST_SECRET",
    )
    superset_username: str = "admin"
    superset_password: str = "admin"
    # Comma-separated Superset dataset IDs bound into guest tokens (PRD §5.3).
    superset_allowed_dataset_ids: str = Field(
        default="",
        validation_alias=AliasChoices(
            "SUPERSET_ALLOWED_DATASET_IDS",
            "superset_allowed_dataset_ids",
        ),
    )
    superset_default_dashboard_id: str = Field(
        default="",
        validation_alias=AliasChoices(
            "SUPERSET_DEFAULT_DASHBOARD_ID",
            "superset_default_dashboard_id",
        ),
    )
    metrics_catalog_path: str | None = None
    # When True, analytics RO queries use database_url (local single-DB / schema analytics).
    analytics_use_core_db: bool = Field(
        default=True,
        validation_alias="EAIP_ANALYTICS_USE_CORE_DB",
    )
    analytics_statement_timeout_ms: int = 10_000

    @field_validator("llm_thinking")
    @classmethod
    def _llm_thinking_allowed(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not normalized:
            return None
        if normalized not in {"enabled", "disabled"}:
            raise ValueError("llm_thinking must be 'enabled' or 'disabled'")
        return normalized

    @field_validator("embedding_dim")
    @classmethod
    def _embedding_dim_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("embedding_dim must be positive")
        return value

    @field_validator("embedding_batch_size")
    @classmethod
    def _embedding_batch_size_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("embedding_batch_size must be positive")
        return value

    @field_validator("chunk_size")
    @classmethod
    def _chunk_size_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("chunk_size must be positive")
        return value

    @field_validator("chunk_overlap")
    @classmethod
    def _chunk_overlap_non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("chunk_overlap must be >= 0")
        return value

    @field_validator("retrieve_candidate_multiplier")
    @classmethod
    def _retrieve_candidate_multiplier_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("retrieve_candidate_multiplier must be positive")
        return value

    @field_validator("rerank_provider")
    @classmethod
    def _rerank_provider_allowed(cls, value: str) -> str:
        normalized = (value or "http").strip().lower()
        if normalized not in {"http", "tei"}:
            raise ValueError("rerank_provider must be 'http' or 'tei'")
        return normalized

    @field_validator("rerank_candidates")
    @classmethod
    def _rerank_candidates_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("rerank_candidates must be positive")
        return value

    @field_validator("rerank_timeout_seconds")
    @classmethod
    def _rerank_timeout_positive(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("rerank_timeout_seconds must be positive")
        return value

    @property
    def resolved_embedding_api_base(self) -> str:
        return (self.embedding_api_base or self.llm_api_base).strip()

    @property
    def resolved_embedding_api_key(self) -> str:
        return (self.embedding_api_key or self.llm_api_key).strip()

    @property
    def resolved_rerank_api_base(self) -> str:
        return (self.rerank_api_base or self.llm_api_base).strip()

    @property
    def resolved_rerank_api_key(self) -> str:
        return (self.rerank_api_key or self.llm_api_key).strip()

    # Back-compat aliases used by older call sites / tests
    @property
    def litellm_base_url(self) -> str:
        return self.llm_api_base

    @property
    def litellm_api_key(self) -> str:
        return self.llm_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()

# EAIP — Open-Source Component Integration Specification (v1.0)

This specification operationalizes the refined EAIP architecture into concrete component selections, network trust boundaries, a reference Docker Compose topology, Python integration contracts, security guarantees, and a sprint-ready Phase 1–3 implementation backlog.

---

## 1. Component-by-Component Comparison & Final Selection Matrix

### A. Document Intelligence & RAG (Critical Decision: Option A vs. Option B)

| Criterion | **Option A: Lean Composable Stack (Recommended for MVP)** | **Option B: Headless RAGFlow 1.0** |
| :--- | :--- | :--- |
| **Core Components** | `docling-serve` (MIT) + PaddleOCR (Apache-2.0) + PostgreSQL/`pgvector` (Hybrid Vector + BM25) | RAGFlow 1.0 GA (Apache-2.0) |
| **Stateful Dependencies** | **PostgreSQL only** (already required by EAIP Core) | MySQL + Elasticsearch (or Infinity) + Kvrocks + NATS + ClickHouse + S3 |
| **Container Footprint** | 2 extra containers (`docling-serve` + Python worker) | 6+ extra containers |
| **ACL Pre-Filtering** | Native SQL `WHERE tenant_id = $1 AND acl_principals && $2` before HNSW search | Requires syncing EAIP permissions into RAGFlow knowledge base / metadata filters |
| **Schema & Provenance Control** | 100% owned by EAIP Core (`documents`, `pages`, `chunks` in PG) | Split across EAIP PG and RAGFlow MySQL/ES |
| **When to Choose** | You own the UX/agents and want fast iteration, low ops overhead, and strict RLS. | You specifically need RAGFlow’s pre-tuned DeepDoc templates or built-in Graph/Wiki compilation. |

> **Specification Decision:** This document standardizes on **Option A** as the primary baseline, while keeping the `KnowledgeProvider` interface identical so **Option B (RAGFlow)** can be swapped in behind the adapter without touching EAIP Core or the frontend.

### B. Full Stack Selection Matrix

| Capability | Selected Component | License | Alternatives Rejected / Deferred | Integration Pattern |
| :--- | :--- | :--- | :--- | :--- |
| **Frontend** | Next.js + React + Tailwind | MIT | Open WebUI (50-user branding cap [2.4.4], limited custom workflow UI) | REST / SSE / WebSocket to EAIP Core |
| **Control Plane** | FastAPI (Python 3.12+) | MIT | Node/NestJS (splits Python AI/data ecosystem) | Owns domain DB, RBAC, audit, adapter orchestration |
| **Agent Runtime** | LangGraph | MIT (core) | Flowise (EOL/Archived Aug 2026 [3.1.1, 3.1.3]); Dify (multi-tenancy banned in OSS license) | Embedded Python runtime + MCP tool adapters |
| **Document Parsing** | `docling-serve` + PaddleOCR | MIT / Apache-2.0 | Unstructured (heavier commercial split) | Async HTTP job queue via Valkey |
| **Primary DB & Vector** | PostgreSQL 17 + `pgvector` | PostgreSQL License | Dedicated Vector DB (defer until >10M chunks) | Row-Level Security (RLS) + HNSW + `tsvector` |
| **Object Storage** | **SeaweedFS** (or AWS S3 in cloud) | Apache-2.0 | MinIO CE (archived / unpatched in 2026) | S3-compatible API (`boto3`) on port `8333` |
| **Cache / Async Queue** | **Valkey** 8/9 | BSD-3-Clause | Redis 7.4+/8 (RSALv2/SSPLv1/AGPLv3) | Drop-in Redis protocol on port `6379` |
| **BI & Visualization** | Apache Superset + `@superset-ui/embedded-sdk` | Apache-2.0 | Metabase (less flexible API embedding) | Embedded dashboards via Guest Tokens + RLS |
| **Semantic / SQL Layer** | Curated PG Views + YAML Metric Catalog (→ Cube in Phase 4+) | Apache-2.0 (Cube) | Raw table NL2SQL (high hallucination & leak risk) | Read-only analytical DB role + PG RLS |
| **Workflow Engine** | **Temporal** *(Recommended)* or **Isolated Kestra OSS** | MIT (Temporal) / Apache-2.0 (Kestra) | Kestra OSS exposed to users (lacks SSO/RBAC/multi-tenancy [2.1.1, 2.1.2]) | Headless engine on private subnet invoked by EAIP Core |
| **Identity / SSO** | Keycloak | Apache-2.0 | Custom auth | OIDC/SAML + OAuth2 Token Exchange for agents |
| **LLM Gateway** | LiteLLM Proxy | MIT (core) | Direct SDK calls in every service | OpenAI-compatible proxy, routing, tenant budgets |
| **Observability & Eval** | OpenTelemetry + Langfuse / Ragas | Apache-2.0 / MIT (core) | OTel alone (blind to RAG/SQL quality) | OTel traces + Langfuse span/eval scoring |

---

## 2. Network Topology & Trust Boundaries

Never expose internal engines (SeaweedFS, `docling-serve`, Temporal/Kestra, Superset admin, or analytical databases) directly to the internet or allow the frontend to query them directly.

```
[ Browser / Next.js ]
        │ HTTPS (OIDC Access Token)
        ▼
[ Reverse Proxy / Edge (Traefik/Caddy) ]
   ├──► /api/*          ──► [ EAIP Core (FastAPI) ]  (Validates JWT, sets TenantContext)
   └──► /superset-embed ──► [ Superset ]             (Validates short-lived Guest Token + RLS)
        
=================== PRIVATE INTERNAL DOCKER / VPC NETWORK ===================
[ EAIP Core ]
   ├──► [ Keycloak ]        (JWKS verify, OAuth2 Token Exchange for delegated agent calls)
   ├──► [ PostgreSQL + RLS ] (Primary metadata, chunks/pgvector, audit logs)
   ├──► [ Analytical RO DB ] (Read-only replica/views with PG RLS for Data Analyst Agent)
   ├──► [ SeaweedFS (S3) ]  (Raw PDFs, generated reports; presigned URLs proxied or short-TTL)
   ├──► [ Valkey ]          (Cache, rate limits, docling-serve / ingestion job queues)
   ├──► [ docling-serve ]   (Layout/table/OCR extraction service)
   ├──► [ LangGraph ]       (Agent runtime; calls LiteLLM + MCP tools with delegated user scope)
   ├──► [ LiteLLM Proxy ]   (Model routing, fallback, per-tenant token spend limits)
   └──► [ Temporal / Kestra ] (Private headless workflow orchestration; no public UI port)
```

---

## 3. Reference Deployment Configuration (`deploy/docker/docker-compose.yml`)

This baseline deploys **Option A (Lean Stack)** for Phase 1–2 validation using verified, actively maintained open-source images (no MinIO, no Redis, no Flowise).

```yaml
name: eaip-stack

networks:
  eaip-edge:
  eaip-internal:
    internal: true

volumes:
  pg_data:
  valkey_data:
  seaweed_data:
  docling_models:

services:
  # ---------------------------------------------------------------------------
  # 1. Shared Data & Storage Infrastructure
  # ---------------------------------------------------------------------------
  postgres:
    image: pgvector/pgvector:pg17
    restart: unless-stopped
    environment:
      POSTGRES_USER: ${PG_ROOT_USER:-eaip_admin}
      POSTGRES_PASSWORD: ${PG_ROOT_PASSWORD:?required}
      POSTGRES_DB: eaip_core
    volumes:
      - pg_data:/var/lib/postgresql/data
      - ./postgres/init-dbs.sh:/docker-entrypoint-initdb.d/init-dbs.sh:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PG_ROOT_USER:-eaip_admin}"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - eaip-internal

  valkey:
    image: valkey/valkey:8-alpine
    restart: unless-stopped
    command: >
      valkey-server
      --requirepass ${VALKEY_PASSWORD:?required}
      --save 60 1
      --loglevel warning
    volumes:
      - valkey_data:/data
    healthcheck:
      test: ["CMD", "valkey-cli", "-a", "${VALKEY_PASSWORD}", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - eaip-internal

  seaweedfs:
    image: chrislusf/seaweedfs:latest
    restart: unless-stopped
    command: >
      server -s3 -s3.port=8333 -filer
      -s3.config=/config/s3.json
      -dir=/data -ip=seaweedfs
    volumes:
      - seaweed_data:/data
      - ./seaweedfs/s3.json:/config/s3.json:ro
    networks:
      - eaip-internal

  # ---------------------------------------------------------------------------
  # 2. Identity & LLM Gateway
  # ---------------------------------------------------------------------------
  keycloak:
    image: quay.io/keycloak/keycloak:26.0
    restart: unless-stopped
    command: start-dev --import-realm
    environment:
      KC_DB: postgres
      KC_DB_URL: jdbc:postgresql://postgres:5432/keycloak
      KC_DB_USERNAME: ${KC_DB_USER:-keycloak}
      KC_DB_PASSWORD: ${KC_DB_PASSWORD:?required}
      KEYCLOAK_ADMIN: ${KC_ADMIN_USER:-admin}
      KEYCLOAK_ADMIN_PASSWORD: ${KC_ADMIN_PASSWORD:?required}
      KC_HTTP_ENABLED: "true"
      KC_PROXY_HEADERS: xforwarded
    volumes:
      - ./keycloak/eaip-realm.json:/opt/keycloak/data/import/eaip-realm.json:ro
    ports:
      - "8080:8080"
    depends_on:
      postgres:
        condition: service_healthy
    networks:
      - eaip-edge
      - eaip-internal

  litellm:
    image: ghcr.io/berriai/litellm:main-stable
    restart: unless-stopped
    command: ["--config", "/app/config.yaml", "--port", "4000"]
    environment:
      DATABASE_URL: postgresql://${LITELLM_DB_USER:-litellm}:${LITELLM_DB_PASSWORD:?required}@postgres:5432/litellm
      LITELLM_MASTER_KEY: ${LITELLM_MASTER_KEY:?required}
      OPENAI_API_KEY: ${OPENAI_API_KEY:-}
      ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}
    volumes:
      - ./litellm/config.yaml:/app/config.yaml:ro
    depends_on:
      postgres:
        condition: service_healthy
    networks:
      - eaip-internal

  # ---------------------------------------------------------------------------
  # 3. Document Intelligence (Option A: Docling Serve)
  # ---------------------------------------------------------------------------
  docling-serve:
    image: ghcr.io/docling-project/docling-serve-cpu:latest
    # For NVIDIA GPU, pin an explicit CUDA tag (e.g., quay.io/docling-project/docling-serve-cu130:v1.18.0)
    restart: unless-stopped
    environment:
      DOCLING_SERVE_ENG_KIND: rq
      DOCLING_SERVE_ENG_RQ_REDIS_URL: redis://:${VALKEY_PASSWORD}@valkey:6379/1
      DOCLING_SERVE_MAX_SYNC_WAIT: "300"
      HF_HOME: /models
    volumes:
      - docling_models:/models
    depends_on:
      valkey:
        condition: service_healthy
    networks:
      - eaip-internal

  docling-worker:
    image: ghcr.io/docling-project/docling-serve-cpu:latest
    restart: unless-stopped
    command: ["docling-serve", "rq-worker"]
    environment:
      DOCLING_SERVE_ENG_KIND: rq
      DOCLING_SERVE_ENG_RQ_REDIS_URL: redis://:${VALKEY_PASSWORD}@valkey:6379/1
      HF_HOME: /models
    volumes:
      - docling_models:/models
    depends_on:
      valkey:
        condition: service_healthy
    networks:
      - eaip-internal

  # ---------------------------------------------------------------------------
  # 4. BI & Analytics (Apache Superset)
  # ---------------------------------------------------------------------------
  superset:
    image: apache/superset:latest
    restart: unless-stopped
    environment:
      SUPERSET_SECRET_KEY: ${SUPERSET_SECRET_KEY:?required}
      SQLALCHEMY_DATABASE_URI: postgresql+psycopg2://${SUPERSET_DB_USER:-superset}:${SUPERSET_DB_PASSWORD:?required}@postgres:5432/superset
      REDIS_HOST: valkey
      REDIS_PORT: 6379
      REDIS_PASSWORD: ${VALKEY_PASSWORD}
    volumes:
      - ./superset/superset_config.py:/app/pythonpath/superset_config.py:ro
    ports:
      - "8088:8088"
    depends_on:
      postgres:
        condition: service_healthy
      valkey:
        condition: service_healthy
    networks:
      - eaip-edge
      - eaip-internal

  # ---------------------------------------------------------------------------
  # 5. EAIP Application Services (Custom Core & Frontend)
  # ---------------------------------------------------------------------------
  eaip-api:
    build:
      context: ../../apps/api
    restart: unless-stopped
    environment:
      DATABASE_URL: postgresql+asyncpg://eaip_app:${EAIP_APP_PASSWORD:?required}@postgres:5432/eaip_core
      ANALYTICAL_RO_URL: postgresql+asyncpg://eaip_analytics_ro:${EAIP_RO_PASSWORD:?required}@postgres:5432/eaip_analytics
      VALKEY_URL: redis://:${VALKEY_PASSWORD}@valkey:6379/0
      S3_ENDPOINT: http://seaweedfs:8333
      S3_ACCESS_KEY: ${S3_ACCESS_KEY:?required}
      S3_SECRET_KEY: ${S3_SECRET_KEY:?required}
      DOCLING_BASE_URL: http://docling-serve:5001
      LITELLM_BASE_URL: http://litellm:4000
      KEYCLOAK_ISSUER: http://keycloak:8080/realms/eaip
      SUPERSET_INTERNAL_URL: http://superset:8088
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
      valkey:
        condition: service_healthy
    networks:
      - eaip-edge
      - eaip-internal

  eaip-web:
    build:
      context: ../../apps/web
    restart: unless-stopped
    environment:
      NEXT_PUBLIC_API_URL: http://localhost:8000
      NEXT_PUBLIC_SUPERSET_URL: http://localhost:8088
    ports:
      - "3000:3000"
    depends_on:
      - eaip-api
    networks:
      - eaip-edge
```

### Key Configuration Snippets

1. **Superset Embedded Security (`deploy/superset/superset_config.py`):**
   ```python
   FEATURE_FLAGS = {
       "EMBEDDED_SUPERSET": True,
       "ALERT_REPORTS": True,
   }
   GUEST_ROLE_NAME = "Gamma"  # Read-only embedded viewer role
   GUEST_TOKEN_JWT_SECRET = os.environ["SUPERSET_GUEST_SECRET"]
   GUEST_TOKEN_JWT_ALGO = "HS256"
   GUEST_TOKEN_JWT_EXP_SECONDS = 300  # Short 5-minute TTL
   ENABLE_CORS = True
   CORS_OPTIONS = {"origins": ["http://localhost:3000"]}
   HTTP_HEADERS = {"X-Frame-Options": "ALLOWALL"}  # Restrict via CSP frame-ancestors in prod
   ```
   *(Note: Ensure the embedded `GUEST_ROLE_NAME` does **not** grant SQL Lab access, as guest tokens are scoped to authorized dashboard datasets rather than ad hoc SQL execution.)*

2. **PostgreSQL Multi-DB Init (`deploy/docker/postgres/init-dbs.sh`):**
   On first boot (empty `pg_data`), creates isolated databases and roles (`keycloak`, `litellm`, `superset`, `eaip_core`, `eaip_analytics`, Temporal DBs) from `deploy/docker/.env` passwords. Includes dedicated **`eaip_analytics_ro`** with `SELECT`-only on curated analytical views—never grant `eaip_analytics_ro` access to `eaip_core` or raw operational tables.

---

## 4. API Integration Contracts (`packages/integration-sdk`)

Every third-party subsystem sits behind a strongly typed Python `Protocol`. **Tenant identity and principal ACLs are mandatory arguments on every call**, preventing accidental cross-tenant leakage.

### A. Core Security & Provenance Context (`packages/domain/context.py`)

```python
from pydantic import BaseModel, Field
from uuid import UUID

class TenantContext(BaseModel):
    tenant_id: UUID
    workspace_id: UUID
    user_id: str
    # Normalized Keycloak groups / roles / synced external ACL IDs
    principals: list[str] = Field(min_length=1)
    delegated_token: str | None = None
    trace_id: str
```

### B. `KnowledgeProvider` Contract (`packages/integration-sdk/knowledge.py`)

Allows seamless switching between **Option A (`DoclingPgVectorProvider`)** and **Option B (`RAGFlowProvider`)**.

```python
from typing import Protocol, Any
from pydantic import BaseModel
from uuid import UUID
from packages.domain.context import TenantContext

class DocumentIngestRequest(BaseModel):
    document_id: UUID            # Owned by EAIP Core, never third-party ID
    version: int
    s3_uri: str                  # SeaweedFS / S3 canonical path
    mime_type: str
    acl_principals: list[str]    # e.g., ["workspace:123", "group:finance"]
    metadata: dict[str, Any] = {}

class CitationChunk(BaseModel):
    document_id: UUID
    chunk_id: UUID
    document_title: str
    page_number: int | None
    section_path: str | None
    content: str
    score: float
    bbox: dict[str, float] | None = None  # Page bounding box for PDF highlight

class KnowledgeProvider(Protocol):
    async def ingest_document(
        self, ctx: TenantContext, req: DocumentIngestRequest
    ) -> str:
        """Returns external job_id; emits completion event with normalized pages/chunks."""
        ...

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[CitationChunk]:
        """MUST pre-filter by ctx.tenant_id, ctx.workspace_id, and ctx.principals."""
        ...

    async def delete_document(self, ctx: TenantContext, document_id: UUID) -> None:
        ...
```

### C. `AnalyticsProvider` Contract (`packages/integration-sdk/analytics.py`)

Separates **AI SQL execution** (against curated views with DB RLS) from **Superset Dashboard Embedding** (via Guest Tokens).

```python
from typing import Protocol, Any
from pydantic import BaseModel
from packages.domain.context import TenantContext

class MetricDefinition(BaseModel):
    name: str
    description: str
    sql_view: str
    dimensions: list[str]
    allowed_filters: list[str]

class AnalyticalQueryResult(BaseModel):
    validated_sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    execution_ms: int

class SupersetEmbedSession(BaseModel):
    dashboard_id: str
    guest_token: str
    expires_in_seconds: int

class AnalyticsProvider(Protocol):
    async def list_semantic_metrics(self, ctx: TenantContext) -> list[MetricDefinition]:
        """Returns only metrics/views authorized for this workspace."""
        ...

    async def execute_validated_sql(
        self, ctx: TenantContext, raw_sql: str, max_rows: int = 500
    ) -> AnalyticalQueryResult:
        """
        1. Parse SQL AST (sqlglot): allow SELECT only, allowlist curated views, inject LIMIT.
        2. Open read-only DB tx and execute `SET LOCAL app.tenant_id = :tenant_id`.
        3. Enforce statement_timeout (e.g., 10s).
        """
        ...

    async def mint_dashboard_guest_token(
        self, ctx: TenantContext, dashboard_id: str
    ) -> SupersetEmbedSession:
        """
        Calls Superset POST /api/v1/security/guest_token/ with dynamic RLS clause:
        rls=[{"clause": f"tenant_id = '{ctx.tenant_id}'"}]
        """
        ...
```

### D. `WorkflowProvider` Contract (`packages/integration-sdk/workflow.py`)

Abstracts **Temporal** (recommended) or network-isolated **Kestra OSS** for durable operations and human-in-the-loop approvals.

```python
from typing import Protocol, Any
from pydantic import BaseModel
from uuid import UUID
from packages.domain.context import TenantContext

class WorkflowTriggerResult(BaseModel):
    run_id: str
    status: str

class WorkflowProvider(Protocol):
    async def start_workflow(
        self,
        ctx: TenantContext,
        workflow_name: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> WorkflowTriggerResult:
        ...

    async def submit_human_approval(
        self,
        ctx: TenantContext,
        run_id: str,
        approval_id: UUID,
        approved: bool,
        comment: str | None = None,
    ) -> None:
        """Signals paused workflow (e.g., Temporal signal) with audited approver identity."""
        ...
```

---

## 5. Mandatory Security & Multi-Tenancy Contracts

Every adapter and database migration must satisfy these four non-negotiable invariants:

1. **PostgreSQL Row-Level Security (RLS) on Both Operational & Analytical DBs:**
   ```sql
   ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY;
   CREATE POLICY tenant_acl_isolation ON document_chunks
     USING (
       tenant_id = current_setting('app.tenant_id', true)::uuid
       AND acl_principals && string_to_array(current_setting('app.principals', true), ',')
     );
   ```
   EAIP Core sets `SET LOCAL app.tenant_id` and `SET LOCAL app.principals` at the start of every request transaction via a FastAPI dependency—ensuring that even an LLM-generated SQL bug or missing Python `WHERE` clause cannot leak rows.

2. **AST SQL Firewall (`sqlglot`):**
   Before executing any Data Analyst Agent query, parse the SQL AST with `sqlglot` to reject `INSERT/UPDATE/DELETE/DDL/COPY`, block `pg_catalog`/`information_schema` inspection, verify all `Table` nodes belong to the workspace's curated `MetricDefinition` allowlist, and force a `LIMIT` ceiling.

3. **Superset Dynamic RLS via Guest Tokens:**
   When calling `POST /api/v1/security/guest_token/`, always bind `user` metadata (`username`, `first_name`, `last_name`) to `ctx.user_id` and attach dynamic `rls` rules (`tenant_id = '...'`) plus `allowed_dataset_ids` so embedded dashboards cannot be manipulated client-side.

4. **LLM Gateway Tenant Attribution:**
   All LangGraph calls to `litellm:4000` must include `user=ctx.user_id` and `metadata={"tenant_id": str(ctx.tenant_id), "trace_id": ctx.trace_id}` so token budgets, rate limits, and Langfuse traces map cleanly to customer billing and audit trails.

---

## 6. Concrete Implementation Backlog (First 6 Weeks / Phases 1–3)

### Sprint 1 (Weeks 1–2): Validation Spike & Infrastructure Foundation
* **[INFRA-01]** Stand up baseline `docker-compose.yml` (PostgreSQL 17+`pgvector`, Valkey, SeaweedFS, Keycloak, LiteLLM, `docling-serve`). Verify S3 upload/download to SeaweedFS and OIDC login via Keycloak.
* **[SPIKE-01]** Benchmark **Docling** vs. **RAGFlow** on 30–50 representative customer files (multi-column PDFs, scanned invoices/PDFs with PaddleOCR, multi-sheet Excel, DOCX). Score table fidelity, page boundary accuracy, and latency. *Exit gate: finalize Option A vs. Option B.*
* **[CORE-01]** Scaffold `apps/api` (FastAPI) + `packages/domain` + `database/migrations` (Alembic) with `tenants`, `workspaces`, `documents`, `document_pages`, `document_chunks`, and `audit_logs` + RLS policies.

### Sprint 2 (Weeks 3–4): EAIP Core, Ingestion Pipeline & ACL Retrieval
* **[INGEST-01]** Implement `DocumentService` + `DoclingPgVectorProvider` (`KnowledgeProvider`): upload to SeaweedFS → enqueue async conversion to `docling-serve` → normalize JSON/Markdown output → chunk with page/section metadata → embed via LiteLLM → store in `pgvector` + `tsvector`.
* **[SEC-01]** Implement FastAPI OIDC middleware (Keycloak JWKS verification) + DB session dependency injecting `app.tenant_id` and `app.principals`.
* **[EVAL-01]** Create a 30-question **Golden Evaluation Dataset** (20 factual citation questions + 10 cross-workspace unauthorized access tests) runnable in CI via `pytest` + Ragas/Langfuse.
* **[UI-01]** Scaffold `apps/web` (Next.js) with Keycloak auth, workspace switcher, document uploader, and ingestion status table.

### Sprint 3 (Weeks 5–6): LangGraph Agent, Superset Embedding & Vertical Slice
* **[AGENT-01]** Implement `services/agent-runtime` with LangGraph: a `ResearchReportGraph` supporting hybrid RAG retrieval (`KnowledgeProvider.retrieve`), citation verification, and structured report output stored in PostgreSQL/SeaweedFS.
* **[BI-01]** Configure Apache Superset connected to `eaip_analytics` (`eaip_analytics_ro`), create 1 sample dashboard + 2 curated analytical SQL views with PG RLS, and implement `AnalyticsProvider.mint_dashboard_guest_token`.
* **[BI-02]** Implement `AnalyticsProvider.execute_validated_sql` (`sqlglot` AST firewall + read-only PG RLS session) and expose it as an MCP/LangGraph tool to the agent.
* **[SLICE-01]** Deliver the first end-to-end commercial vertical slice in `apps/web`:
  `Upload Operational Docs + View Embedded Superset KPI Dashboard → Ask Root-Cause Question → Agent Combines SQL Metrics + Document Citations → Render Cited Report with Traceable Page Links`.

---

### Immediate Next Step to Start Building
Run **[SPIKE-01]** first using just `postgres`, `valkey`, `seaweedfs`, and `docling-serve` from Section 3 on 30 real customer documents—this removes the biggest technical uncertainty (document/table parsing quality and Option A vs. Option B) in 3–5 days before writing application boilerplate.
# SPIKE-01: Docling (Option A) vs RAGFlow (Option B)

**Status:** Option A confirmed for MVP (PRD baseline)  
**Date:** 2026-11-30  
**Scope:** Document parsing quality, ACL fit, ops footprint for EAIP Phase 1–2

## Decision

**Option A (`docling-serve` + PaddleOCR + PostgreSQL/`pgvector`) is confirmed for MVP.**

Rationale (aligned with PRD lean-stack baseline):

| Criterion | Option A (Docling) | Option B (RAGFlow) | Winner |
|-----------|--------------------|--------------------|--------|
| Container footprint | 2 extra (`docling-serve` + worker) | 6+ extra | A |
| License posture | MIT / Apache-2.0 | Apache-2.0 | Tie |
| Tenant ACL / RLS integration | App-owned chunks in `eaip_core` + RLS | Engine-centric store harder to RLS | A |
| Ops / blast radius | Fewer moving parts; SeaweedFS + Valkey already shared | Larger dependency surface | A |
| Table / layout quality | Competitive for MVP; validate on customer corpus | Strong layout stack, heavier | Pending bench |

Full **30–50 customer file** benchmark should be run when fixtures are available. Until then, synthetic fixtures under `tests/fixtures/documents/` exercise wiring and produce placeholder scores.

## Scoring rubric

Score each fixture `1–5` (5 = excellent) unless noted.

<!-- SPIKE_BENCHMARK_RESULTS_START -->

| fixture | table_fidelity | page_boundary | latency_ms | notes |
|---------|----------------|---------------|------------|-------|
| `sample_memo.md` | n/a | 5 | _pending_ | DOCLING_BASE_URL unset; synthetic score only |
| `sample_metrics.csv` | 4 | n/a | _pending_ | DOCLING_BASE_URL unset; synthetic score only |
| `sample_report.pdf` | 3 | 4 | _pending_ | DOCLING_BASE_URL unset; synthetic score only |

<!-- SPIKE_BENCHMARK_RESULTS_END -->

_Results rows above are updated by `scripts/spike_benchmark.py` when `DOCLING_BASE_URL` is set; otherwise latency stays `_pending_`._

<!-- SPIKE_BENCHMARK_RESULTS_START -->

| fixture | table_fidelity | page_boundary | latency_ms | notes |
|---------|----------------|---------------|------------|-------|
| `sample_memo.md` | n/a | 5 | _pending_ | DOCLING_BASE_URL unset; synthetic score only |
| `sample_metrics.csv` | 4 | n/a | _pending_ | DOCLING_BASE_URL unset; synthetic score only |
| `sample_report.pdf` | 3 | 4 | _pending_ | DOCLING_BASE_URL unset; synthetic score only |

<!-- SPIKE_BENCHMARK_RESULTS_END -->

## How to run

```bash
# Start spike stack
cd deploy/docker && cp -n .env.example .env && docker compose -f docker-compose.spike.yml up -d

# From repo root
export DOCLING_BASE_URL=http://localhost:5001
python scripts/spike_benchmark.py
```

## Follow-ups

1. Drop 30–50 anonymized customer PDFs/DOCX into `tests/fixtures/documents/customer/` (git-lfs or private store).
2. Re-run benchmark; fill rubric with real `table_fidelity` / `page_boundary` / `latency_ms`.
3. Only reopen Option B if Option A fails table fidelity gates on the customer corpus.

## Conclusion

**Option A confirmed** for MVP based on PRD lean stack, ACL ownership, and ops simplicity. Synthetic fixtures validate the pipeline scaffolding; customer corpus remains the quality gate.

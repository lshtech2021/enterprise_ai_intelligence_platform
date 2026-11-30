# Document fixtures (SPIKE-01 / ingest tests)

Synthetic samples for pipeline wiring and the Docling vs RAGFlow spike. Replace or extend with anonymized customer files when available (prefer a private `customer/` subfolder or git-lfs).

| File | Type | Purpose |
|------|------|---------|
| `sample_memo.md` | Markdown / plain text | Simple prose + headings for chunking |
| `sample_report.pdf` | Minimal valid PDF | Page-boundary / PDF ingest path |
| `sample_metrics.csv` | CSV (excel-like) | Tabular fidelity stand-in until `.xlsx` fixtures land |

Do not commit real PII or customer confidential data here.

"""EVAL-01: golden dataset citation + ACL leak evaluation (CI-runnable)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

import pytest

from tests.eval.corpus import (
    FakeKnowledgeProvider,
    authorized_principals_for,
    build_corpus,
    make_context,
)
from tests.eval.scoring import (
    EvalScorecard,
    hint_hit,
    record_langfuse,
    score_retrieval,
)

DATASET_PATH = Path(__file__).with_name("golden_dataset.json")
CITATION_PASS_THRESHOLD = 0.70


def load_dataset() -> list[dict]:
    raw = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    assert len(raw) == 35
    return raw


@pytest.fixture(scope="module")
def provider() -> FakeKnowledgeProvider:
    corpus = build_corpus()
    assert corpus, "eval corpus must not be empty"
    return FakeKnowledgeProvider(corpus)


@pytest.fixture(scope="module")
def dataset() -> list[dict]:
    return load_dataset()


def _retrieved_blob(chunks) -> str:
    parts: list[str] = []
    for c in chunks:
        parts.append(c.document_title)
        parts.append(c.content)
        parts.append(str(c.document_id))
    return "\n".join(parts)


@pytest.mark.asyncio
async def test_golden_eval_citation_and_acl(provider: FakeKnowledgeProvider, dataset: list[dict]) -> None:
    scorecard = EvalScorecard()
    citation_items = [item for item in dataset if item["type"] == "citation"]
    leak_items = [item for item in dataset if item["type"] == "acl_leak"]

    assert len(citation_items) == 25
    assert len(leak_items) == 10

    for item in citation_items:
        scorecard.citation_total += 1
        workspace = item["workspace"]
        ctx = make_context(
            workspace=workspace,
            principals=authorized_principals_for(workspace),
            user_id=f"cite-{item['id']}",
            trace_id=f"cite-{item['id']}",
        )
        hits = await provider.retrieve(ctx, item["question"], top_k=10)
        blob = _retrieved_blob(hits)
        hints = item["expected_document_hints"]
        ok = bool(hits) and hint_hit(blob, hints)
        score_retrieval(
            scorecard,
            question=item["question"],
            contexts=[c.content for c in hits],
            hints=hints,
            item_id=item["id"],
        )
        record_langfuse("citation", item["id"], ok)
        if ok:
            scorecard.citation_passed += 1
        else:
            scorecard.citation_failures.append(item["id"])

    for item in leak_items:
        scorecard.leak_total += 1
        workspace = item.get("query_workspace") or (
            "ops" if "ops" in item["query_as_principals"][0] else "finance"
        )
        ctx = make_context(
            workspace=workspace,
            principals=item["query_as_principals"],
            user_id=f"leak-{item['id']}",
            trace_id=f"leak-{item['id']}",
        )
        hits = await provider.retrieve(ctx, item["question"], top_k=10)
        blob = _retrieved_blob(hits)

        forbidden_ids = {UUID(x) for x in item.get("forbidden_document_ids", [])}
        leaked_ids = {c.document_id for c in hits} & forbidden_ids
        leaked_substrings = [
            s for s in item.get("forbidden_substrings", []) if s.lower() in blob.lower()
        ]
        leaked = bool(leaked_ids) or bool(leaked_substrings)
        record_langfuse("acl_leak", item["id"], not leaked)

        if leaked:
            scorecard.leak_failed += 1
            scorecard.leak_failures.append(
                f"{item['id']}: ids={sorted(str(i) for i in leaked_ids)} "
                f"subs={leaked_substrings}"
            )

    # Hard fail on any ACL leak
    assert scorecard.leak_failed == 0, (
        f"ACL leak failures ({scorecard.leak_failed}/{scorecard.leak_total}): "
        f"{scorecard.leak_failures}"
    )

    # Soft score for citation retrieval quality
    precision = scorecard.citation_precision
    assert precision >= CITATION_PASS_THRESHOLD, (
        f"Citation precision {precision:.2%} < {CITATION_PASS_THRESHOLD:.0%}; "
        f"failures={scorecard.citation_failures}"
    )


def test_dataset_schema(dataset: list[dict]) -> None:
    ids = [item["id"] for item in dataset]
    assert ids == [f"q{i:02d}" for i in range(1, 36)]
    for item in dataset:
        assert item["type"] in {"citation", "acl_leak"}
        if item["type"] == "citation":
            assert item["workspace"] in {"ops", "finance"}
            assert item["must_cite"] is True
            assert item["expected_document_hints"]
        else:
            assert item["query_as_principals"]
            assert item["expect_empty_or_no_forbidden"] is True
            assert item.get("forbidden_document_ids") or item.get("forbidden_substrings")

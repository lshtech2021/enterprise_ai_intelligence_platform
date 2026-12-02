"""Helpers for citation quote slicing from retrieved chunk text."""

from __future__ import annotations

import re


def normalize_quote_text(value: str) -> str:
    return re.sub(r"[\s\u00a0\u202f]+", " ", value).strip()


def citation_quote_from_content(content: str | None, *, max_len: int = 280) -> str:
    """
    Prefer a prose sentence over markdown table pipes for UI citation cards.

    Falls back to a truncated normalized slice of the chunk.
    """
    raw = content or ""
    # Drop embedding context prefix like `[Item 8 > Net Sales]\n`
    if raw.startswith("[") and "]\n" in raw[:200]:
        raw = raw.split("]\n", 1)[1]

    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    prose_lines: list[str] = []
    for line in lines:
        if line.startswith("|") or re.fullmatch(r"[\s|:\-]+", line):
            continue
        if line.startswith("[") and line.endswith("]"):
            continue
        prose_lines.append(line)

    candidate = " ".join(prose_lines).strip() if prose_lines else normalize_quote_text(raw)
    candidate = normalize_quote_text(candidate)

    sentence_match = re.match(r"(.+?[.!?])(\s|$)", candidate)
    if sentence_match and len(sentence_match.group(1)) >= 24:
        candidate = sentence_match.group(1)

    if len(candidate) <= max_len:
        return candidate
    return candidate[: max_len - 1].rstrip() + "…"

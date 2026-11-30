"""Simple recursive/character text chunker with page markers."""

from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_CHUNK_SIZE = 800
DEFAULT_OVERLAP = 100

_PAGE_MARKER_RE = re.compile(r"\n---PAGE\s+(\d+)---\n")


@dataclass(frozen=True)
class TextChunk:
    content: str
    page_number: int | None = None


def split_pages(text: str) -> list[tuple[int | None, str]]:
    """Split content on form-feed or `---PAGE n---` markers."""
    if "\f" in text:
        parts = text.split("\f")
        return [(idx + 1, part) for idx, part in enumerate(parts) if part.strip()]

    if _PAGE_MARKER_RE.search(text):
        pieces = _PAGE_MARKER_RE.split(text)
        # pieces: [preamble, page_num, content, page_num, content, ...]
        pages: list[tuple[int | None, str]] = []
        preamble = pieces[0]
        if preamble.strip():
            pages.append((1, preamble))
        idx = 1
        while idx + 1 < len(pieces):
            page_num = int(pieces[idx])
            content = pieces[idx + 1]
            if content.strip():
                pages.append((page_num, content))
            idx += 2
        return pages or [(1, text)]

    return [(None, text)]


def _split_window(text: str, chunk_size: int, overlap: int) -> list[str]:
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]
    windows: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        # Prefer breaking on whitespace near the end of the window.
        if end < length:
            break_at = text.rfind(" ", start, end)
            if break_at > start + chunk_size // 2:
                end = break_at
        piece = text[start:end].strip()
        if piece:
            windows.append(piece)
        if end >= length:
            break
        start = max(0, end - overlap)
        if start >= end:
            start = end
    return windows


def chunk_text(
    text: str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[TextChunk]:
    """Chunk text (~800 chars, 100 overlap) preserving page_number when available."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")

    chunks: list[TextChunk] = []
    for page_number, page_text in split_pages(text):
        for window in _split_window(page_text, chunk_size, overlap):
            chunks.append(TextChunk(content=window, page_number=page_number))
    return chunks

"""Structure- and table-aware markdown chunker with page markers."""

from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_CHUNK_SIZE = 1200
DEFAULT_OVERLAP = 150

_PAGE_MARKER_RE = re.compile(r"\n---PAGE\s+(\d+)---\n")
_ATX_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_SEC_ITEM_RE = re.compile(r"^(ITEM\s+\d+[A-Z]?\.?)(?:\s+|$)(.*)$", re.IGNORECASE)
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s\-:|]+\|[\s\-:|]*\|?\s*$")


@dataclass(frozen=True)
class TextChunk:
    content: str
    page_number: int | None = None
    section_path: str | None = None


def split_pages(text: str) -> list[tuple[int | None, str]]:
    """Split content on form-feed or `---PAGE n---` markers."""
    if "\f" in text:
        parts = text.split("\f")
        return [(idx + 1, part) for idx, part in enumerate(parts) if part.strip()]

    if _PAGE_MARKER_RE.search(text):
        pieces = _PAGE_MARKER_RE.split(text)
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


def _is_table_line(line: str) -> bool:
    stripped = line.rstrip("\n")
    if not stripped.strip():
        return False
    return bool(_TABLE_ROW_RE.match(stripped) or _TABLE_SEP_RE.match(stripped))


def _normalize_heading_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip()


def _update_section_stack(
    stack: list[tuple[int, str]],
    *,
    level: int,
    title: str,
) -> list[tuple[int, str]]:
    title = _normalize_heading_title(title)
    while stack and stack[-1][0] >= level:
        stack.pop()
    stack.append((level, title))
    return stack


def _section_path_from_stack(stack: list[tuple[int, str]]) -> str | None:
    if not stack:
        return None
    return " > ".join(title for _, title in stack)


def _chunk_table_block(
    table_text: str,
    *,
    chunk_size: int,
) -> list[str]:
    """Keep table header on every continuation when splitting large tables by rows."""
    lines = [ln for ln in table_text.splitlines() if ln.strip()]
    if not lines:
        return []
    if len(table_text) <= chunk_size:
        return ["\n".join(lines)]

    header_lines: list[str] = [lines[0]]
    body_start = 1
    if len(lines) > 1 and _TABLE_SEP_RE.match(lines[1]):
        header_lines.append(lines[1])
        body_start = 2
    header = "\n".join(header_lines)
    body_rows = lines[body_start:]
    if not body_rows:
        return [header] if header else []

    chunks: list[str] = []
    current_rows: list[str] = []
    for row in body_rows:
        candidate = "\n".join([header, *current_rows, row]) if current_rows or header else row
        if current_rows and len(candidate) > chunk_size:
            chunks.append("\n".join([header, *current_rows]) if header else "\n".join(current_rows))
            current_rows = [row]
        else:
            current_rows.append(row)
    if current_rows:
        chunks.append("\n".join([header, *current_rows]) if header else "\n".join(current_rows))
    return chunks


def _iter_page_blocks(page_text: str) -> list[tuple[str, str | None]]:
    """
    Yield (block_text, section_path) for a page.

    Headings update the section stack; the heading line is included in the
    following prose/table block when possible.
    """
    lines = page_text.splitlines()
    stack: list[tuple[int, str]] = []
    blocks: list[tuple[str, str | None]] = []
    pending_heading: str | None = None
    i = 0

    def flush_prose(buf: list[str]) -> None:
        nonlocal pending_heading
        if not buf and not pending_heading:
            return
        parts: list[str] = []
        if pending_heading:
            parts.append(pending_heading)
            pending_heading = None
        parts.extend(buf)
        text = "\n".join(parts).strip()
        if text:
            blocks.append((text, _section_path_from_stack(stack)))

    prose_buf: list[str] = []

    while i < len(lines):
        line = lines[i]
        atx = _ATX_HEADING_RE.match(line.strip())
        sec = _SEC_ITEM_RE.match(line.strip()) if not atx else None

        if atx:
            flush_prose(prose_buf)
            prose_buf = []
            level = len(atx.group(1))
            title = atx.group(2)
            _update_section_stack(stack, level=level, title=title)
            pending_heading = line.strip()
            i += 1
            continue

        if sec:
            flush_prose(prose_buf)
            prose_buf = []
            title = _normalize_heading_title(sec.group(1) + (f" {sec.group(2)}" if sec.group(2) else ""))
            _update_section_stack(stack, level=2, title=title)
            pending_heading = line.strip()
            i += 1
            continue

        if _is_table_line(line):
            flush_prose(prose_buf)
            prose_buf = []
            # Heading already updated section_path; do not inject into table body.
            pending_heading = None
            table_lines: list[str] = []
            while i < len(lines):
                cur = lines[i]
                if not cur.strip():
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines) and _is_table_line(lines[j]):
                        i = j
                        continue
                    break
                if _is_table_line(cur):
                    table_lines.append(cur.rstrip())
                    i += 1
                    continue
                break
            table_text = "\n".join(table_lines).strip()
            if table_text:
                blocks.append((table_text, _section_path_from_stack(stack)))
            continue

        prose_buf.append(line.rstrip())
        i += 1

    flush_prose(prose_buf)
    return blocks


def _is_markdown_table(text: str) -> bool:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return False
    return _is_table_line(lines[0]) and any(_is_table_line(ln) for ln in lines[1:3])


def chunk_text(
    text: str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[TextChunk]:
    """Chunk markdown with section paths and table-aware splitting."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")

    chunks: list[TextChunk] = []
    for page_number, page_text in split_pages(text):
        blocks = _iter_page_blocks(page_text)
        if not blocks and page_text.strip():
            blocks = [(page_text.strip(), None)]
        for block_text, section_path in blocks:
            if _is_markdown_table(block_text):
                pieces = _chunk_table_block(block_text, chunk_size=chunk_size)
            else:
                pieces = _split_window(block_text, chunk_size, overlap)
            for piece in pieces:
                chunks.append(
                    TextChunk(
                        content=piece,
                        page_number=page_number,
                        section_path=section_path,
                    )
                )
    return chunks

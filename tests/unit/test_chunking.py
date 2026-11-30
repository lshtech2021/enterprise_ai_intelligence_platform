"""Unit tests for text chunker (INGEST-01)."""

from eaip_api.providers.chunking import chunk_text, split_pages


def test_chunk_text_overlap_and_size() -> None:
    text = ("word " * 400).strip()
    chunks = chunk_text(text, chunk_size=800, overlap=100)
    assert len(chunks) >= 2
    assert all(len(c.content) <= 800 for c in chunks)
    # Overlap: end of first should appear near start of second.
    assert chunks[0].content[-50:] in (chunks[0].content + chunks[1].content)


def test_form_feed_page_numbers() -> None:
    text = "Page one content here.\fPage two content here."
    pages = split_pages(text)
    assert pages[0][0] == 1
    assert pages[1][0] == 2
    chunks = chunk_text(text, chunk_size=800, overlap=100)
    assert {c.page_number for c in chunks} == {1, 2}


def test_page_marker_parsing() -> None:
    text = "Intro\n---PAGE 3---\nBody of page three\n---PAGE 4---\nBody of page four"
    chunks = chunk_text(text, chunk_size=800, overlap=100)
    page_nums = [c.page_number for c in chunks]
    assert 3 in page_nums
    assert 4 in page_nums


def test_small_text_single_chunk() -> None:
    chunks = chunk_text("short memo", chunk_size=800, overlap=100)
    assert len(chunks) == 1
    assert chunks[0].content == "short memo"
    assert chunks[0].page_number is None

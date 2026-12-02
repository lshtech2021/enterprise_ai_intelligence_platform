"""Unit tests for structure/table-aware text chunker (INGEST-01)."""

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


def test_heading_sets_section_path() -> None:
    text = "## Item 7\n\nManagement discusses liquidity and capital resources in detail here."
    chunks = chunk_text(text, chunk_size=1200, overlap=150)
    assert chunks
    assert any(c.section_path and "Item 7" in c.section_path for c in chunks)


def test_sec_item_line_sets_section_path() -> None:
    text = "ITEM 8. Financial Statements\n\nWe report consolidated results for the year."
    chunks = chunk_text(text, chunk_size=1200, overlap=150)
    assert chunks
    assert any(c.section_path and "ITEM 8" in c.section_path.upper() for c in chunks)


def test_table_split_keeps_header_on_each_chunk() -> None:
    header = "| Product | 2026 | 2025 |"
    sep = "| --- | ---: | ---: |"
    rows = [f"| Line {i} | {1000 + i} | {900 + i} |" for i in range(40)]
    table = "\n".join([header, sep, *rows])
    text = f"## Item 8\n\n{table}\n"
    chunks = chunk_text(text, chunk_size=200, overlap=40)
    table_chunks = [c for c in chunks if "|" in c.content]
    assert len(table_chunks) >= 2
    for c in table_chunks:
        assert "Product" in c.content
        assert "---" in c.content


def test_net_sales_fixture_stays_coherent() -> None:
    text = """## Item 8. Financial Statements

### Net Sales

| Product | 2026 | 2025 | 2024 |
| --- | ---: | ---: | ---: |
| Services (1) | 123,301 | 109,158 | 96,169 |
| Total net sales | 478,834 | 416,161 | 391,035 |

(1) Services net sales include amortization of the deferred value of services bundled in the sales price of certain products.

iPhone net sales increased during 2026 compared to 2025 due to higher net sales of Pro models.
"""
    chunks = chunk_text(text, chunk_size=1200, overlap=150)
    # Should not shatter into dozens of orphan numeric fragments.
    assert len(chunks) <= 4
    joined = "\n".join(c.content for c in chunks)
    assert "iPhone net sales increased" in joined
    assert any(c.section_path and "Net Sales" in c.section_path for c in chunks)

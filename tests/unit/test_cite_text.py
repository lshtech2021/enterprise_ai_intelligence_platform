"""Citation quote slicing prefers prose over markdown tables."""

from eaip_agent.cite_text import citation_quote_from_content


def test_prefers_prose_sentence_over_table_pipes() -> None:
    content = """[Item 8 > Net Sales]
| Product | 2026 |
| --- | ---: |
| Services (1) | 123,301 |

iPhone net sales increased during 2026 compared to 2025 due to higher net sales of Pro models.
"""
    quote = citation_quote_from_content(content, max_len=280)
    assert "iPhone net sales increased" in quote
    assert "|" not in quote


def test_truncates_long_prose() -> None:
    content = "Word " * 200
    quote = citation_quote_from_content(content, max_len=80)
    assert len(quote) <= 80

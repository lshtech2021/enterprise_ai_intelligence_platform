from eaip_api.providers.docling_pgvector import _page_bboxes_from_docling


def test_extracts_page_bbox_map() -> None:
    data = {
        "document": {
            "pages": [
                {"page_no": 1, "bbox": {"l": 0, "t": 0, "r": 100, "b": 200}},
                {"page_no": 2, "bbox": {"x": 1, "y": 2, "width": 3, "height": 4}},
            ]
        }
    }
    out = _page_bboxes_from_docling(data)
    assert out[1]["r"] == 100
    assert out[2]["width"] == 3

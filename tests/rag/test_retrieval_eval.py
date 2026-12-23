"""Metric and source-label checks for retrieval evaluation."""

import json

import pytest
from eval.retrieval_eval import RelevantPage, RetrievalQuery, load_queries, score_query
from src.rag.models import ChunkMetadata, DocumentChunk


def chunk(chunk_id: str, page: int, lesson: int = 20) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id, content="câu lệnh for",
        metadata=ChunkMetadata(
            doc_type="sgk", doc_name="SGK", bai_so=lesson, ten_bai="for",
            muc="Ví dụ", page_number=page, loai_noi_dung="vi_du",
        ),
    )


def test_recall_counts_unique_source_pages_and_mrr_uses_first_hit() -> None:
    query = RetrievalQuery(
        id="q1", query="for", target_bai=20,
        relevant=[RelevantPage(doc_type="sgk", bai_so=20, page_number=105, source_chunk_id="a")],
    )
    results = [chunk("other", 104), chunk("a", 105), chunk("b", 105)]
    assert score_query(query, results) == (1.0, 0.5)
    assert score_query(query, [chunk("other", 104)]) == (0.0, 0.0)


def test_labels_must_match_real_corpus_page(tmp_path) -> None:
    gold = {"doc_type": "sgk", "bai_so": 20, "page_number": 105, "source_chunk_id": "a"}
    path = tmp_path / "queries.json"
    rows = [{"id": str(index), "query": "for", "target_bai": 20, "relevant": [gold]}
            for index in range(30)]
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert len(load_queries(path, {"a": chunk("a", 105)})) == 30
    rows[0]["relevant"][0] = {**gold, "page_number": 106}
    path.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid source page"):
        load_queries(path, {"a": chunk("a", 105)})

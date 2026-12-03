"""Lesson-scope and fusion behavior at the hybrid retrieval boundary."""

from unittest.mock import Mock

import pytest
from src.rag.exceptions import SyllabusScopeViolationError
from src.rag.hybrid_search import HybridSearchService
from src.rag.indexing.bm25_repository import PersistentBM25Repository
from src.rag.models import ChunkMetadata, DocumentChunk
from src.rag.tokenizers.vietnamese_tokenizer import PyViVietnameseTokenizer


def chunk(lesson: int, content: str) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=f"lesson-{lesson}",
        content=content,
        metadata=ChunkMetadata(
            doc_type="sgk",
            doc_name="Tin học 10 KNTT",
            bai_so=lesson,
            ten_bai={19: "if", 20: "for", 21: "while"}[lesson],
            muc="Ví dụ",
            page_number=lesson + 80,
            loai_noi_dung="vi_du",
        ),
    )


def test_hybrid_search_combines_prior_lesson_and_excludes_future_lesson() -> None:
    prior = chunk(19, "Câu lệnh if kiểm tra điều kiện")
    current = chunk(20, "Vòng lặp for có thể kết hợp câu lệnh if")
    future = chunk(21, "Vòng lặp while có thể kết hợp câu lệnh if")
    bm25 = PersistentBM25Repository(PyViVietnameseTokenizer())
    bm25.build_index([prior, current, future])

    vector = Mock()
    vector.similarity_search.return_value = [(current, 0.9), (prior, 0.8)]
    embeddings = Mock()
    embeddings.embed_query.return_value = [0.1, 0.2]
    service = HybridSearchService(bm25, vector, embeddings, candidate_count=3)

    hits = service.search("câu lệnh if trong vòng lặp for", target_bai=20)

    assert {hit.chunk_id for hit, _ in hits} == {prior.chunk_id, current.chunk_id}
    assert len(hits) == 2
    assert all(hit.metadata.bai_so <= 20 for hit, _ in hits)
    vector.similarity_search.assert_called_once_with([0.1, 0.2], top_k=5, target_bai=20)


def test_hybrid_search_rejects_out_of_scope_repository_result() -> None:
    future = chunk(21, "while")
    bm25 = Mock()
    bm25.search.return_value = [(future, 100.0)]
    vector = Mock()
    vector.similarity_search.return_value = []
    embeddings = Mock()
    embeddings.embed_query.return_value = [0.1]

    with pytest.raises(SyllabusScopeViolationError):
        HybridSearchService(bm25, vector, embeddings).search("for", target_bai=20)

    bm25.search.assert_called_once_with("for", top_k=20, target_bai=20)
    vector.similarity_search.assert_called_once_with([0.1], top_k=20, target_bai=20)


def test_hybrid_search_fuses_duplicate_chunk_and_keeps_metadata() -> None:
    prior = chunk(19, "if")
    current = chunk(20, "for")
    bm25 = Mock()
    bm25.search.return_value = [(prior, 8.0), (current, 5.0)]
    vector = Mock()
    vector.similarity_search.return_value = [(current, 0.9), (prior, 0.7)]
    embeddings = Mock()
    embeddings.embed_query.return_value = [0.1]

    hits = HybridSearchService(bm25, vector, embeddings).search("if for", 20, top_k=2)

    assert len(hits) == 2
    assert {hit.chunk_id for hit, _ in hits} == {prior.chunk_id, current.chunk_id}
    assert all(hit.metadata.page_number == hit.metadata.bai_so + 80 for hit, _ in hits)
    assert hits[0][1] == hits[1][1]


def test_hybrid_search_rejects_conflicting_chunks_and_bad_requests() -> None:
    prior = chunk(19, "if")
    bm25 = Mock()
    bm25.search.return_value = [(prior, 1.0)]
    vector = Mock()
    vector.similarity_search.return_value = [(prior.model_copy(update={"content": "other"}), 1.0)]
    embeddings = Mock()
    embeddings.embed_query.return_value = [0.1]
    service = HybridSearchService(bm25, vector, embeddings)

    with pytest.raises(ValueError, match="Conflicting chunk"):
        service.search("if", 20)
    for query, lesson, top_k in ((" ", 20, 5), ("if", 30, 5), ("if", 20, 0)):
        with pytest.raises(ValueError):
            service.search(query, lesson, top_k)

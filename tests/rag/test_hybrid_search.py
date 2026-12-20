"""Lesson-scope and fusion behavior at the hybrid retrieval boundary."""

from unittest.mock import Mock, patch

import pytest
from src.rag.exceptions import SyllabusScopeViolationError
from src.rag.hybrid_search import CrossEncoderReranker, HybridSearchService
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


def test_lexical_and_neural_rank_fusion_uses_a_bounded_candidate_pool() -> None:
    first = chunk(19, "condition")
    match = chunk(20, "for range")
    third = chunk(21, "while")
    bm25, vector, reranker = Mock(), Mock(), Mock()
    bm25.search.return_value = [(first, 3), (match, 2), (third, 1)]
    vector.similarity_search.return_value = []
    reranker.score.return_value = [0.7, 0.9]
    service = HybridSearchService(
        bm25, vector, Mock(), candidate_count=2, reranker=reranker,
        lexical_tokenizer=PyViVietnameseTokenizer(),
    )
    hits = service.search("for range", 21, top_k=1)
    bm25.search.assert_called_once_with("for range", top_k=4, target_bai=21)
    reranker.score.assert_called_once_with("for range", [first.content, match.content])
    assert hits == [(match, pytest.approx(2 / 61))]


def test_requested_material_keeps_prior_lesson_as_fallback() -> None:
    prior = chunk(19, "if")
    example = chunk(20, "for")
    theory = example.model_copy(update={"chunk_id": "theory"})
    theory.metadata = example.metadata.model_copy(update={"loai_noi_dung": "ly_thuyet"})
    bm25, vector, reranker = Mock(), Mock(), Mock()
    bm25.search.return_value = [(prior, 3), (theory, 2), (example, 1)]
    vector.similarity_search.return_value = []
    reranker.score.return_value = [0.9, 0.8, 0.7]
    service = HybridSearchService(bm25, vector, Mock(), reranker=reranker)
    assert [c for c, _ in service.search("Ví dụ bài 20", 20)] == [theory, example, prior]
    assert [c for c, _ in service.search("Python", 20)] == [prior, theory, example]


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


def test_reranker_reorders_all_candidates_before_top_k() -> None:
    prior = chunk(19, "Ví dụ câu lệnh if")
    current = chunk(20, "Ví dụ vòng lặp for")
    bm25 = Mock()
    bm25.search.return_value = [(prior, 10.0), (current, 5.0)]
    vector = Mock()
    vector.similarity_search.return_value = [(prior, 0.9), (current, 0.8)]
    embeddings = Mock()
    embeddings.embed_query.return_value = [0.1]
    reranker = Mock()
    reranker.score.return_value = [0.1, 0.9]

    hits = HybridSearchService(
        bm25, vector, embeddings, reranker=reranker
    ).search("vòng lặp for", 20, top_k=1)

    reranker.score.assert_called_once_with(
        "vòng lặp for", [prior.content, current.content]
    )
    assert hits == [(current, 0.9)]
    bm25.search.assert_called_once_with("vòng lặp for", top_k=20, target_bai=20)
    vector.similarity_search.assert_called_once_with([0.1], top_k=20, target_bai=20)


def test_reranker_handles_empty_and_short_candidate_lists() -> None:
    prior = chunk(19, "Ví dụ câu lệnh if")
    bm25 = Mock()
    vector = Mock()
    embeddings = Mock()
    embeddings.embed_query.return_value = [0.1]
    reranker = Mock()
    service = HybridSearchService(bm25, vector, embeddings, reranker=reranker)

    bm25.search.return_value = []
    vector.similarity_search.return_value = []
    assert service.search("if", 20) == []
    reranker.score.assert_not_called()

    bm25.search.return_value = [(prior, 1.0)]
    reranker.score.return_value = [0.7]
    assert service.search("if", 20, top_k=5) == [(prior, 0.7)]
    reranker.score.assert_called_once_with("if", [prior.content])


def test_reranker_rejects_bad_scores_and_future_lesson() -> None:
    prior = chunk(19, "if")
    future = chunk(21, "while")
    bm25 = Mock()
    bm25.search.return_value = [(prior, 1.0)]
    vector = Mock()
    vector.similarity_search.return_value = []
    embeddings = Mock()
    embeddings.embed_query.return_value = [0.1]
    reranker = Mock()
    service = HybridSearchService(bm25, vector, embeddings, reranker=reranker)

    for scores in ([], [float("nan")], [0.2, 0.3]):
        reranker.score.return_value = scores
        with pytest.raises(ValueError, match="Reranker"):
            service.search("if", 20)

    bm25.search.return_value = [(future, 1.0)]
    reranker.reset_mock()
    with pytest.raises(SyllabusScopeViolationError):
        service.search("while", 20)
    reranker.score.assert_not_called()


def test_cross_encoder_adapter_scores_original_query_passage_pairs() -> None:
    import sys
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    model_type = MagicMock()
    model_type.return_value.predict.return_value = [0.4, 0.8]
    fake_st = SimpleNamespace(CrossEncoder=model_type)
    with patch.dict(sys.modules, {"sentence_transformers": fake_st}):
        reranker = CrossEncoderReranker("example-model")
        assert reranker.score("vòng lặp for", ["đoạn if", "đoạn for"]) == [0.4, 0.8]
        assert reranker.score("vòng lặp for", []) == []

    model_type.assert_called_once_with("example-model")
    model_type.return_value.predict.assert_called_once_with(
        [("vòng lặp for", "đoạn if"), ("vòng lặp for", "đoạn for")]
    )

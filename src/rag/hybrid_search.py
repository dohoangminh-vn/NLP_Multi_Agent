"""Combine sparse and dense curriculum retrieval within a lesson boundary."""

from __future__ import annotations

import math
import re

from src.rag.interfaces import (
    BM25IndexRepository,
    EmbeddingProvider,
    PassageReranker,
    VectorIndexRepository,
    VietnameseTokenizer,
)
from src.rag.models import DocumentChunk


class CrossEncoderReranker:
    """Adapter for a sentence-transformers Cross-Encoder model."""

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(model_name)

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        pairs = [(query, passage) for passage in passages]
        return [float(score) for score in self._model.predict(pairs)]


class HybridSearchService:
    """Fuse independently ranked BM25 and dense results by stable chunk ID."""

    def __init__(
        self,
        bm25: BM25IndexRepository,
        vector: VectorIndexRepository,
        embeddings: EmbeddingProvider,
        candidate_count: int = 20,
        rrf_constant: int = 60,
        reranker: PassageReranker | None = None,
        include_passage_metadata: bool = False,
        prefer_requested_lesson: bool = True,
        lexical_tokenizer: VietnameseTokenizer | None = None,
    ) -> None:
        if candidate_count < 1 or rrf_constant < 1:
            raise ValueError("candidate_count and rrf_constant must be positive")
        self._bm25 = bm25
        self._vector = vector
        self._embeddings = embeddings
        self._candidate_count = candidate_count
        self._rrf_constant = rrf_constant
        self._reranker = reranker
        self._include_passage_metadata = include_passage_metadata
        self._prefer_requested_lesson = prefer_requested_lesson
        self._lexical_tokenizer = lexical_tokenizer

    def search(
        self, query: str, target_bai: int, top_k: int = 5
    ) -> list[tuple[DocumentChunk, float]]:
        """Return scoped, deduplicated candidates with reciprocal-rank fusion scores."""
        if not query.strip():
            raise ValueError("query must not be empty")
        if not 16 <= target_bai <= 29:
            raise ValueError("target_bai must be between 16 and 29")
        if top_k < 1:
            raise ValueError("top_k must be positive")

        candidate_count = max(top_k, self._candidate_count)
        use_lexical = self._lexical_tokenizer is not None and self._reranker is not None
        branch_depth = 2 * candidate_count if use_lexical else candidate_count
        sparse_hits = self._bm25.search(query, top_k=branch_depth, target_bai=target_bai)
        dense_hits = self._vector.similarity_search(
            self._embeddings.embed_query(query),
            top_k=branch_depth,
            target_bai=target_bai,
        )

        chunks: dict[str, DocumentChunk] = {}
        scores: dict[str, float] = {}
        for hits in (sparse_hits, dense_hits):
            for rank, (chunk, _) in enumerate(hits, start=1):
                chunk.validate_scope(target_bai)
                existing = chunks.get(chunk.chunk_id)
                if existing is not None and existing != chunk:
                    raise ValueError(f"Conflicting chunk data for {chunk.chunk_id}")
                chunks[chunk.chunk_id] = chunk
                scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1 / (
                    self._rrf_constant + rank
                )

        ranked_ids = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
        if self._reranker is None or not ranked_ids:
            return [(chunks[chunk_id], scores[chunk_id]) for chunk_id in ranked_ids[:top_k]]

        if use_lexical:
            ranked_ids = ranked_ids[:candidate_count]
        passages = [self._passage_text(chunks[chunk_id]) for chunk_id in ranked_ids]
        relevance_scores = self._reranker.score(query, passages)
        if len(relevance_scores) != len(ranked_ids) or any(
            not math.isfinite(score) for score in relevance_scores
        ):
            raise ValueError("Reranker must return one finite score per candidate")

        reranked = sorted(
            zip(ranked_ids, relevance_scores, strict=True),
            key=lambda item: (-item[1], -scores[item[0]], item[0]),
        )
        if self._lexical_tokenizer is not None:
            reranked = self._combine_lexical_ranks(
                query, chunks, ranked_ids, reranked, self._lexical_tokenizer
            )
        if self._prefer_requested_lesson:
            lessons = set(re.findall(r"\bbài\s+(\d+)\b", query.casefold()))
            if len(lessons) == 1:
                lesson = int(lessons.pop())
                reranked.sort(key=lambda hit: chunks[hit[0]].metadata.bai_so == lesson, reverse=True)
        return [(chunks[chunk_id], score) for chunk_id, score in reranked[:top_k]]

    def _combine_lexical_ranks(
        self,
        query: str,
        chunks: dict[str, DocumentChunk],
        ranked_ids: list[str],
        reranked: list[tuple[str, float]],
        tokenizer: VietnameseTokenizer,
    ) -> list[tuple[str, float]]:
        """Fuse neural and lexical ranks, retaining the candidate order for ties."""
        query_tokens = tokenizer.tokenize(query)
        terms = set(query_tokens)
        pairs = set(zip(query_tokens, query_tokens[1:], strict=False))

        def lexical_score(chunk_id: str) -> float:
            tokens = tokenizer.tokenize(chunks[chunk_id].content)
            bigrams = set(zip(tokens, tokens[1:], strict=False))
            return len(terms.intersection(tokens)) / max(1, len(terms)) + (
                0.5 * len(pairs & bigrams) / max(1, len(pairs))
            )

        lexical_order = sorted(ranked_ids, key=lexical_score, reverse=True)
        fused = {cid: 1 / (self._rrf_constant + rank)
                 for rank, cid in enumerate(lexical_order, 1)}
        for rank, (cid, _) in enumerate(reranked, 1):
            fused[cid] += 1 / (self._rrf_constant + rank)
        return sorted(((cid, fused[cid]) for cid in ranked_ids),
                          key=lambda hit: -hit[1])

    def _passage_text(self, chunk: DocumentChunk) -> str:
        if not self._include_passage_metadata:
            return chunk.content
        metadata = chunk.metadata
        labels = {"ly_thuyet": "Lý thuyết", "vi_du": "Ví dụ", "bai_tap": "Bài tập", "yccd": "Yêu cầu cần đạt"}
        return (
            f"Bài {metadata.bai_so} {metadata.ten_bai}. {metadata.muc}. "
            f"{labels[metadata.loai_noi_dung]}.\n{chunk.content}"
        )

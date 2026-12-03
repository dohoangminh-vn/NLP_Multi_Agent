"""Combine sparse and dense curriculum retrieval within a lesson boundary."""

from __future__ import annotations

from src.rag.interfaces import BM25IndexRepository, EmbeddingProvider, VectorIndexRepository
from src.rag.models import DocumentChunk


class HybridSearchService:
    """Fuse independently ranked BM25 and dense results by stable chunk ID."""

    def __init__(
        self,
        bm25: BM25IndexRepository,
        vector: VectorIndexRepository,
        embeddings: EmbeddingProvider,
        candidate_count: int = 20,
        rrf_constant: int = 60,
    ) -> None:
        if candidate_count < 1 or rrf_constant < 1:
            raise ValueError("candidate_count and rrf_constant must be positive")
        self._bm25 = bm25
        self._vector = vector
        self._embeddings = embeddings
        self._candidate_count = candidate_count
        self._rrf_constant = rrf_constant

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
        sparse_hits = self._bm25.search(query, top_k=candidate_count, target_bai=target_bai)
        dense_hits = self._vector.similarity_search(
            self._embeddings.embed_query(query),
            top_k=candidate_count,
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
        return [(chunks[chunk_id], scores[chunk_id]) for chunk_id in ranked_ids[:top_k]]

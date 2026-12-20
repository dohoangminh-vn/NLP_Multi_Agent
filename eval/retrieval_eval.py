"""Compare scoped BM25, dense, and hybrid retrieval on source-checked queries."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from pathlib import Path

from pydantic import BaseModel, Field
from src.rag.config import RAGConfig
from src.rag.hybrid_search import CrossEncoderReranker, HybridSearchService
from src.rag.indexing import PersistentBM25Repository, QdrantVectorRepository
from src.rag.ingest import SentenceTransformerEmbeddingProvider
from src.rag.models import DocumentChunk
from src.rag.tokenizers import PyViVietnameseTokenizer

RANK_DEPTH = 20
RECALL_DEPTH = 5


class RelevantPage(BaseModel):
    doc_type: str
    bai_so: int
    page_number: int
    source_chunk_id: str

    def key(self) -> tuple[str, int, int]:
        return self.doc_type, self.bai_so, self.page_number


class RetrievalQuery(BaseModel):
    id: str
    query: str = Field(min_length=1)
    target_bai: int = Field(ge=16, le=29)
    relevant: list[RelevantPage] = Field(min_length=1)


def load_queries(path: Path, corpus: dict[str, DocumentChunk]) -> list[RetrievalQuery]:
    queries = [RetrievalQuery.model_validate(row) for row in json.loads(path.read_text(encoding="utf-8"))]
    if not 30 <= len(queries) <= 50 or len({item.id for item in queries}) != len(queries):
        raise ValueError("Expected 30-50 unique retrieval queries")
    for item in queries:
        for label in item.relevant:
            source = corpus[label.source_chunk_id]
            actual = (source.metadata.doc_type, source.metadata.bai_so, source.metadata.page_number)
            if label.key() != actual or label.bai_so > item.target_bai:
                raise ValueError(f"Invalid source page label in {item.id}")
    return queries


def score_query(query: RetrievalQuery, chunks: list[DocumentChunk]) -> tuple[float, float]:
    gold = {label.key() for label in query.relevant}
    seen: set[tuple[str, int, int]] = set()
    first_rank = 0
    for rank, chunk in enumerate(chunks, start=1):
        chunk.validate_scope(query.target_bai)
        key = (chunk.metadata.doc_type, chunk.metadata.bai_so, chunk.metadata.page_number)
        if key in gold and first_rank == 0:
            first_rank = rank
        if rank <= RECALL_DEPTH and key in gold:
            seen.add(key)
    return len(seen) / len(gold), 1 / first_rank if first_rank else 0.0


def recall_at_k(
    ranked_relevance: Sequence[object],
    gold: Iterable[object],
    k: int = 5,
) -> float | None:
    """Recall@k = |gold ∩ top-k| / |gold| over ranked item identifiers."""
    gold_set = set(gold)
    if not gold_set:
        return None
    hit = gold_set.intersection(ranked_relevance[:k])
    return len(hit) / len(gold_set)


def reciprocal_rank(
    ranked: Sequence[object],
    gold: Iterable[object],
) -> float | None:
    """Reciprocal rank of the first gold item (0.0 if absent, None if gold is empty)."""
    gold_set = set(gold)
    if not gold_set:
        return None
    for rank, item in enumerate(ranked, start=1):
        if item in gold_set:
            return 1.0 / rank
    return 0.0


def evaluate(queries: list[RetrievalQuery], search) -> dict[str, float]:
    scores = [score_query(item, [chunk for chunk, _ in search(item)]) for item in queries]
    return {
        "recall_at_5": sum(recall for recall, _ in scores) / len(scores),
        "mrr_at_20": sum(rr for _, rr in scores) / len(scores),
    }


def main() -> None:
    config = RAGConfig()
    corpus_path = config.processed_dir / "chunks.jsonl"
    corpus_bytes = corpus_path.read_bytes()
    corpus = {
        chunk.chunk_id: chunk
        for chunk in (
            DocumentChunk.model_validate_json(line)
            for line in corpus_bytes.decode("utf-8").splitlines()
        )
    }
    queries = load_queries(Path(__file__).with_name("retrieval_queries.json"), corpus)
    embeddings = SentenceTransformerEmbeddingProvider(config.embedding_model_name)
    bm25 = PersistentBM25Repository(PyViVietnameseTokenizer())
    bm25.build_index(list(corpus.values()))
    vector = QdrantVectorRepository(
        config.qdrant_storage_path, f"{config.qdrant_collection_name}_eval", embeddings.dimension
    )
    try:
        vector.clear()
        vector.upsert_chunks(
            list(corpus.values()), embeddings.embed_texts([chunk.content for chunk in corpus.values()])
        )
        reranker = CrossEncoderReranker(config.reranker_model_name)
        hybrid = HybridSearchService(
            bm25, vector, embeddings, reranker=reranker, lexical_tokenizer=PyViVietnameseTokenizer()
        )
        contextual = HybridSearchService(
            bm25, vector, embeddings, reranker=reranker, include_passage_metadata=True,
            prefer_requested_lesson=False,
        )
        results = {
            "bm25": evaluate(queries, lambda item: bm25.search(item.query, RANK_DEPTH, item.target_bai)),
            "dense": evaluate(queries, lambda item: vector.similarity_search(
                embeddings.embed_query(item.query), RANK_DEPTH, item.target_bai
            )),
            "hybrid_reranked": evaluate(
                queries, lambda item: hybrid.search(item.query, item.target_bai, RANK_DEPTH)
            ),
            "hybrid_with_metadata": evaluate(
                queries, lambda item: contextual.search(item.query, item.target_bai, RANK_DEPTH)
            ),
        }
    finally:
        vector.close()
    report = {
        "query_count": len(queries), "corpus_chunks": len(corpus),
        "corpus_sha256": hashlib.sha256(corpus_bytes).hexdigest(),
        "embedding_model": config.embedding_model_name,
        "reranker_model": config.reranker_model_name,
        "recall_depth": RECALL_DEPTH, "mrr_depth": RANK_DEPTH,
        "results": results,
        "hybrid_targets_met": (
            results["hybrid_reranked"]["recall_at_5"] >= 0.90
            and results["hybrid_reranked"]["mrr_at_20"] >= 0.85
        ),
    }
    output = Path(__file__).with_name("retrieval_report.json")
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

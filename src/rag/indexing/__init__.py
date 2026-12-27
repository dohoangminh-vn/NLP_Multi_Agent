"""Persistent sparse and dense index repositories (lazy optional Qdrant import)."""

from src.rag.indexing.bm25_repository import PersistentBM25Repository


def __getattr__(name: str):
    if name == "QdrantVectorRepository":
        from src.rag.indexing.vector_repository import QdrantVectorRepository

        return QdrantVectorRepository
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["PersistentBM25Repository", "QdrantVectorRepository"]

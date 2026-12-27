"""Abstract interfaces (Protocols) for parser, chunker, tokenizer, and index repositories."""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from src.rag.models import DocumentChunk, ParsedPage

if TYPE_CHECKING:
    from src.agents.pedagogy_enrichment import LessonEnrichment
    from src.agents.retriever import CoverageReport
    from src.rag.figures.models import BoundingBox, FigureCandidate
    from src.rag.taxonomy import LessonTaxonomy


@runtime_checkable
class DocumentParser(Protocol):
    """Strategy for layout-aware PDF document parsing."""

    def parse_document(
        self,
        file_path: Path,
        start_page: int | None = None,
        end_page: int | None = None,
    ) -> list[ParsedPage]:
        """Parse PDF pages within range into Markdown with layout preservation."""
        ...


@runtime_checkable
class DocumentChunker(Protocol):
    """Strategy for hierarchical curriculum chunking and metadata enrichment."""

    def chunk_pages(self, pages: list[ParsedPage]) -> list[DocumentChunk]:
        """Split parsed Markdown pages into structured chunks without breaking code/tables."""
        ...


@runtime_checkable
class VietnameseTokenizer(Protocol):
    """Strategy for Vietnamese word segmentation with programming token preservation."""

    def tokenize(self, text: str) -> list[str]:
        """Tokenize text into search tokens, preserving Python keywords and symbols."""
        ...

    def segment_words(self, text: str) -> str:
        """Join compound words with underscores while leaving code tokens intact."""
        ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Interface for generating dense vector embeddings."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Batch generate embeddings for multiple document chunks."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Generate embedding vector for a search query."""
        ...

    @property
    def dimension(self) -> int:
        """Return embedding vector dimension."""
        ...


@runtime_checkable
class PassageReranker(Protocol):
    """Score query and passage pairs in the same order as the input passages."""

    def score(self, query: str, passages: list[str]) -> list[float]:
        """Return one relevance score for each passage."""
        ...


@runtime_checkable
class BM25IndexRepository(Protocol):
    """Repository for building, persisting, and querying BM25 index with syllabus filters."""

    def build_index(self, chunks: list[DocumentChunk]) -> None:
        """Build BM25 sparse index over document chunks."""
        ...

    def search(
        self,
        query: str,
        top_k: int = 5,
        target_bai: int | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        """Query index and return top_k chunks with scores, enforcing bai_so <= target_bai."""
        ...

    def save(self, path: Path) -> None:
        """Persist BM25 index and chunk corpus to disk."""
        ...

    def load(self, path: Path) -> None:
        """Load persisted BM25 index from disk."""
        ...


@runtime_checkable
class VectorIndexRepository(Protocol):
    """Repository for dense vector storage (Qdrant) with metadata filtering."""

    def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        """Upsert chunks and embeddings into collection."""
        ...

    def similarity_search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        target_bai: int | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        """Dense similarity search with metadata filter bai_so <= target_bai."""
        ...

    def count(self) -> int:
        """Return total number of vectors in collection."""
        ...

    def clear(self) -> None:
        """Remove existing vectors before an explicitly requested rebuild."""
        ...


@runtime_checkable
class FigureLocator(Protocol):
    """Offline adapter for proposing candidate figure bounding boxes from a PDF."""

    def locate_figures(
        self,
        pdf_path: Path,
        start_page: int | None = None,
        end_page: int | None = None,
    ) -> list[FigureCandidate]:
        """Scan PDF pages and return candidate figure regions without leaking library types."""
        ...


@runtime_checkable
class FigureRenderer(Protocol):
    """Adapter for rendering a PDF bounding box region to PNG bytes."""

    def render_crop(
        self,
        pdf_path: Path,
        pdf_page: int,
        bbox: BoundingBox,
        dpi: int = 300,
    ) -> bytes:
        """Render the cropped region on pdf_page at the requested DPI as PNG bytes."""
        ...


@runtime_checkable
class XObjectFigureExtractor(Protocol):
    """Optional interface for extracting raw embedded XObject images from a PDF page."""

    def extract_xobject(
        self,
        pdf_path: Path,
        pdf_page: int,
        xobject_index: int,
    ) -> bytes:
        """Extract the embedded image at xobject_index on 1-based pdf_page as PNG bytes."""
        ...


@runtime_checkable
class LessonFigureCatalog(Protocol):
    """Read-only catalog for querying reviewed textbook figures by lesson number."""

    def has_figures(self, bai_so: int) -> bool:
        """Return True when the lesson has at least one reviewed figure in the catalog."""
        ...

    def list_figure_hints(self, bai_so: int) -> tuple[str, ...]:
        """Return immutable figure captions/hints for the given lesson."""
        ...


@runtime_checkable
class EvidenceGrader(Protocol):
    """Strategy for grading retrieved curriculum chunks against lesson requirements."""

    def grade(self, chunks: list[DocumentChunk], lesson: LessonTaxonomy) -> CoverageReport:
        """Evaluate evidence coverage for a target lesson."""
        ...


@runtime_checkable
class QueryRewriteStrategy(Protocol):
    """Strategy for generating targeted follow-up retrieval queries for missing evidence."""

    def rewrite(
        self,
        lesson: LessonTaxonomy,
        coverage: CoverageReport,
        attempted_queries: Collection[str] | None = None,
    ) -> str:
        """Generate a follow-up query targeting missing evidence components."""
        ...


@runtime_checkable
class PedagogicalEnrichmentProvider(Protocol):
    """Read-only provider for verified per-lesson pedagogical enrichment data."""

    def get_enrichment(self, bai_so: int) -> LessonEnrichment | None:
        """Return verified 5-component pedagogical enrichment for bai_so, or None."""
        ...

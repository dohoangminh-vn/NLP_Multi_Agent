"""Curriculum retrieval with bounded coverage checks and query refinement."""

from __future__ import annotations

import inspect
import logging
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Protocol

from src.rag.config import RAGConfig
from src.rag.figures.catalog import ManifestFigureCatalog
from src.rag.interfaces import EvidenceGrader, LessonFigureCatalog, QueryRewriteStrategy
from src.rag.models import DocumentChunk, SourceCitation
from src.rag.taxonomy import LessonTaxonomy, TaxonomyProvider

logger = logging.getLogger(__name__)


class CurriculumSearch(Protocol):
    def search(
        self, query: str, target_bai: int, top_k: int = 5
    ) -> list[tuple[DocumentChunk, float]]: ...


@dataclass(frozen=True)
class EvidencePolicy:
    """Immutable policy specifying which evidence components are required per lesson."""

    require_yccd: bool = True
    require_theory: bool = True
    require_example: bool = True
    require_visual: bool = False
    require_exercise: bool = False


@dataclass(frozen=True)
class CoverageReport:
    missing_yccd_ids: tuple[str, ...]
    missing_example: bool
    missing_context: bool
    missing_visual: bool = False
    missing_exercise: bool = False

    @property
    def is_complete(self) -> bool:
        return not (
            self.missing_yccd_ids
            or self.missing_example
            or self.missing_context
            or self.missing_visual
            or self.missing_exercise
        )


@dataclass(frozen=True)
class RetrievalResult:
    retrieved_chunks: list[SourceCitation]
    coverage: CoverageReport
    attempts: int


class DocumentGrader:
    """Check target-lesson YCCDs and teaching evidence components via EvidencePolicy."""

    def __init__(
        self,
        policy: EvidencePolicy | None = None,
        figure_catalog: LessonFigureCatalog | None = None,
    ) -> None:
        self._policy = policy or EvidencePolicy()
        self._figure_catalog = figure_catalog

    def grade(self, chunks: list[DocumentChunk], lesson: LessonTaxonomy) -> CoverageReport:
        current = [chunk for chunk in chunks if chunk.metadata.bai_so == lesson.bai_so]
        if self._policy.require_yccd:
            covered_ids = {item for chunk in current for item in chunk.metadata.yccd_ids}
            expected_ids = {item.yccd_id for item in lesson.yccd_items}
            missing_yccd = tuple(sorted(expected_ids - covered_ids))
        else:
            missing_yccd = ()

        missing_example = self._policy.require_example and not any(
            chunk.metadata.loai_noi_dung == "vi_du" for chunk in current
        )
        missing_context = self._policy.require_theory and not any(
            chunk.metadata.loai_noi_dung == "ly_thuyet" for chunk in current
        )
        lesson_has_figures = (
            self._policy.require_visual
            and self._figure_catalog is not None
            and self._figure_catalog.has_figures(lesson.bai_so)
        )
        missing_visual = lesson_has_figures and not any(
            chunk.metadata.modality == "figure" for chunk in current
        )
        missing_exercise = self._policy.require_exercise and not any(
            chunk.metadata.loai_noi_dung == "bai_tap" for chunk in current
        )
        return CoverageReport(
            missing_yccd_ids=missing_yccd,
            missing_example=missing_example,
            missing_context=missing_context,
            missing_visual=missing_visual,
            missing_exercise=missing_exercise,
        )


class QueryRewriter:
    """Generate targeted, non-repeating queries for missing evidence components."""

    def __init__(self, figure_catalog: LessonFigureCatalog | None = None) -> None:
        self._figure_catalog = figure_catalog

    def build_candidates(
        self,
        lesson: LessonTaxonomy,
        coverage: CoverageReport,
    ) -> list[str]:
        """Build ordered candidate queries covering all missing evidence components."""
        candidates: list[str] = []
        yccd_by_id = {item.yccd_id: item for item in lesson.yccd_items}
        for yccd_id in coverage.missing_yccd_ids:
            item = yccd_by_id.get(yccd_id)
            if item is not None:
                candidates.append(
                    f"Bài {lesson.bai_so} {lesson.ten_bai} {item.description} {' '.join(item.keywords)}"
                )
        if coverage.missing_example:
            candidates.append(f"Bài {lesson.bai_so} {lesson.ten_bai} ví dụ Python minh họa")
        if coverage.missing_context:
            candidates.append(
                f"Bài {lesson.bai_so} {lesson.ten_bai} lý thuyết giải thích khái niệm"
            )
        if coverage.missing_visual:
            hints = (
                self._figure_catalog.list_figure_hints(lesson.bai_so)
                if self._figure_catalog is not None
                else ()
            )
            for hint in hints:
                candidates.append(f"Bài {lesson.bai_so} {lesson.ten_bai} {hint}")
            candidates.append(
                f"Bài {lesson.bai_so} {lesson.ten_bai} hình minh họa sơ đồ khối"
            )
        if coverage.missing_exercise:
            candidates.append(
                f"Bài {lesson.bai_so} {lesson.ten_bai} bài tập luyện tập vận dụng"
            )
        return candidates

    def rewrite(
        self,
        lesson: LessonTaxonomy,
        coverage: CoverageReport,
        attempted_queries: Collection[str] | None = None,
    ) -> str:
        candidates = self.build_candidates(lesson, coverage)
        if not candidates:
            return f"Bài {lesson.bai_so} {lesson.ten_bai} lý thuyết giải thích khái niệm"
        tried = set(attempted_queries or ())
        for candidate in candidates:
            if candidate not in tried:
                return candidate
        return candidates[0]


class CurriculumRetriever:
    """Retrieve and accumulate scoped evidence for the graph's retriever node."""

    def __init__(
        self,
        search: CurriculumSearch,
        taxonomy: TaxonomyProvider,
        grader: EvidenceGrader | None = None,
        rewriter: QueryRewriteStrategy | None = None,
        max_attempts: int = 3,
        top_k: int = 5,
    ) -> None:
        if max_attempts < 1 or top_k < 1:
            raise ValueError("max_attempts and top_k must be positive")
        self._search = search
        self._taxonomy = taxonomy
        self._grader = grader or DocumentGrader()
        self._rewriter = rewriter or QueryRewriter()
        self._max_attempts = max_attempts
        self._top_k = top_k

    def retrieve(self, target_bai: int, query: str) -> RetrievalResult:
        lesson = self._taxonomy.get_lesson(target_bai)
        chunks: dict[str, DocumentChunk] = {}
        attempted_queries: set[str] = set()
        coverage = self._grader.grade([], lesson)
        attempts = 0
        for attempts in range(1, self._max_attempts + 1):
            attempted_queries.add(query)
            for chunk, _ in self._search.search(query, target_bai=target_bai, top_k=self._top_k):
                chunk.validate_scope(target_bai)
                previous = chunks.get(chunk.chunk_id)
                if previous is not None and previous != chunk:
                    raise ValueError(f"Conflicting chunk data for {chunk.chunk_id}")
                chunks[chunk.chunk_id] = chunk
            coverage = self._grader.grade(list(chunks.values()), lesson)
            if coverage.is_complete:
                break
            if attempts < self._max_attempts:
                next_query = _rewrite_with_history(
                    self._rewriter, lesson, coverage, attempted_queries
                )
                if next_query in attempted_queries:
                    break
                query = next_query

        if not coverage.is_complete:
            logger.warning(
                "Curriculum retrieval incomplete for lesson %s: "
                "YCCD=%s example=%s context=%s visual=%s exercise=%s",
                target_bai,
                coverage.missing_yccd_ids,
                coverage.missing_example,
                coverage.missing_context,
                coverage.missing_visual,
                coverage.missing_exercise,
            )
        return RetrievalResult(
            retrieved_chunks=[_export_citation(chunk) for chunk in chunks.values()],
            coverage=coverage,
            attempts=attempts,
        )

    def __call__(self, state: Mapping[str, object]) -> dict[str, list[SourceCitation]]:
        """Return only the retriever-owned state field for parallel graph merging."""
        request = state["request"]
        target_bai = (
            request["target_bai"] if isinstance(request, Mapping)
            else request.target_bai
        )
        topic_name = (
            request["topic_name"] if isinstance(request, Mapping)
            else request.topic_name
        )
        result = self.retrieve(target_bai, f"Bài {target_bai} {topic_name}")
        return {"retrieved_chunks": result.retrieved_chunks}


def _export_citation(chunk: DocumentChunk) -> SourceCitation:
    """Preserve verbatim figure_caption for figure chunks and full text for text chunks."""
    if chunk.metadata.modality == "figure":
        return chunk.to_source_citation()
    return chunk.to_source_citation(quoted_text=chunk.content)


def _rewrite_with_history(
    rewriter: QueryRewriteStrategy,
    lesson: LessonTaxonomy,
    coverage: CoverageReport,
    attempted_queries: set[str],
) -> str:
    """Pass attempted_queries when supported by the rewriter signature."""
    params = inspect.signature(rewriter.rewrite).parameters
    if "attempted_queries" in params:
        return rewriter.rewrite(lesson, coverage, attempted_queries=attempted_queries)
    return rewriter.rewrite(lesson, coverage)


def build_curriculum_retriever(
    config: RAGConfig,
    search: CurriculumSearch,
    taxonomy: TaxonomyProvider,
    *,
    figure_catalog: LessonFigureCatalog | None = None,
    max_attempts: int = 3,
    top_k: int = 5,
) -> CurriculumRetriever:
    """Composition root assembling CurriculumRetriever from RAGConfig."""
    policy = EvidencePolicy(
        require_visual=config.require_visual_evidence,
        require_exercise=config.require_exercise_evidence,
    )
    catalog = figure_catalog
    if catalog is None and config.require_visual_evidence:
        catalog = ManifestFigureCatalog.from_config(config)
    return CurriculumRetriever(
        search=search,
        taxonomy=taxonomy,
        grader=DocumentGrader(policy=policy, figure_catalog=catalog),
        rewriter=QueryRewriter(figure_catalog=catalog),
        max_attempts=max_attempts,
        top_k=top_k,
    )


def load_production_retriever(
    config: RAGConfig | None = None,
    *,
    max_attempts: int = 3,
    top_k: int = 5,
) -> tuple[CurriculumRetriever, object]:
    """Load persisted live BM25 + Qdrant runtime indexes with grouped + visual policy.

    Returns (retriever, vector_repo) so the caller can close vector_repo on shutdown.
    """
    from src.rag.hybrid_search import CrossEncoderReranker, HybridSearchService
    from src.rag.indexing import PersistentBM25Repository, QdrantVectorRepository
    from src.rag.ingest import SentenceTransformerEmbeddingProvider
    from src.rag.taxonomy import TaxonomyRepository
    from src.rag.tokenizers import PyViVietnameseTokenizer

    cfg = config or RAGConfig.for_production_runtime()
    taxonomy = TaxonomyRepository.from_json_file(cfg.taxonomy_file)
    tokenizer = PyViVietnameseTokenizer()
    bm25 = PersistentBM25Repository(tokenizer)
    bm25.load(cfg.bm25_index_dir)
    embeddings = SentenceTransformerEmbeddingProvider(cfg.embedding_model_name)
    vector = QdrantVectorRepository(
        cfg.qdrant_storage_path, cfg.qdrant_collection_name, embeddings.dimension
    )
    reranker = CrossEncoderReranker(cfg.reranker_model_name)
    search = HybridSearchService(
        bm25,
        vector,
        embeddings,
        reranker=reranker,
        lexical_tokenizer=tokenizer,
    )
    retriever = build_curriculum_retriever(
        cfg,
        search,
        taxonomy,
        max_attempts=max_attempts,
        top_k=top_k,
    )
    return retriever, vector

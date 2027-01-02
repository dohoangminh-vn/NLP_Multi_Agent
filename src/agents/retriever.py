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


class _SearchHitAdapter:
    """Thin hit adapter exposing .to_citation() for chatbot/workflow consumers."""

    def __init__(self, chunk: DocumentChunk, score: float) -> None:
        self.chunk = chunk
        self.score = score

    def to_citation(self) -> dict[str, object]:
        return _export_citation(self.chunk).model_dump()


class _ChatbotSearchAdapter:
    """Adapter exposing search(query, max_bai, k=5) over a CurriculumSearch backend."""

    def __init__(self, search: CurriculumSearch) -> None:
        self._search = search

    def search(
        self,
        query: str,
        max_bai: int,
        k: int = 5,
    ) -> list[_SearchHitAdapter]:
        hits = self._search.search(query, target_bai=max_bai, top_k=k)
        out: list[_SearchHitAdapter] = []
        for chunk, score in hits:
            chunk.validate_scope(max_bai)
            out.append(_SearchHitAdapter(chunk, score))
        return out


class WorkflowRetrieverAdapter:
    """Bộ chuyển đổi kết nối CurriculumRetriever với đồ thị LangGraph và Chatbot."""

    def __init__(
        self,
        retriever: CurriculumRetriever,
        search: CurriculumSearch,
    ) -> None:
        self._retriever = retriever
        self.searcher = _ChatbotSearchAdapter(search)
        self.last_meta: dict[str, object] = {}

    def retrieve(self, request: object) -> list[object]:
        from src.schemas import SourceCitation as SchemaSourceCitation

        target_bai = (
            int(request["target_bai"])
            if isinstance(request, Mapping)
            else int(request.target_bai)
        )
        topic_name = (
            str(request.get("topic_name", ""))
            if isinstance(request, Mapping)
            else str(getattr(request, "topic_name", ""))
        )
        custom_ids = (
            list(request.get("custom_material_ids") or [])
            if isinstance(request, Mapping)
            else list(getattr(request, "custom_material_ids", None) or [])
        )
        lesson_mode = (
            str(request.get("lesson_mode", "programming"))
            if isinstance(request, Mapping)
            else str(getattr(request, "lesson_mode", "programming"))
        )
        query = f"Bài {target_bai} {topic_name}".strip() if target_bai else topic_name.strip()

        if custom_ids:
            from src.rag.pdf_service import PDFDocumentService

            custom_hits = PDFDocumentService().search_custom_materials(
                custom_ids, query or "kiến thức trọng tâm", top_k=6
            )
            if lesson_mode == "general" or not (16 <= target_bai <= 29):
                self.last_meta = {
                    "rewrites": 0,
                    "attempts": 1,
                    "grade_ok": bool(custom_hits),
                    "missing": [],
                    "source": "custom_pdf",
                }
                return [SchemaSourceCitation.model_validate(c.model_dump()) for c in custom_hits]
        else:
            custom_hits = []

        if lesson_mode == "general" or not (16 <= target_bai <= 29):
            self.last_meta = {"rewrites": 0, "attempts": 1, "grade_ok": False, "missing": ["custom_pdf"]}
            return []

        result = self._retriever.retrieve(target_bai, query)
        missing: list[str] = list(result.coverage.missing_yccd_ids)
        if result.coverage.missing_example:
            missing.append("example")
        if result.coverage.missing_context:
            missing.append("context")
        if result.coverage.missing_visual:
            missing.append("visual")
        if result.coverage.missing_exercise:
            missing.append("exercise")
        self.last_meta = {
            "rewrites": max(0, result.attempts - 1),
            "attempts": result.attempts,
            "grade_ok": result.coverage.is_complete,
            "missing": missing,
        }
        merged = [
            SchemaSourceCitation.model_validate(citation.model_dump())
            for citation in result.retrieved_chunks
        ]
        merged.extend(SchemaSourceCitation.model_validate(c.model_dump()) for c in custom_hits)
        return merged

    def __call__(self, state: Mapping[str, object]) -> dict[str, object]:
        import json

        request = state["request"]
        return {
            "retrieved_chunks": self.retrieve(request),
            "retrieval_meta": json.dumps(self.last_meta, ensure_ascii=False),
        }


_SHARED_WORKFLOW_RETRIEVER: WorkflowRetrieverAdapter | None = None


def build_benchmark_retriever() -> WorkflowRetrieverAdapter:
    """Khởi tạo bộ truy xuất học liệu dùng chung cho luồng soạn giáo án, chatbot và đánh giá."""
    global _SHARED_WORKFLOW_RETRIEVER
    if _SHARED_WORKFLOW_RETRIEVER is not None:
        return _SHARED_WORKFLOW_RETRIEVER

    from src.rag.figures.chunk_builder import load_figure_chunks
    from src.rag.indexing import PersistentBM25Repository
    from src.rag.taxonomy import TaxonomyRepository
    from src.rag.tokenizers import PyViVietnameseTokenizer

    cfg = RAGConfig.for_production_runtime()
    taxonomy = TaxonomyRepository.from_json_file(cfg.taxonomy_file)
    bm25 = PersistentBM25Repository(PyViVietnameseTokenizer())
    if (cfg.bm25_index_dir / "bm25_index.pkl").is_file():
        bm25.load(cfg.bm25_index_dir)
    else:
        corpus_path = (
            cfg.grouped_chunks_file
            if cfg.grouped_chunks_file.is_file()
            else (cfg.processed_dir / "chunks.jsonl")
        )
        chunks = [
            DocumentChunk.model_validate_json(line)
            for line in corpus_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if cfg.include_figures_in_index and cfg.figure_chunks_file.is_file():
            chunks.extend(load_figure_chunks(cfg.figure_chunks_file))
        bm25.build_index(chunks)

    retriever = build_curriculum_retriever(
        cfg,
        bm25,
        taxonomy,
        max_attempts=3,
        top_k=5,
    )
    _SHARED_WORKFLOW_RETRIEVER = WorkflowRetrieverAdapter(retriever, bm25)
    return _SHARED_WORKFLOW_RETRIEVER

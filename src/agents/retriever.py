"""Curriculum retrieval with bounded coverage checks and query refinement."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from src.rag.models import DocumentChunk, SourceCitation
from src.rag.taxonomy import LessonTaxonomy, TaxonomyProvider

logger = logging.getLogger(__name__)


class CurriculumSearch(Protocol):
    def search(
        self, query: str, target_bai: int, top_k: int = 5
    ) -> list[tuple[DocumentChunk, float]]: ...


@dataclass(frozen=True)
class CoverageReport:
    missing_yccd_ids: tuple[str, ...]
    missing_example: bool
    missing_context: bool

    @property
    def is_complete(self) -> bool:
        return not (self.missing_yccd_ids or self.missing_example or self.missing_context)


@dataclass(frozen=True)
class RetrievalResult:
    retrieved_chunks: list[SourceCitation]
    coverage: CoverageReport
    attempts: int


class DocumentGrader:
    """Check target-lesson YCCDs and teaching content using verified metadata."""

    def grade(self, chunks: list[DocumentChunk], lesson: LessonTaxonomy) -> CoverageReport:
        current = [chunk for chunk in chunks if chunk.metadata.bai_so == lesson.bai_so]
        covered_ids = {item for chunk in current for item in chunk.metadata.yccd_ids}
        expected_ids = {item.yccd_id for item in lesson.yccd_items}
        return CoverageReport(
            missing_yccd_ids=tuple(sorted(expected_ids - covered_ids)),
            missing_example=not any(
                chunk.metadata.loai_noi_dung == "vi_du" for chunk in current
            ),
            missing_context=not any(
                chunk.metadata.loai_noi_dung == "ly_thuyet" for chunk in current
            ),
        )


class QueryRewriter:
    """Target the first missing requirement with taxonomy wording."""

    def rewrite(self, lesson: LessonTaxonomy, coverage: CoverageReport) -> str:
        if coverage.missing_yccd_ids:
            missing = next(
                item for item in lesson.yccd_items
                if item.yccd_id == coverage.missing_yccd_ids[0]
            )
            return f"Bài {lesson.bai_so} {lesson.ten_bai} {missing.description} {' '.join(missing.keywords)}"
        if coverage.missing_example:
            return f"Bài {lesson.bai_so} {lesson.ten_bai} ví dụ Python minh họa"
        return f"Bài {lesson.bai_so} {lesson.ten_bai} lý thuyết giải thích khái niệm"


class CurriculumRetriever:
    """Retrieve and accumulate scoped evidence for the graph's retriever node."""

    def __init__(
        self,
        search: CurriculumSearch,
        taxonomy: TaxonomyProvider,
        grader: DocumentGrader | None = None,
        rewriter: QueryRewriter | None = None,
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
        coverage = self._grader.grade([], lesson)
        attempts = 0
        for attempts in range(1, self._max_attempts + 1):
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
                query = self._rewriter.rewrite(lesson, coverage)

        if not coverage.is_complete:
            logger.warning(
                "Curriculum retrieval incomplete for lesson %s: YCCD=%s example=%s context=%s",
                target_bai, coverage.missing_yccd_ids,
                coverage.missing_example, coverage.missing_context,
            )
        return RetrievalResult(
            retrieved_chunks=[chunk.to_source_citation(quoted_text=chunk.content)
                              for chunk in chunks.values()],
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

"""Diagnostic evaluation comparing baseline vs component-graded multimodal retrieval.

Measures Evidence Bundle Completeness Rate (YCCD, theory, example, and target-lesson
figures when present in the reviewed manifest) across Topic F Lessons 16-29.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from src.agents.retriever import CurriculumRetriever, CurriculumSearch, build_curriculum_retriever
from src.rag.config import RAGConfig
from src.rag.figures.catalog import ManifestFigureCatalog
from src.rag.figures.chunk_builder import load_figure_chunks
from src.rag.hybrid_search import CrossEncoderReranker, HybridSearchService
from src.rag.indexing import PersistentBM25Repository, QdrantVectorRepository
from src.rag.ingest import SentenceTransformerEmbeddingProvider
from src.rag.interfaces import LessonFigureCatalog
from src.rag.models import DocumentChunk
from src.rag.taxonomy import TaxonomyProvider, TaxonomyRepository
from src.rag.tokenizers import PyViVietnameseTokenizer


@dataclass(frozen=True)
class LessonEvalResult:
    """Per-lesson diagnostic outcome for Evidence Bundle Completeness."""

    bai_so: int
    ten_bai: str
    attempts: int
    has_yccd: bool
    has_theory: bool
    has_example: bool
    expects_visual: bool
    has_visual: bool
    bundle_complete: bool
    scope_leaks: int
    citation_count: int
    figure_citation_count: int


@dataclass(frozen=True)
class ModeEvalSummary:
    """Aggregated diagnostic metrics for one retrieval configuration."""

    mode_name: str
    total_lessons: int
    bundle_completeness_rate: float
    yccd_coverage_rate: float
    theory_coverage_rate: float
    example_coverage_rate: float
    visual_lessons_count: int
    visual_coverage_rate: float
    avg_attempts: float
    total_scope_leaks: int
    lessons: tuple[LessonEvalResult, ...]


def evaluate_mode(
    *,
    mode_name: str,
    retriever: CurriculumRetriever,
    taxonomy: TaxonomyProvider,
    figure_catalog: LessonFigureCatalog,
    require_visual: bool,
    min_lesson: int = 16,
    max_lesson: int = 29,
) -> ModeEvalSummary:
    """Run CurriculumRetriever on every lesson in [min_lesson, max_lesson] and score bundles."""
    results: list[LessonEvalResult] = []
    for bai_so in range(min_lesson, max_lesson + 1):
        lesson = taxonomy.get_lesson(bai_so)
        initial_query = f"Bài {lesson.bai_so} {lesson.ten_bai}"
        retrieval = retriever.retrieve(bai_so, initial_query)

        cov = retrieval.coverage
        has_yccd = not cov.missing_yccd_ids
        has_theory = not cov.missing_context
        has_example = not cov.missing_example
        expects_visual = figure_catalog.has_figures(bai_so)
        figure_citations = [
            c
            for c in retrieval.retrieved_chunks
            if c.bai_so == bai_so and c.image_path is not None
        ]
        has_visual = len(figure_citations) > 0
        scope_leaks = sum(1 for c in retrieval.retrieved_chunks if c.bai_so > bai_so)

        if require_visual:
            bundle_complete = (
                has_yccd
                and has_theory
                and has_example
                and (not expects_visual or has_visual)
            )
        else:
            bundle_complete = has_yccd and has_theory and has_example

        results.append(
            LessonEvalResult(
                bai_so=bai_so,
                ten_bai=lesson.ten_bai,
                attempts=retrieval.attempts,
                has_yccd=has_yccd,
                has_theory=has_theory,
                has_example=has_example,
                expects_visual=expects_visual,
                has_visual=has_visual,
                bundle_complete=bundle_complete,
                scope_leaks=scope_leaks,
                citation_count=len(retrieval.retrieved_chunks),
                figure_citation_count=len(figure_citations),
            )
        )

    return summarize_mode_results(mode_name, results)


def summarize_mode_results(
    mode_name: str,
    results: list[LessonEvalResult],
) -> ModeEvalSummary:
    """Aggregate per-lesson results into ModeEvalSummary."""
    total = len(results)
    if total == 0:
        raise ValueError("Cannot summarize empty evaluation results.")
    visual_lessons = [item for item in results if item.expects_visual]
    visual_rate = (
        sum(1 for item in visual_lessons if item.has_visual) / len(visual_lessons)
        if visual_lessons
        else 1.0
    )
    return ModeEvalSummary(
        mode_name=mode_name,
        total_lessons=total,
        bundle_completeness_rate=sum(1 for item in results if item.bundle_complete) / total,
        yccd_coverage_rate=sum(1 for item in results if item.has_yccd) / total,
        theory_coverage_rate=sum(1 for item in results if item.has_theory) / total,
        example_coverage_rate=sum(1 for item in results if item.has_example) / total,
        visual_lessons_count=len(visual_lessons),
        visual_coverage_rate=visual_rate,
        avg_attempts=sum(item.attempts for item in results) / total,
        total_scope_leaks=sum(item.scope_leaks for item in results),
        lessons=tuple(results),
    )


def render_markdown_report(
    *,
    text_chunks_count: int,
    figure_chunks_count: int,
    text_corpus_sha256: str,
    baseline: ModeEvalSummary,
    component_graded: ModeEvalSummary,
) -> str:
    """Render a human-readable Markdown comparison report."""
    lines = [
        "# Evidence Bundle Completeness Evaluation (Bài 16–29)",
        "",
        f"- **Text corpus:** `{text_chunks_count}` chunks (`SHA-256: {text_corpus_sha256}`)",
        f"- **Figure corpus:** `{figure_chunks_count}` reviewed figure chunks",
        f"- **Visual lessons in manifest:** `{component_graded.visual_lessons_count}` bài",
        "",
        "## Tổng hợp đối chứng 2 chế độ",
        "",
        "| Chỉ số | Baseline (Text-Only) | Component-Graded + Figures |",
        "| --- | ---: | ---: |",
        (
            f"| Evidence Bundle Completeness Rate | "
            f"{baseline.bundle_completeness_rate:.2%} | "
            f"{component_graded.bundle_completeness_rate:.2%} |"
        ),
        (
            f"| YCCĐ Coverage | {baseline.yccd_coverage_rate:.2%} | "
            f"{component_graded.yccd_coverage_rate:.2%} |"
        ),
        (
            f"| Theory Coverage | {baseline.theory_coverage_rate:.2%} | "
            f"{component_graded.theory_coverage_rate:.2%} |"
        ),
        (
            f"| Example Coverage | {baseline.example_coverage_rate:.2%} | "
            f"{component_graded.example_coverage_rate:.2%} |"
        ),
        (
            f"| Visual Coverage (trên {component_graded.visual_lessons_count} bài có hình) | "
            f"{baseline.visual_coverage_rate:.2%} | "
            f"{component_graded.visual_coverage_rate:.2%} |"
        ),
        (
            f"| Số lượt truy hồi trung bình | {baseline.avg_attempts:.2f} | "
            f"{component_graded.avg_attempts:.2f} |"
        ),
        (
            f"| Rò rỉ phạm vi (`bai_so > target_bai`) | "
            f"{baseline.total_scope_leaks} | {component_graded.total_scope_leaks} |"
        ),
        "",
        "## Chi tiết từng bài (Component-Graded + Figures)",
        "",
        "| Bài | Tên bài | Attempts | YCCĐ | Lý thuyết | Ví dụ | Có hình? | Lấy được hình? | Bundle OK | Leaks |",
        "| ---: | --- | ---: | :---: | :---: | :---: | :---: | :---: | :---: | ---: |",
    ]
    for item in component_graded.lessons:
        lines.append(
            f"| {item.bai_so} | {item.ten_bai} | {item.attempts} | "
            f"{'OK' if item.has_yccd else 'MISS'} | "
            f"{'OK' if item.has_theory else 'MISS'} | "
            f"{'OK' if item.has_example else 'MISS'} | "
            f"{'Yes' if item.expects_visual else 'No'} | "
            f"{'OK' if item.has_visual else ('MISS' if item.expects_visual else '-')} | "
            f"{'PASS' if item.bundle_complete else 'FAIL'} | "
            f"{item.scope_leaks} |"
        )
    return "\n".join(lines) + "\n"


def _load_text_corpus(path: Path) -> tuple[list[DocumentChunk], str]:
    raw_bytes = path.read_bytes()
    chunks = [
        DocumentChunk.model_validate_json(line)
        for line in raw_bytes.decode("utf-8").splitlines()
        if line.strip()
    ]
    return chunks, hashlib.sha256(raw_bytes).hexdigest()


def _build_hybrid_search(
    chunks: list[DocumentChunk],
    config: RAGConfig,
    collection_suffix: str,
) -> tuple[CurriculumSearch, QdrantVectorRepository]:
    tokenizer = PyViVietnameseTokenizer()
    embeddings = SentenceTransformerEmbeddingProvider(config.embedding_model_name)
    bm25 = PersistentBM25Repository(tokenizer)
    bm25.build_index(chunks)
    vector = QdrantVectorRepository(
        config.qdrant_storage_path,
        f"{config.qdrant_collection_name}_{collection_suffix}",
        embeddings.dimension,
    )
    vector.clear()
    vector.upsert_chunks(chunks, embeddings.embed_texts([c.content for c in chunks]))
    reranker = CrossEncoderReranker(config.reranker_model_name)
    hybrid = HybridSearchService(
        bm25,
        vector,
        embeddings,
        reranker=reranker,
        lexical_tokenizer=tokenizer,
    )
    return hybrid, vector


def main() -> None:
    config = RAGConfig()
    taxonomy = TaxonomyRepository.from_json_file(config.taxonomy_file)
    figure_catalog = ManifestFigureCatalog.from_config(config, verify_source_sha256=False)

    text_chunks, text_sha256 = _load_text_corpus(config.processed_dir / "chunks.jsonl")
    runtime_text_chunks = (
        _load_text_corpus(config.grouped_chunks_file)[0]
        if config.grouped_chunks_file.is_file()
        else text_chunks
    )
    figure_chunks = load_figure_chunks(config.figure_chunks_file)

    baseline_search, baseline_vector = _build_hybrid_search(
        text_chunks, config, "eval_baseline"
    )
    try:
        baseline_retriever = build_curriculum_retriever(
            RAGConfig(require_visual_evidence=False),
            baseline_search,
            taxonomy,
            max_attempts=3,
            top_k=5,
        )
        baseline_summary = evaluate_mode(
            mode_name="baseline_text_only",
            retriever=baseline_retriever,
            taxonomy=taxonomy,
            figure_catalog=figure_catalog,
            require_visual=False,
        )
    finally:
        baseline_vector.close()

    mm_search, mm_vector = _build_hybrid_search(
        [*runtime_text_chunks, *figure_chunks], config, "eval_multimodal"
    )
    try:
        mm_retriever = build_curriculum_retriever(
            RAGConfig(require_visual_evidence=True),
            mm_search,
            taxonomy,
            figure_catalog=figure_catalog,
            max_attempts=4,
            top_k=5,
        )
        mm_summary = evaluate_mode(
            mode_name="component_graded_with_figures",
            retriever=mm_retriever,
            taxonomy=taxonomy,
            figure_catalog=figure_catalog,
            require_visual=True,
        )
    finally:
        mm_vector.close()

    report_payload = {
        "text_chunks_count": len(text_chunks),
        "figure_chunks_count": len(figure_chunks),
        "text_corpus_sha256": text_sha256,
        "baseline": asdict(baseline_summary),
        "component_graded_with_figures": asdict(mm_summary),
    }
    json_path = Path(__file__).with_name("evidence_completeness_report.json")
    md_path = Path(__file__).with_name("evidence_completeness_report.md")
    json_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(
        render_markdown_report(
            text_chunks_count=len(text_chunks),
            figure_chunks_count=len(figure_chunks),
            text_corpus_sha256=text_sha256,
            baseline=baseline_summary,
            component_graded=mm_summary,
        ),
        encoding="utf-8",
    )
    print(
        f"Baseline completeness={baseline_summary.bundle_completeness_rate:.2%} "
        f"(visual={baseline_summary.visual_coverage_rate:.2%}) | "
        f"Multimodal completeness={mm_summary.bundle_completeness_rate:.2%} "
        f"(visual={mm_summary.visual_coverage_rate:.2%}) | "
        f"Leaks={mm_summary.total_scope_leaks}"
    )


if __name__ == "__main__":
    main()

"""Fast unit tests for eval.evidence_completeness_eval metric aggregation and reporting."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("qdrant_client")

from eval.evidence_completeness_eval import (
    evaluate_mode,
    render_markdown_report,
)
from src.agents.retriever import build_curriculum_retriever
from src.rag.config import RAGConfig
from src.rag.figures.catalog import ManifestFigureCatalog
from src.rag.models import ChunkMetadata, DocumentChunk
from src.rag.taxonomy import TaxonomyRepository


def test_evaluate_mode_scores_baseline_vs_visual_with_fake_search() -> None:
    taxonomy = TaxonomyRepository.from_json_file(Path("data/yccd_taxonomy.json"))
    catalog = ManifestFigureCatalog({21: ("Hình 21.1. Sơ đồ khối của câu lệnh lặp while",)})

    lesson21 = taxonomy.get_lesson(21)
    yccd21 = [item.yccd_id for item in lesson21.yccd_items]
    lesson22 = taxonomy.get_lesson(22)
    yccd22 = [item.yccd_id for item in lesson22.yccd_items]

    chunks_by_lesson: dict[int, list[DocumentChunk]] = {
        21: [
            DocumentChunk(
                chunk_id="b21_th",
                content="Lý thuyết while",
                metadata=ChunkMetadata(
                    doc_type="sgk",
                    doc_name="SGK",
                    bai_so=21,
                    ten_bai=lesson21.ten_bai,
                    muc="1. While",
                    page_number=108,
                    loai_noi_dung="ly_thuyet",
                    yccd_ids=yccd21,
                ),
            ),
            DocumentChunk(
                chunk_id="b21_ex",
                content="Ví dụ while",
                metadata=ChunkMetadata(
                    doc_type="sgk",
                    doc_name="SGK",
                    bai_so=21,
                    ten_bai=lesson21.ten_bai,
                    muc="1. While",
                    page_number=108,
                    loai_noi_dung="vi_du",
                    yccd_ids=yccd21,
                ),
            ),
        ],
        22: [
            DocumentChunk(
                chunk_id="b22_th",
                content="Lý thuyết list",
                metadata=ChunkMetadata(
                    doc_type="sgk",
                    doc_name="SGK",
                    bai_so=22,
                    ten_bai=lesson22.ten_bai,
                    muc="1. List",
                    page_number=111,
                    loai_noi_dung="ly_thuyet",
                    yccd_ids=yccd22,
                ),
            ),
            DocumentChunk(
                chunk_id="b22_ex",
                content="Ví dụ list",
                metadata=ChunkMetadata(
                    doc_type="sgk",
                    doc_name="SGK",
                    bai_so=22,
                    ten_bai=lesson22.ten_bai,
                    muc="1. List",
                    page_number=111,
                    loai_noi_dung="vi_du",
                    yccd_ids=yccd22,
                ),
            ),
        ],
    }
    fig21 = DocumentChunk(
        chunk_id="sgk_b21_p0108_fig21_1",
        content="[SGK] Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
        metadata=ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK",
            bai_so=21,
            ten_bai=lesson21.ten_bai,
            muc="1. While",
            page_number=108,
            loai_noi_dung="ly_thuyet",
            modality="figure",
            figure_id="fig21_1",
            image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
            figure_caption="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
        ),
    )

    class FakeSearch:
        def search(
            self, query: str, target_bai: int, top_k: int = 5
        ) -> list[tuple[DocumentChunk, float]]:
            if target_bai == 21 and "Hình 21.1" in query:
                return [(fig21, 0.99)]
            return [(c, 0.8) for c in chunks_by_lesson[target_bai]]

    baseline_ret = build_curriculum_retriever(
        RAGConfig(require_visual_evidence=False),
        FakeSearch(),
        taxonomy,
    )
    baseline = evaluate_mode(
        mode_name="baseline",
        retriever=baseline_ret,
        taxonomy=taxonomy,
        figure_catalog=catalog,
        require_visual=False,
        min_lesson=21,
        max_lesson=22,
    )
    assert baseline.total_lessons == 2
    assert baseline.bundle_completeness_rate == 1.0
    assert baseline.visual_lessons_count == 1
    assert baseline.visual_coverage_rate == 0.0
    assert baseline.total_scope_leaks == 0

    mm_ret = build_curriculum_retriever(
        RAGConfig(require_visual_evidence=True),
        FakeSearch(),
        taxonomy,
        figure_catalog=catalog,
    )
    mm = evaluate_mode(
        mode_name="multimodal",
        retriever=mm_ret,
        taxonomy=taxonomy,
        figure_catalog=catalog,
        require_visual=True,
        min_lesson=21,
        max_lesson=22,
    )
    assert mm.bundle_completeness_rate == 1.0
    assert mm.visual_coverage_rate == 1.0
    assert mm.avg_attempts == 1.5
    assert mm.total_scope_leaks == 0

    md = render_markdown_report(
        text_chunks_count=4,
        figure_chunks_count=1,
        text_corpus_sha256="abc123",
        baseline=baseline,
        component_graded=mm,
    )
    assert "Evidence Bundle Completeness Evaluation" in md
    assert "100.00%" in md

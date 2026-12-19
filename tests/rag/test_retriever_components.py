"""Unit tests for Step 2 component-based retriever contracts and figure catalog."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.agents.retriever import (
    CoverageReport,
    CurriculumRetriever,
    DocumentGrader,
    EvidencePolicy,
    QueryRewriter,
    build_curriculum_retriever,
)
from src.rag.config import RAGConfig
from src.rag.exceptions import SyllabusScopeViolationError
from src.rag.figures.catalog import ManifestFigureCatalog
from src.rag.figures.models import BoundingBox, FigureManifest, FigureRecord
from src.rag.interfaces import EvidenceGrader, LessonFigureCatalog, QueryRewriteStrategy
from src.rag.models import ChunkMetadata, DocumentChunk
from src.rag.taxonomy import TaxonomyRepository

SAMPLE_SHA256 = "c9784688e87f2f8b6118d188452e61193fee1921a4d3dfa0a4abddfe8ba97901"


def _sample_manifest() -> FigureManifest:
    bbox = BoundingBox(x0=10.0, y0=20.0, x1=210.0, y1=140.0)
    return FigureManifest(
        source_pdf="data/raw_pdfs/sgk-tin-hoc-10-kntt.pdf",
        source_sha256=SAMPLE_SHA256,
        printed_page_offset=1,
        figures=[
            FigureRecord(
                figure_id="fig21_1",
                bai_so=21,
                muc="1. Lệnh lặp while",
                pdf_page=109,
                printed_page=108,
                caption="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
                description="Sơ đồ kiểm tra điều kiện và thực hiện khối lệnh lặp.",
                bbox=bbox,
                reviewed=True,
            ),
            FigureRecord(
                figure_id="fig22_1",
                bai_so=22,
                muc="1. Kiểu danh sách",
                pdf_page=112,
                printed_page=111,
                caption="Hình 22.1. Chưa duyệt",
                description="Bản nháp chưa duyệt.",
                bbox=bbox,
                reviewed=False,
            ),
        ],
    )


def test_protocols_and_runtime_conformance() -> None:
    catalog = ManifestFigureCatalog.from_manifest(_sample_manifest())
    assert isinstance(catalog, LessonFigureCatalog)
    assert isinstance(DocumentGrader(), EvidenceGrader)
    assert isinstance(QueryRewriter(), QueryRewriteStrategy)


def test_manifest_figure_catalog_filters_unreviewed_and_is_immutable() -> None:
    catalog = ManifestFigureCatalog.from_manifest(_sample_manifest())
    assert catalog.has_figures(21) is True
    assert catalog.list_figure_hints(21) == ("Hình 21.1. Sơ đồ khối của câu lệnh lặp while",)
    # Unreviewed figure is excluded
    assert catalog.has_figures(22) is False
    assert catalog.list_figure_hints(22) == ()


def test_manifest_figure_catalog_loads_real_reviewed_manifest() -> None:
    manifest_path = Path("data/review/sgk_figures.json")
    if not manifest_path.is_file():
        pytest.skip("Reviewed figure manifest not present in workspace.")
    catalog = ManifestFigureCatalog.from_config(RAGConfig(), verify_source_sha256=False)
    for bai in (16, 19, 20, 21, 29):
        assert catalog.has_figures(bai) is True
        assert len(catalog.list_figure_hints(bai)) >= 1
    for bai in (17, 18, 22, 23, 24, 25, 26, 27, 28):
        assert catalog.has_figures(bai) is False


def test_coverage_report_is_backward_compatible_and_checks_all_components() -> None:
    legacy = CoverageReport((), False, False)
    assert legacy.missing_visual is False
    assert legacy.missing_exercise is False
    assert legacy.is_complete is True

    assert CoverageReport((), False, False, missing_visual=True).is_complete is False
    assert CoverageReport((), False, False, missing_exercise=True).is_complete is False


def test_evidence_policy_and_rag_config_opt_in_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    policy = EvidencePolicy()
    assert policy.require_yccd is True
    assert policy.require_theory is True
    assert policy.require_example is True
    assert policy.require_visual is False
    assert policy.require_exercise is False

    default_cfg = RAGConfig()
    assert default_cfg.require_visual_evidence is False
    assert default_cfg.require_exercise_evidence is False

    monkeypatch.setenv("RAG_REQUIRE_VISUAL_EVIDENCE", "true")
    monkeypatch.setenv("RAG_REQUIRE_EXERCISE_EVIDENCE", "true")
    enabled_cfg = RAGConfig()
    assert enabled_cfg.require_visual_evidence is True
    assert enabled_cfg.require_exercise_evidence is True


def _make_chunk(
    chunk_id: str,
    *,
    bai_so: int,
    loai_noi_dung: str = "ly_thuyet",
    yccd_ids: list[str] | None = None,
    modality: str = "text",
) -> DocumentChunk:
    extra: dict[str, str] = {}
    if modality == "figure":
        extra = {
            "figure_id": f"fig{bai_so}_1",
            "image_path": f"data/processed/figures/{chunk_id}.png",
            "figure_caption": f"Hình {bai_so}.1. Minh họa bài {bai_so}",
        }
    return DocumentChunk(
        chunk_id=chunk_id,
        content=f"Nội dung {chunk_id}",
        metadata=ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK Tin học 10 KNTT",
            bai_so=bai_so,
            ten_bai=f"Bài {bai_so}",
            muc="1. Nội dung",
            page_number=108,
            loai_noi_dung=loai_noi_dung,
            yccd_ids=yccd_ids or [],
            modality=modality,
            **extra,
        ),
    )


def test_document_grader_visual_and_exercise_policies() -> None:
    taxonomy = TaxonomyRepository.from_json_file(Path("data/yccd_taxonomy.json"))
    catalog = ManifestFigureCatalog.from_manifest(_sample_manifest())  # only Lesson 21 has reviewed figure

    lesson21 = taxonomy.get_lesson(21)
    lesson22 = taxonomy.get_lesson(22)
    yccd21 = [item.yccd_id for item in lesson21.yccd_items]
    yccd22 = [item.yccd_id for item in lesson22.yccd_items]

    base_21 = [
        _make_chunk("b21_th", bai_so=21, loai_noi_dung="ly_thuyet", yccd_ids=yccd21),
        _make_chunk("b21_ex", bai_so=21, loai_noi_dung="vi_du", yccd_ids=yccd21),
    ]
    # Default text-only policy ignores missing visual/exercise
    default_report = DocumentGrader(figure_catalog=catalog).grade(base_21, lesson21)
    assert default_report.is_complete is True
    assert default_report.missing_visual is False
    assert default_report.missing_exercise is False

    # Visual policy enabled: Lesson 21 needs a figure chunk of Lesson 21 (Lesson 20 figure doesn't count)
    visual_grader = DocumentGrader(
        policy=EvidencePolicy(require_visual=True, require_exercise=True),
        figure_catalog=catalog,
    )
    wrong_lesson_fig = _make_chunk("b20_fig", bai_so=20, modality="figure")
    missing_report = visual_grader.grade([*base_21, wrong_lesson_fig], lesson21)
    assert missing_report.missing_visual is True
    assert missing_report.missing_exercise is True
    assert missing_report.is_complete is False

    # Adding Lesson 21 figure + exercise satisfies all components
    fig21 = _make_chunk("b21_fig", bai_so=21, modality="figure")
    ex21 = _make_chunk("b21_bt", bai_so=21, loai_noi_dung="bai_tap")
    complete_report = visual_grader.grade([*base_21, fig21, ex21], lesson21)
    assert complete_report.missing_visual is False
    assert complete_report.missing_exercise is False
    assert complete_report.is_complete is True

    # Lesson 22 has NO reviewed figures in catalog -> missing_visual stays False
    base_22 = [
        _make_chunk("b22_th", bai_so=22, loai_noi_dung="ly_thuyet", yccd_ids=yccd22),
        _make_chunk("b22_ex", bai_so=22, loai_noi_dung="vi_du", yccd_ids=yccd22),
        _make_chunk("b22_bt", bai_so=22, loai_noi_dung="bai_tap"),
    ]
    report22 = visual_grader.grade(base_22, lesson22)
    assert report22.missing_visual is False
    assert report22.is_complete is True


def test_query_rewriter_skips_attempted_queries_and_targets_visual_and_exercise() -> None:
    taxonomy = TaxonomyRepository.from_json_file(Path("data/yccd_taxonomy.json"))
    catalog = ManifestFigureCatalog.from_manifest(_sample_manifest())
    lesson21 = taxonomy.get_lesson(21)
    rewriter = QueryRewriter(figure_catalog=catalog)

    coverage = CoverageReport(
        missing_yccd_ids=(lesson21.yccd_items[0].yccd_id,),
        missing_example=True,
        missing_context=False,
        missing_visual=True,
        missing_exercise=True,
    )

    # 1st call (2-arg backward-compatible) picks YCCD query
    q1 = rewriter.rewrite(lesson21, coverage)
    assert lesson21.ten_bai in q1

    # 2nd call skips q1 and moves to example query
    q2 = rewriter.rewrite(lesson21, coverage, attempted_queries={q1})
    assert q2 != q1
    assert "ví dụ" in q2.lower()

    # 3rd call skips q1, q2 and moves to visual query with Hình 21.1 hint from catalog
    q3 = rewriter.rewrite(lesson21, coverage, attempted_queries={q1, q2})
    assert "Hình 21.1" in q3

    # 4th call (after visual hint + fallback) moves to exercise query
    q3_fallback = rewriter.rewrite(lesson21, coverage, attempted_queries={q1, q2, q3})
    assert "hình minh họa" in q3_fallback.lower()

    q4 = rewriter.rewrite(lesson21, coverage, attempted_queries={q1, q2, q3, q3_fallback})
    assert "bài tập" in q4.lower()


def test_curriculum_retriever_preserves_verbatim_figure_caption_and_short_circuits() -> None:
    taxonomy = TaxonomyRepository.from_json_file(Path("data/yccd_taxonomy.json"))
    catalog = ManifestFigureCatalog.from_manifest(_sample_manifest())
    lesson21 = taxonomy.get_lesson(21)
    yccd21 = [item.yccd_id for item in lesson21.yccd_items]

    theory_21 = _make_chunk("b21_th", bai_so=21, loai_noi_dung="ly_thuyet", yccd_ids=yccd21)
    example_21 = _make_chunk("b21_ex", bai_so=21, loai_noi_dung="vi_du", yccd_ids=yccd21)
    figure_21 = _make_chunk("b21_fig", bai_so=21, modality="figure")

    class FakeSearch:
        def __init__(self) -> None:
            self.calls: list[tuple[str, int]] = []

        def search(
            self, query: str, target_bai: int, top_k: int = 5
        ) -> list[tuple[DocumentChunk, float]]:
            self.calls.append((query, target_bai))
            if "Hình 21.1" in query:
                return [(figure_21, 0.95)]
            return [(theory_21, 0.8), (example_21, 0.7)]

    search = FakeSearch()
    cfg = RAGConfig(require_visual_evidence=True)
    retriever = build_curriculum_retriever(
        cfg, search, taxonomy, figure_catalog=catalog, max_attempts=3
    )

    # Lesson 21: attempt 1 gets theory+example -> missing_visual=True -> attempt 2 targets Hình 21.1
    result21 = retriever.retrieve(21, "Bài 21 while")
    assert result21.coverage.is_complete is True
    assert result21.attempts == 2
    assert len(search.calls) == 2
    assert "Hình 21.1" in search.calls[1][0]

    citations_by_text = {c.quoted_text: c for c in result21.retrieved_chunks}
    assert theory_21.content in citations_by_text
    assert "Hình 21.1. Minh họa bài 21" in citations_by_text
    fig_citation = citations_by_text["Hình 21.1. Minh họa bài 21"]
    assert fig_citation.image_path == "data/processed/figures/b21_fig.png"
    assert fig_citation.figure_caption == "Hình 21.1. Minh họa bài 21"

    # Lesson 22 has no reviewed figures -> completes in 1 attempt
    lesson22 = taxonomy.get_lesson(22)
    yccd22 = [item.yccd_id for item in lesson22.yccd_items]
    theory_22 = _make_chunk("b22_th", bai_so=22, loai_noi_dung="ly_thuyet", yccd_ids=yccd22)
    example_22 = _make_chunk("b22_ex", bai_so=22, loai_noi_dung="vi_du", yccd_ids=yccd22)

    class FakeSearch22:
        def search(
            self, query: str, target_bai: int, top_k: int = 5
        ) -> list[tuple[DocumentChunk, float]]:
            return [(theory_22, 0.9), (example_22, 0.8)]

    retriever22 = build_curriculum_retriever(
        cfg, FakeSearch22(), taxonomy, figure_catalog=catalog, max_attempts=3
    )
    result22 = retriever22.retrieve(22, "Bài 22 list")
    assert result22.coverage.is_complete is True
    assert result22.attempts == 1
    assert list(retriever22({"request": {"target_bai": 22, "topic_name": "list"}})) == [
        "retrieved_chunks"
    ]

    # Anti-repetition short-circuit: only example is missing -> stops after 2nd attempt
    class StuckSearch:
        def __init__(self) -> None:
            self.calls = 0

        def search(
            self, query: str, target_bai: int, top_k: int = 5
        ) -> list[tuple[DocumentChunk, float]]:
            self.calls += 1
            return [(theory_22, 0.9)]

    stuck_search = StuckSearch()
    stuck_retriever = CurriculumRetriever(stuck_search, taxonomy, max_attempts=4)
    stuck_result = stuck_retriever.retrieve(22, "Bài 22 list")
    assert stuck_result.coverage.missing_example is True
    assert stuck_result.attempts == 2
    assert stuck_search.calls == 2


def test_curriculum_retriever_rejects_future_figure_chunk() -> None:
    taxonomy = TaxonomyRepository.from_json_file(Path("data/yccd_taxonomy.json"))
    future_fig = _make_chunk("b21_fig", bai_so=21, modality="figure")

    class LeakingSearch:
        def search(
            self, query: str, target_bai: int, top_k: int = 5
        ) -> list[tuple[DocumentChunk, float]]:
            return [(future_fig, 1.0)]

    retriever = build_curriculum_retriever(RAGConfig(), LeakingSearch(), taxonomy)
    with pytest.raises(SyllabusScopeViolationError):
        retriever.retrieve(20, "Bài 20 for")


def test_rag_config_for_production_runtime_enables_grouped_and_figures() -> None:
    runtime_cfg = RAGConfig.for_production_runtime()
    assert runtime_cfg.group_examples_atomically is True
    assert runtime_cfg.include_figures_in_index is True
    assert runtime_cfg.require_visual_evidence is True
    assert runtime_cfg.grouped_chunks_file.name == "chunks_grouped.jsonl"

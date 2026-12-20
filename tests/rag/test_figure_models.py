"""Unit tests for additive multimodal contracts and figure domain DTOs."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from src.rag.config import RAGConfig
from src.rag.exceptions import (
    FigureExtractionError,
    FigureManifestError,
    RAGException,
    SyllabusScopeViolationError,
)
from src.rag.figures.models import (
    BoundingBox,
    ExcludedFigureRecord,
    ExtractedFigureArtifact,
    FigureCandidate,
    FigureExtractionReport,
    FigureManifest,
    FigureRecord,
)
from src.rag.interfaces import FigureLocator, FigureRenderer
from src.rag.models import ChunkMetadata, DocumentChunk, SourceCitation

SAMPLE_SHA256 = "c9784688e87f2f8b6118d188452e61193fee1921a4d3dfa0a4abddfe8ba97901"


def test_legacy_text_chunk_payload_loads_without_migration() -> None:
    legacy_payload = {
        "chunk_id": "sgk_b21_p0108_c200",
        "content": "Cú pháp câu lệnh lặp while <điều kiện>: <khối lệnh>",
        "metadata": {
            "doc_type": "sgk",
            "doc_name": "SGK Tin học 10 KNTT",
            "bai_so": 21,
            "ten_bai": "Câu lệnh lặp While",
            "muc": "1. Lệnh lặp while",
            "page_number": 108,
            "loai_noi_dung": "ly_thuyet",
            "yccd_ids": ["F10.B21.YC1"],
        },
        "token_count": 12,
    }
    chunk = DocumentChunk.model_validate(legacy_payload)
    assert chunk.metadata.modality == "text"
    assert chunk.metadata.figure_id is None
    assert chunk.metadata.image_path is None
    assert chunk.metadata.figure_caption is None


def test_text_modality_rejects_figure_fields() -> None:
    with pytest.raises(ValidationError, match="must be None when modality='text'"):
        ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK Tin học 10 KNTT",
            bai_so=21,
            ten_bai="Câu lệnh lặp While",
            muc="1. Lệnh lặp while",
            page_number=108,
            loai_noi_dung="ly_thuyet",
            modality="text",
            figure_id="fig21_1",
        )


def test_figure_modality_requires_all_figure_fields() -> None:
    with pytest.raises(ValidationError, match="image_path is required"):
        ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK Tin học 10 KNTT",
            bai_so=21,
            ten_bai="Câu lệnh lặp While",
            muc="1. Lệnh lặp while",
            page_number=108,
            loai_noi_dung="ly_thuyet",
            modality="figure",
            figure_id="fig21_1",
            figure_caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
        )


@pytest.mark.parametrize(
    "bad_path",
    [
        r"data\processed\figures\fig21_1.png",
        "/data/processed/figures/fig21_1.png",
        "C:/data/processed/figures/fig21_1.png",
        "data/processed/../figures/fig21_1.png",
    ],
)
def test_figure_modality_rejects_non_relative_posix_image_path(bad_path: str) -> None:
    with pytest.raises(ValidationError):
        ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK Tin học 10 KNTT",
            bai_so=21,
            ten_bai="Câu lệnh lặp While",
            muc="1. Lệnh lặp while",
            page_number=108,
            loai_noi_dung="ly_thuyet",
            modality="figure",
            figure_id="fig21_1",
            image_path=bad_path,
            figure_caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
        )


def test_figure_chunk_citation_uses_verbatim_caption_and_enforces_scope() -> None:
    meta = ChunkMetadata(
        doc_type="sgk",
        doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống",
        bai_so=21,
        ten_bai="Câu lệnh lặp While",
        muc="1. Lệnh lặp while",
        page_number=108,
        loai_noi_dung="ly_thuyet",
        yccd_ids=["F10.B21.YC1"],
        modality="figure",
        figure_id="fig21_1",
        image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
        figure_caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
    )
    chunk = DocumentChunk(
        chunk_id="sgk_b21_p0108_fig21_1",
        content=(
            "[SGK Tin học 10 KNTT | Bài 21: Câu lệnh lặp While | 1. Lệnh lặp while | Tr. 108 | Hình 21.1]\n"
            "Hình 21.1. Sơ đồ khối lệnh lặp while\n"
            "Mô tả: Kiểm tra <Điều kiện>; nhánh Đúng thực hiện <Khối lệnh> rồi quay lại, nhánh Sai thoát."
        ),
        metadata=meta,
        token_count=42,
    )

    citation = chunk.to_source_citation()
    assert isinstance(citation, SourceCitation)
    assert citation.quoted_text == "Hình 21.1. Sơ đồ khối lệnh lặp while"
    assert citation.page_number == 108
    assert citation.bai_so == 21

    assert chunk.to_source_citation(quoted_text="Custom quote").quoted_text == "Custom quote"

    chunk.validate_scope(target_bai=21)
    with pytest.raises(SyllabusScopeViolationError):
        chunk.validate_scope(target_bai=20)


def test_rag_config_figure_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = RAGConfig()
    assert cfg.include_figures_in_index is False
    assert cfg.figure_render_dpi == 300
    assert cfg.figures_manifest_file.name == "sgk_figures.json"
    assert cfg.figures_output_dir.name == "figures"
    assert cfg.figure_chunks_file.name == "figure_chunks.jsonl"
    assert cfg.figures_report_file.name == "figures_report.json"

    monkeypatch.setenv("RAG_INCLUDE_FIGURES_IN_INDEX", "true")
    cfg_enabled = RAGConfig()
    assert cfg_enabled.include_figures_in_index is True


def test_figure_dtos_validation_and_protocols() -> None:
    with pytest.raises(ValidationError, match="Invalid bbox x bounds"):
        BoundingBox(x0=100.0, y0=10.0, x1=100.0, y1=50.0)
    with pytest.raises(ValidationError, match="Invalid bbox y bounds"):
        BoundingBox(x0=10.0, y0=60.0, x1=50.0, y1=50.0)

    box = BoundingBox(x0=10.0, y0=20.0, x1=110.0, y1=120.0)
    assert box.width == 100.0
    assert box.height == 100.0

    rec = FigureRecord(
        figure_id="fig21_1",
        bai_so=21,
        pdf_page=109,
        printed_page=108,
        muc="1. Lệnh lặp while",
        caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
        description="Sơ đồ khối gồm điều kiện lặp, nhánh Đúng thực hiện khối lệnh, nhánh Sai thoát.",
        bbox=box,
        reviewed=True,
    )
    excl = ExcludedFigureRecord(
        bai_so=16,
        pdf_page=88,
        printed_page=87,
        caption="Hình 16.2",
        reason="Chồng lấn trực tiếp lên khối chữ dẫn chú thích.",
    )

    manifest = FigureManifest(
        source_pdf="data/raw_pdfs/sgk-tin-hoc-10-kntt-unicode.pdf",
        source_sha256=SAMPLE_SHA256,
        figures=[rec],
        excluded_figures=[excl],
    )
    assert len(manifest.figures) == 1
    assert len(manifest.excluded_figures) == 1

    with pytest.raises(ValidationError, match="Duplicate figure_id"):
        FigureManifest(
            source_pdf="data/raw_pdfs/sgk-tin-hoc-10-kntt-unicode.pdf",
            source_sha256=SAMPLE_SHA256,
            figures=[rec, rec],
        )

    candidate = FigureCandidate(pdf_page=109, bbox=box, detected_caption="Hình 21.1")
    assert candidate.confidence == 1.0

    artifact = ExtractedFigureArtifact(
        figure_id="fig21_1",
        chunk_id="sgk_b21_p0108_fig21_1",
        image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
        width_px=417,
        height_px=417,
        sha256=SAMPLE_SHA256,
    )
    with pytest.raises(ValidationError, match="extracted_count"):
        FigureExtractionReport(
            source_sha256=SAMPLE_SHA256,
            dpi=300,
            total_manifest_figures=1,
            total_reviewed_figures=1,
            extracted_count=2,
            artifacts=[artifact],
        )

    assert issubclass(FigureManifestError, RAGException)
    assert issubclass(FigureExtractionError, RAGException)

    class _DummyLocator:
        def locate_figures(self, pdf_path, start_page=None, end_page=None):
            return []

    class _DummyRenderer:
        def render_crop(self, pdf_path, pdf_page, bbox, dpi=300):
            return b""

    assert isinstance(_DummyLocator(), FigureLocator)
    assert isinstance(_DummyRenderer(), FigureRenderer)

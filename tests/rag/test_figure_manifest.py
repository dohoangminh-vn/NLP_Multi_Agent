"""Unit tests for FigureManifestRepository and DoclingFigureLocator."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from src.rag.config import RAGConfig
from src.rag.exceptions import FigureManifestError
from src.rag.figures.docling_locator import DoclingFigureLocator
from src.rag.figures.manifest_repository import (
    FigureManifestRepository,
    compute_file_sha256,
)
from src.rag.figures.models import (
    BoundingBox,
    ExcludedFigureRecord,
    FigureCandidate,
    FigureManifest,
    FigureRecord,
)
from src.rag.interfaces import FigureLocator
from src.rag.taxonomy import TaxonomyRepository

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def taxonomy() -> TaxonomyRepository:
    return TaxonomyRepository.from_json_file(PROJECT_ROOT / "data" / "yccd_taxonomy.json")


@pytest.fixture
def temp_env(tmp_path: Path) -> tuple[RAGConfig, Path, str]:
    pdf_file = tmp_path / "sgk.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\n%fake-sgk-content\n")
    sha = compute_file_sha256(pdf_file)
    cfg = RAGConfig(
        project_root=tmp_path,
        taxonomy_file=PROJECT_ROOT / "data" / "yccd_taxonomy.json",
        figures_manifest_file=tmp_path / "sgk_figures.json",
        sgk_printed_page_offset=1,
    )
    return cfg, pdf_file, sha


def _make_record(
    *,
    figure_id: str = "fig21_1",
    bai_so: int = 21,
    pdf_page: int = 109,
    printed_page: int = 108,
    caption: str = "Hình 21.1. Sơ đồ khối lệnh lặp while",
) -> FigureRecord:
    return FigureRecord(
        figure_id=figure_id,
        bai_so=bai_so,
        pdf_page=pdf_page,
        printed_page=printed_page,
        muc="1. Lệnh lặp while",
        caption=caption,
        description="Sơ đồ khối gồm điều kiện lặp, nhánh Đúng thực hiện khối lệnh, nhánh Sai thoát.",
        bbox=BoundingBox(x0=50.0, y0=120.0, x1=300.0, y1=280.0),
        reviewed=True,
    )


def test_manifest_repository_save_load_and_sha256_verification(
    temp_env: tuple[RAGConfig, Path, str],
    taxonomy: TaxonomyRepository,
) -> None:
    cfg, pdf_file, sha = temp_env
    repo = FigureManifestRepository(config=cfg, taxonomy=taxonomy)

    manifest = FigureManifest(
        source_pdf=pdf_file.name,
        source_sha256=sha,
        printed_page_offset=1,
        figures=[_make_record()],
        excluded_figures=[
            ExcludedFigureRecord(
                bai_so=16,
                pdf_page=88,
                printed_page=87,
                caption="Hình 16.2",
                reason="Chồng lấn lên đoạn văn bản dẫn.",
            )
        ],
    )

    saved = repo.save(manifest, validate=True, verify_source_sha256=True)
    assert saved.is_file()

    loaded = repo.load(verify_source_sha256=True)
    assert loaded.source_sha256 == sha
    assert len(loaded.figures) == 1
    assert len(loaded.excluded_figures) == 1


def test_manifest_repository_rejects_sha256_mismatch(
    temp_env: tuple[RAGConfig, Path, str],
    taxonomy: TaxonomyRepository,
) -> None:
    cfg, pdf_file, _ = temp_env
    repo = FigureManifestRepository(config=cfg, taxonomy=taxonomy)
    manifest = FigureManifest(
        source_pdf=pdf_file.name,
        source_sha256="0" * 64,
        figures=[_make_record()],
    )
    repo.save(manifest)

    with pytest.raises(FigureManifestError, match="SHA-256 mismatch"):
        repo.load(verify_source_sha256=True)


def test_manifest_repository_rejects_page_offset_and_taxonomy_range_and_figure_number_violations(
    temp_env: tuple[RAGConfig, Path, str],
    taxonomy: TaxonomyRepository,
) -> None:
    cfg, pdf_file, sha = temp_env
    repo = FigureManifestRepository(config=cfg, taxonomy=taxonomy)

    bad_offset = FigureManifest(
        source_pdf=pdf_file.name,
        source_sha256=sha,
        figures=[_make_record(pdf_page=109, printed_page=109)],
    )
    with pytest.raises(FigureManifestError, match="Page offset mismatch"):
        repo.validate_manifest(bad_offset, verify_source_sha256=False)

    # Page 105 belongs to Lesson 20, not Lesson 21
    bad_range = FigureManifest(
        source_pdf=pdf_file.name,
        source_sha256=sha,
        figures=[_make_record(bai_so=21, pdf_page=106, printed_page=105)],
    )
    with pytest.raises(FigureManifestError, match="outside Lesson 21 SGK range"):
        repo.validate_manifest(bad_range, verify_source_sha256=False)

    # Caption Hình 20.1 inside Lesson 21
    bad_caption_num = FigureManifest(
        source_pdf=pdf_file.name,
        source_sha256=sha,
        figures=[_make_record(bai_so=21, pdf_page=109, printed_page=108, caption="Hình 20.1. Sai bài")],
    )
    with pytest.raises(FigureManifestError, match="references lesson 20"):
        repo.validate_manifest(bad_caption_num, verify_source_sha256=False)

    # Excluded figure must also obey Hình N.M == bai_so
    bad_excluded = FigureManifest(
        source_pdf=pdf_file.name,
        source_sha256=sha,
        excluded_figures=[
            ExcludedFigureRecord(
                bai_so=21,
                pdf_page=109,
                printed_page=108,
                caption="Hình 19.3",
                reason="Lỗi số hiệu hình",
            )
        ],
    )
    with pytest.raises(FigureManifestError, match="references lesson 19"):
        repo.validate_manifest(bad_excluded, verify_source_sha256=False)


def test_find_uncovered_captions(
    temp_env: tuple[RAGConfig, Path, str],
    taxonomy: TaxonomyRepository,
) -> None:
    cfg, pdf_file, sha = temp_env
    manifest = FigureManifest(
        source_pdf=pdf_file.name,
        source_sha256=sha,
        figures=[_make_record()],
        excluded_figures=[
            ExcludedFigureRecord(
                bai_so=16,
                pdf_page=88,
                printed_page=87,
                caption="Hình 16.2",
                reason="Chồng chữ",
            )
        ],
    )
    missing = FigureManifestRepository.find_uncovered_captions(
        manifest,
        {
            87: ["Hình 16.2. Màn hình Python"],
            108: ["Hình 21.1"],
            105: ["Hình 20.1"],
        },
    )
    assert missing == [(105, "Hình 20.1")]


def test_docling_figure_locator_conforms_to_protocol_and_normalizes_bboxes(tmp_path: Path) -> None:
    pdf_file = tmp_path / "dummy.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\n")

    pic_bottomleft = SimpleNamespace(
        prov=[
            SimpleNamespace(
                page_no=109,
                bbox=SimpleNamespace(l=50.0, t=600.0, r=300.0, b=450.0, coord_origin="BOTTOMLEFT"),
            )
        ],
        label="picture",
        caption_text=lambda _doc: "Hình 21.1. Sơ đồ khối lệnh lặp while",
    )
    pic_topleft = SimpleNamespace(
        prov=[
            SimpleNamespace(
                page_no=106,
                bbox=SimpleNamespace(l=40.0, t=100.0, r=260.0, b=240.0, coord_origin="TOPLEFT"),
            )
        ],
        label="picture",
        caption_text=lambda _doc: "Hình 20.1",
    )
    pic_degenerate = SimpleNamespace(
        prov=[
            SimpleNamespace(
                page_no=109,
                bbox=SimpleNamespace(l=10.0, t=10.0, r=10.0, b=50.0, coord_origin="TOPLEFT"),
            )
        ],
        label="picture",
    )

    mock_doc = SimpleNamespace(
        pages={
            106: SimpleNamespace(size=SimpleNamespace(width=595.0, height=842.0)),
            109: SimpleNamespace(size=SimpleNamespace(width=595.0, height=842.0)),
        },
        pictures=[pic_bottomleft, pic_topleft, pic_degenerate],
    )
    mock_converter = MagicMock()
    mock_converter.convert.return_value = SimpleNamespace(document=mock_doc)

    locator = DoclingFigureLocator(converter=mock_converter)
    assert isinstance(locator, FigureLocator)

    candidates = locator.locate_figures(pdf_file, start_page=106, end_page=109)
    assert len(candidates) == 2
    assert all(isinstance(c, FigureCandidate) for c in candidates)

    # BOTTOMLEFT conversion on height=842: y0 = 842 - 600 = 242, y1 = 842 - 450 = 392
    c1 = candidates[0]
    assert c1.pdf_page == 109
    assert c1.bbox == BoundingBox(x0=50.0, y0=242.0, x1=300.0, y1=392.0)
    assert c1.detected_caption == "Hình 21.1. Sơ đồ khối lệnh lặp while"

    # TOPLEFT stays as-is
    c2 = candidates[1]
    assert c2.pdf_page == 106
    assert c2.bbox == BoundingBox(x0=40.0, y0=100.0, x1=260.0, y1=240.0)
    assert c2.detected_caption == "Hình 20.1"

    with pytest.raises(FileNotFoundError):
        locator.locate_figures(tmp_path / "missing.pdf")

    with pytest.raises(ValueError, match="end_page"):
        locator.locate_figures(pdf_file, start_page=10, end_page=5)

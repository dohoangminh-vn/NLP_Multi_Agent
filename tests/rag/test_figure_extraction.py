"""Unit and smoke tests for PdfiumFigureRenderer, FigureExtractionService, and CLI."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

pytest.importorskip("pypdfium2")

from PIL import Image
from src.rag.config import RAGConfig
from src.rag.exceptions import FigureExtractionError
from src.rag.figures.__main__ import main as figures_cli_main
from src.rag.figures.extraction_service import FigureExtractionService, build_figure_chunk_id
from src.rag.figures.manifest_repository import FigureManifestRepository, compute_file_sha256
from src.rag.figures.models import BoundingBox, FigureManifest, FigureRecord
from src.rag.figures.pdfium_renderer import PdfiumFigureRenderer
from src.rag.interfaces import FigureRenderer, XObjectFigureExtractor
from src.rag.taxonomy import TaxonomyRepository

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class _FakeRenderer:
    """In-memory PNG renderer matching bbox * dpi / 72 for fast deterministic tests."""

    def render_crop(self, pdf_path: Path, pdf_page: int, bbox: BoundingBox, dpi: int = 300) -> bytes:
        w = max(1, int(round(bbox.width * dpi / 72.0)))
        h = max(1, int(round(bbox.height * dpi / 72.0)))
        img = Image.new("RGB", (w, h), color=(240, 245, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()


def _make_manifest(tmp_path: Path, *, pdf_name: str, sha256: str) -> FigureManifest:
    return FigureManifest(
        source_pdf=pdf_name,
        source_sha256=sha256,
        printed_page_offset=1,
        figures=[
            FigureRecord(
                figure_id="fig21_1",
                bai_so=21,
                pdf_page=109,
                printed_page=108,
                muc="1. Lệnh lặp while",
                caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
                description="Sơ đồ khối gồm điều kiện lặp, nhánh Đúng thực hiện khối lệnh, nhánh Sai thoát.",
                bbox=BoundingBox(x0=100.0, y0=120.0, x1=340.0, y1=280.0),
                reviewed=True,
            ),
            FigureRecord(
                figure_id="fig20_1",
                bai_so=20,
                pdf_page=106,
                printed_page=105,
                muc="1. Lệnh lặp for",
                caption="Hình 20.1. Sơ đồ khối lệnh lặp for",
                description="Chưa duyệt nên phải bị bỏ qua khi extract.",
                bbox=BoundingBox(x0=50.0, y0=100.0, x1=250.0, y1=220.0),
                reviewed=False,
            ),
        ],
    )


def test_pdfium_renderer_protocol_and_real_sgk_smoke() -> None:
    renderer = PdfiumFigureRenderer()
    assert isinstance(renderer, FigureRenderer)
    assert isinstance(renderer, XObjectFigureExtractor)

    sgk_pdf = PROJECT_ROOT / "data" / "raw_pdfs" / "sgk-tin-hoc-10-kntt-unicode.pdf"
    assert sgk_pdf.is_file()

    # Clean XObject extraction on page 89 (Hình 16.3)
    xobj_png = renderer.extract_xobject(sgk_pdf, pdf_page=89, xobject_index=0)
    assert xobj_png.startswith(b"\x89PNG\r\n\x1a\n")

    bbox = BoundingBox(x0=80.0, y0=150.0, x1=320.0, y1=350.0)
    png_bytes = renderer.render_crop(sgk_pdf, pdf_page=109, bbox=bbox, dpi=300)
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")

    with Image.open(io.BytesIO(png_bytes)) as img:
        w, h = img.size
    assert abs(w - bbox.width * 300 / 72.0) <= 2
    assert abs(h - bbox.height * 300 / 72.0) <= 2

    with pytest.raises(FigureExtractionError, match="exceeds document page count"):
        renderer.render_crop(sgk_pdf, pdf_page=9999, bbox=bbox, dpi=300)

    with pytest.raises(FigureExtractionError, match="outside page"):
        renderer.render_crop(
            sgk_pdf,
            pdf_page=109,
            bbox=BoundingBox(x0=5000.0, y0=10.0, x1=5100.0, y1=50.0),
            dpi=300,
        )


def test_extraction_service_atomic_idempotent_and_verify_catches_tampering(tmp_path: Path) -> None:
    fake_pdf = tmp_path / "sgk.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4\n%test\n")
    sha = compute_file_sha256(fake_pdf)

    cfg = RAGConfig(
        project_root=tmp_path,
        taxonomy_file=PROJECT_ROOT / "data" / "yccd_taxonomy.json",
        figures_manifest_file=tmp_path / "sgk_figures.json",
        figures_output_dir=tmp_path / "figures",
        figures_report_file=tmp_path / "figures_report.json",
        figure_render_dpi=300,
    )
    taxonomy = TaxonomyRepository.from_json_file(cfg.taxonomy_file)
    repo = FigureManifestRepository(config=cfg, taxonomy=taxonomy)
    manifest = _make_manifest(tmp_path, pdf_name=fake_pdf.name, sha256=sha)
    repo.save(manifest)

    service = FigureExtractionService(repository=repo, renderer=_FakeRenderer(), config=cfg)

    report1 = service.extract()
    report2 = service.extract()  # Idempotent re-run
    assert report1.extracted_count == 1
    assert report1.skipped_unreviewed_count == 1
    assert report1.artifacts[0].chunk_id == "sgk_b21_p0108_fig21_1"
    assert report1.artifacts[0].sha256 == report2.artifacts[0].sha256

    verified = service.verify()
    assert verified.extracted_count == 1

    # Tamper PNG bytes -> verify must detect SHA-256 mismatch
    png_file = cfg.figures_output_dir / "sgk_b21_p0108_fig21_1.png"
    png_file.write_bytes(b"\x89PNG\r\n\x1a\nCORRUPTED")
    with pytest.raises(FigureExtractionError, match="SHA-256 mismatch"):
        service.verify()

    # Delete PNG -> verify must detect missing file
    png_file.unlink()
    with pytest.raises(FigureExtractionError, match="missing"):
        service.verify()


def test_cli_extract_and_verify_roundtrip(tmp_path: Path) -> None:
    sgk_pdf = PROJECT_ROOT / "data" / "raw_pdfs" / "sgk-tin-hoc-10-kntt-unicode.pdf"
    sha = compute_file_sha256(sgk_pdf)
    manifest = FigureManifest(
        source_pdf="data/raw_pdfs/sgk-tin-hoc-10-kntt-unicode.pdf",
        source_sha256=sha,
        printed_page_offset=1,
        figures=[
            FigureRecord(
                figure_id="fig21_1",
                bai_so=21,
                pdf_page=109,
                printed_page=108,
                muc="1. Lệnh lặp while",
                caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
                description="Sơ đồ khối lệnh lặp while.",
                bbox=BoundingBox(x0=80.0, y0=150.0, x1=320.0, y1=320.0),
                reviewed=True,
            )
        ],
    )
    manifest_path = tmp_path / "sgk_figures.json"
    out_dir = tmp_path / "figures"
    report_path = tmp_path / "figures_report.json"

    repo = FigureManifestRepository()
    repo.save(manifest, path=manifest_path)

    rc_extract = figures_cli_main(
        ["extract", "--manifest", str(manifest_path), "--out-dir", str(out_dir), "--report", str(report_path)]
    )
    assert rc_extract == 0
    assert (out_dir / f"{build_figure_chunk_id(manifest.figures[0])}.png").is_file()

    rc_verify = figures_cli_main(
        ["verify", "--manifest", str(manifest_path), "--out-dir", str(out_dir), "--report", str(report_path)]
    )
    assert rc_verify == 0

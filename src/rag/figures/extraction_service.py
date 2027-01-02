"""Orchestration service for atomic, idempotent PNG figure extraction and verification."""

from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional in lightweight venv
    Image = None
from pydantic import ValidationError

from src.rag.config import RAGConfig
from src.rag.exceptions import FigureExtractionError
from src.rag.figures.manifest_repository import FigureManifestRepository, extract_figure_number
from src.rag.figures.models import (
    ExtractedFigureArtifact,
    FigureExtractionReport,
    FigureRecord,
)
from src.rag.interfaces import FigureRenderer, XObjectFigureExtractor

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_FIG_ID_RE = re.compile(r"^fig(\d+)_(\d+)$", re.IGNORECASE)
_PIXEL_TOLERANCE = 2


def build_figure_chunk_id(record: FigureRecord) -> str:
    """Build deterministic figure chunk_id matching sgk_b{bai:02d}_p{page:04d}_fig{bai}_{so}."""
    id_match = _FIG_ID_RE.match(record.figure_id)
    if id_match:
        fig_bai, fig_so = int(id_match.group(1)), int(id_match.group(2))
        return f"sgk_b{record.bai_so:02d}_p{record.printed_page:04d}_fig{fig_bai}_{fig_so}"

    cap_num = extract_figure_number(record.caption)
    if cap_num is not None:
        return f"sgk_b{record.bai_so:02d}_p{record.printed_page:04d}_fig{cap_num[0]}_{cap_num[1]}"

    return f"sgk_b{record.bai_so:02d}_p{record.printed_page:04d}_{record.figure_id}"


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)


def _atomic_write_text(dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(dest)


def _inspect_png(png_bytes: bytes) -> tuple[int, int]:
    """Validate PNG signature and return (width_px, height_px)."""
    if not png_bytes.startswith(_PNG_SIGNATURE):
        raise FigureExtractionError("Invalid PNG header signature.")
    try:
        with Image.open(io.BytesIO(png_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(png_bytes)) as img:
            return img.size
    except Exception as exc:  # noqa: BLE001
        raise FigureExtractionError(f"Corrupted PNG payload: {exc}") from exc


class FigureExtractionService:
    """Coordinates manifest loading, PNG cropping, atomic persistence, and verification."""

    def __init__(
        self,
        repository: FigureManifestRepository,
        renderer: FigureRenderer,
        config: RAGConfig | None = None,
    ) -> None:
        self._repository = repository
        self._renderer = renderer
        self.config = config or repository.config

    def extract(
        self,
        manifest_path: Path | None = None,
        output_dir: Path | None = None,
        report_path: Path | None = None,
    ) -> FigureExtractionReport:
        """Render all reviewed=True manifest figures into PNGs and write an audit report."""
        manifest = self._repository.load(manifest_path, verify_source_sha256=True)
        pdf_path = self._resolve_pdf_path(manifest.source_pdf)
        out_dir = output_dir or self.config.figures_output_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        dpi = self.config.figure_render_dpi

        artifacts: list[ExtractedFigureArtifact] = []
        warnings: list[str] = []
        reviewed_count = 0
        skipped_count = 0

        for record in manifest.figures:
            if not record.reviewed:
                skipped_count += 1
                warnings.append(f"Skipped unreviewed figure '{record.figure_id}' on page {record.printed_page}.")
                continue

            reviewed_count += 1
            chunk_id = build_figure_chunk_id(record)
            if record.xobject_index is not None:
                if not isinstance(self._renderer, XObjectFigureExtractor):
                    raise FigureExtractionError(
                        f"Renderer does not support XObject extraction for '{record.figure_id}'."
                    )
                png_bytes = self._renderer.extract_xobject(
                    pdf_path=pdf_path,
                    pdf_page=record.pdf_page,
                    xobject_index=record.xobject_index,
                )
                extraction_mode = "xobject"
            else:
                png_bytes = self._renderer.render_crop(
                    pdf_path=pdf_path,
                    pdf_page=record.pdf_page,
                    bbox=record.bbox,
                    dpi=dpi,
                )
                extraction_mode = "crop"
            width_px, height_px = _inspect_png(png_bytes)
            sha256 = hashlib.sha256(png_bytes).hexdigest()

            dest_file = out_dir / f"{chunk_id}.png"
            _atomic_write_bytes(dest_file, png_bytes)

            rel_image_path = self._to_relative_posix_path(dest_file, chunk_id)
            artifacts.append(
                ExtractedFigureArtifact(
                    figure_id=record.figure_id,
                    chunk_id=chunk_id,
                    image_path=rel_image_path,
                    width_px=width_px,
                    height_px=height_px,
                    sha256=sha256,
                    extraction_mode=extraction_mode,
                )
            )

        report = FigureExtractionReport(
            source_sha256=manifest.source_sha256,
            dpi=dpi,
            total_manifest_figures=len(manifest.figures),
            total_reviewed_figures=reviewed_count,
            extracted_count=len(artifacts),
            skipped_unreviewed_count=skipped_count,
            excluded_count=len(manifest.excluded_figures),
            artifacts=artifacts,
            warnings=warnings,
        )

        dest_report = report_path or self.config.figures_report_file
        _atomic_write_text(
            dest_report,
            json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        )
        return report

    def verify(
        self,
        manifest_path: Path | None = None,
        output_dir: Path | None = None,
        report_path: Path | None = None,
    ) -> FigureExtractionReport:
        """Verify all extracted PNG files exist, match SHA-256, and match bbox*dpi/72."""
        manifest = self._repository.load(manifest_path, verify_source_sha256=True)
        dest_report = report_path or self.config.figures_report_file
        if not dest_report.is_file():
            raise FigureExtractionError(f"Figures report not found: {dest_report}")

        try:
            raw = json.loads(dest_report.read_text(encoding="utf-8"))
            report = FigureExtractionReport.model_validate(raw)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise FigureExtractionError(f"Invalid figures report '{dest_report}': {exc}") from exc

        if report.source_sha256 != manifest.source_sha256:
            raise FigureExtractionError(
                f"Report source_sha256 ({report.source_sha256}) does not match manifest ({manifest.source_sha256})."
            )

        reviewed_records = {r.figure_id: r for r in manifest.figures if r.reviewed}
        artifacts_by_id = {a.figure_id: a for a in report.artifacts}

        missing_ids = sorted(set(reviewed_records) - set(artifacts_by_id))
        if missing_ids:
            raise FigureExtractionError(f"Missing extracted artifacts for reviewed figures: {missing_ids}")

        out_dir = output_dir or self.config.figures_output_dir
        scale = report.dpi / 72.0

        for fig_id, record in reviewed_records.items():
            artifact = artifacts_by_id[fig_id]
            png_path = out_dir / f"{artifact.chunk_id}.png"
            if not png_path.is_file():
                raise FigureExtractionError(f"Extracted PNG file missing: {png_path}")

            png_bytes = png_path.read_bytes()
            actual_sha = hashlib.sha256(png_bytes).hexdigest()
            if actual_sha != artifact.sha256:
                raise FigureExtractionError(
                    f"SHA-256 mismatch for '{png_path.name}': expected {artifact.sha256}, got {actual_sha}."
                )

            width_px, height_px = _inspect_png(png_bytes)
            if width_px != artifact.width_px or height_px != artifact.height_px:
                raise FigureExtractionError(
                    f"Dimension mismatch for '{png_path.name}': report=({artifact.width_px}x{artifact.height_px}), "
                    f"actual=({width_px}x{height_px})."
                )

            if artifact.extraction_mode == "crop":
                expected_w = record.bbox.width * scale
                expected_h = record.bbox.height * scale
                if abs(width_px - expected_w) > _PIXEL_TOLERANCE or abs(height_px - expected_h) > _PIXEL_TOLERANCE:
                    raise FigureExtractionError(
                        f"Cropped size ({width_px}x{height_px}) for '{fig_id}' deviates > {_PIXEL_TOLERANCE}px "
                        f"from bbox*dpi/72 ({expected_w:.1f}x{expected_h:.1f})."
                    )

        return report

    def _resolve_pdf_path(self, source_pdf: str) -> Path:
        candidate = Path(source_pdf)
        if candidate.is_absolute():
            return candidate
        return self.config.project_root / source_pdf

    def _to_relative_posix_path(self, file_path: Path, chunk_id: str) -> str:
        try:
            return file_path.resolve().relative_to(self.config.project_root.resolve()).as_posix()
        except ValueError:
            return f"data/processed/figures/{chunk_id}.png"

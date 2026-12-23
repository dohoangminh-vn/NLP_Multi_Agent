"""Domain DTOs for textbook figure extraction and figure chunking."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from src.rag.models import ContentType


class BoundingBox(BaseModel):
    """Rectangular crop region in PDF user-space points (top-left or PDF origin consistent)."""

    x0: float = Field(..., ge=0.0)
    y0: float = Field(..., ge=0.0)
    x1: float = Field(..., gt=0.0)
    y1: float = Field(..., gt=0.0)

    @model_validator(mode="after")
    def validate_bounds(self) -> BoundingBox:
        if self.x1 <= self.x0:
            raise ValueError(f"Invalid bbox x bounds: x1 ({self.x1}) must be > x0 ({self.x0}).")
        if self.y1 <= self.y0:
            raise ValueError(f"Invalid bbox y bounds: y1 ({self.y1}) must be > y0 ({self.y0}).")
        return self

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0


class FigureRecord(BaseModel):
    """Curated textbook figure entry stored in data/review/sgk_figures.json."""

    figure_id: str = Field(..., min_length=1)
    bai_so: int = Field(..., ge=16, le=29)
    pdf_page: int = Field(..., ge=1)
    printed_page: int = Field(..., ge=1)
    muc: str = Field(..., min_length=1)
    caption: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    loai_noi_dung: ContentType = "ly_thuyet"
    bbox: BoundingBox
    reviewed: bool = False
    xobject_index: int | None = Field(default=None, ge=0)


class ExcludedFigureRecord(BaseModel):
    """Documented exclusion for textbook figures that cannot be cleanly cropped."""

    bai_so: int = Field(..., ge=16, le=29)
    pdf_page: int = Field(..., ge=1)
    printed_page: int = Field(..., ge=1)
    caption: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=5)


class FigureManifest(BaseModel):
    """Reviewed source-of-truth manifest for textbook figures (Lessons 16-29)."""

    version: str = Field(default="1.0", min_length=1)
    source_pdf: str = Field(..., min_length=1)
    source_sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    printed_page_offset: int = Field(default=1, ge=0)
    figures: list[FigureRecord] = Field(default_factory=list)
    excluded_figures: list[ExcludedFigureRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_figure_ids(self) -> FigureManifest:
        seen: set[str] = set()
        for fig in self.figures:
            if fig.figure_id in seen:
                raise ValueError(f"Duplicate figure_id in manifest: {fig.figure_id!r}")
            seen.add(fig.figure_id)
        return self


class FigureCandidate(BaseModel):
    """Offline layout proposal emitted by a FigureLocator adapter."""

    pdf_page: int = Field(..., ge=1)
    bbox: BoundingBox
    detected_caption: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    source_label: str = Field(default="picture", min_length=1)


class ExtractedFigureArtifact(BaseModel):
    """Metadata and checksum for a single rendered PNG figure asset."""

    figure_id: str = Field(..., min_length=1)
    chunk_id: str = Field(..., min_length=1)
    image_path: str = Field(..., min_length=1)
    width_px: int = Field(..., ge=1)
    height_px: int = Field(..., ge=1)
    sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    extraction_mode: Literal["crop", "xobject"] = "crop"


class FigureExtractionReport(BaseModel):
    """Execution summary and audit log for figure PNG extraction."""

    source_sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    dpi: int = Field(..., ge=72, le=600)
    total_manifest_figures: int = Field(default=0, ge=0)
    total_reviewed_figures: int = Field(default=0, ge=0)
    extracted_count: int = Field(default=0, ge=0)
    skipped_unreviewed_count: int = Field(default=0, ge=0)
    excluded_count: int = Field(default=0, ge=0)
    artifacts: list[ExtractedFigureArtifact] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_artifact_count(self) -> FigureExtractionReport:
        if len(self.artifacts) != self.extracted_count:
            raise ValueError(
                f"extracted_count ({self.extracted_count}) must match len(artifacts) ({len(self.artifacts)})."
            )
        return self

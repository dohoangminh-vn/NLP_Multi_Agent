"""Domain data models and DTOs for the RAG subsystem."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Literal

from pydantic import (
    BaseModel,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from src.rag.exceptions import SyllabusScopeViolationError

DocType = Literal["ct2018", "sgk", "sbt"]
ContentType = Literal["ly_thuyet", "vi_du", "bai_tap", "yccd"]


class SourceCitation(BaseModel):
    """Citation referencing a specific section and page of curriculum material.

    Matches the SourceCitation contract specified in thietke.md Section 4.1,
    with optional additive figure fields (omitted when None on serialization
    to remain 100% backward-compatible with text-only consumers).
    """

    doc_name: str = Field(..., min_length=1)
    bai_so: int = Field(..., ge=16, le=29)
    section_title: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    quoted_text: str = Field(..., min_length=1)
    image_path: str | None = None
    figure_caption: str | None = None

    @model_serializer(mode="wrap")
    def _serialize_backward_compatible(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if data.get("image_path") is None:
            data.pop("image_path", None)
        if data.get("figure_caption") is None:
            data.pop("figure_caption", None)
        return data


class ChunkMetadata(BaseModel):
    """Metadata attached to every DocumentChunk for filtering and attribution."""

    doc_type: DocType
    doc_name: str = Field(..., min_length=1)
    chuong: str = "Chủ đề F: Giải quyết vấn đề với sự trợ giúp của máy tính"
    bai_so: int = Field(..., ge=16, le=29)
    ten_bai: str = Field(..., min_length=1)
    muc: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    loai_noi_dung: ContentType
    yccd_ids: list[str] = Field(default_factory=list)
    modality: Literal["text", "figure"] = "text"
    figure_id: str | None = None
    image_path: str | None = None
    figure_caption: str | None = None

    @model_validator(mode="after")
    def validate_modality_fields(self) -> ChunkMetadata:
        """Enforce consistency between modality and figure-specific fields."""
        if self.modality == "figure":
            if not (self.figure_id and self.figure_id.strip()):
                raise ValueError("figure_id is required when modality='figure'.")
            if not (self.image_path and self.image_path.strip()):
                raise ValueError("image_path is required when modality='figure'.")
            if not (self.figure_caption and self.figure_caption.strip()):
                raise ValueError("figure_caption is required when modality='figure'.")
            _validate_relative_posix_path(self.image_path)
        else:
            if any(v is not None for v in (self.figure_id, self.image_path, self.figure_caption)):
                raise ValueError(
                    "figure_id, image_path, and figure_caption must be None when modality='text'."
                )
        return self


def _validate_relative_posix_path(value: str) -> None:
    """Reject absolute paths, Windows drive/backslash paths, and parent traversals."""
    if "\\" in value or value.startswith("/"):
        raise ValueError(f"image_path must be a relative POSIX path: {value!r}")
    posix = PurePosixPath(value)
    if posix.is_absolute() or Path(value).is_absolute() or ":" in posix.parts[0]:
        raise ValueError(f"image_path must not be absolute or contain drive letters: {value!r}")
    if ".." in posix.parts:
        raise ValueError(f"image_path must not contain parent traversal '..': {value!r}")


class DocumentChunk(BaseModel):
    """Atomic unit of curriculum content with metadata and citation export."""

    chunk_id: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    metadata: ChunkMetadata
    token_count: int = Field(default=0, ge=0)

    def to_source_citation(self, quoted_text: str | None = None) -> SourceCitation:
        """Convert chunk into a standardized SourceCitation for AgentState."""
        if quoted_text is not None:
            quote = quoted_text.strip()
        elif self.metadata.modality == "figure" and self.metadata.figure_caption:
            quote = self.metadata.figure_caption.strip()
        else:
            quote = self.content.strip()[:300]
        return SourceCitation(
            doc_name=self.metadata.doc_name,
            bai_so=self.metadata.bai_so,
            section_title=self.metadata.muc,
            page_number=self.metadata.page_number,
            quoted_text=quote,
            image_path=self.metadata.image_path if self.metadata.modality == "figure" else None,
            figure_caption=(
                self.metadata.figure_caption if self.metadata.modality == "figure" else None
            ),
        )

    def validate_scope(self, target_bai: int) -> None:
        """Assert defense-in-depth: chunk lesson must not exceed target lesson."""
        if self.metadata.bai_so > target_bai:
            raise SyllabusScopeViolationError(
                f"Syllabus scope violation: chunk from lesson {self.metadata.bai_so} "
                f"exceeds target lesson {target_bai}."
            )


class ParsedPage(BaseModel):
    """Page extracted from PDF by layout-aware parser."""

    doc_type: DocType
    doc_name: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    markdown_content: str = Field(..., min_length=1)
    bai_so: int | None = Field(default=None, ge=16, le=29)
    ten_bai: str | None = None
    has_tables: bool = False
    has_code_blocks: bool = False


class IngestionReport(BaseModel):
    """Aggregated ingestion execution statistics and validation results."""

    total_pages_parsed: int = Field(default=0, ge=0)
    total_chunks_created: int = Field(default=0, ge=0)
    chunks_by_lesson: dict[int, int] = Field(default_factory=dict)
    chunks_by_type: dict[ContentType, int] = Field(default_factory=dict)
    bm25_indexed: bool = False
    vector_indexed: bool = False
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_totals(self) -> IngestionReport:
        if self.chunks_by_lesson and sum(self.chunks_by_lesson.values()) != self.total_chunks_created:
            raise ValueError("Sum of chunks_by_lesson must equal total_chunks_created.")
        return self

"""Pydantic DTOs and JSON repository for verified 5-component pedagogical enrichment."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, Field, field_validator, model_validator

from src.tools.ast_guard import ROOT

DEFAULT_ENRICHMENT_PATH = ROOT / "data" / "review" / "lesson_enrichment.json"


def _validate_relative_posix_path(value: str) -> str:
    """Reject absolute paths, Windows drive/backslash paths, and parent traversals."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("image_path must not be empty when provided.")
    if "\\" in cleaned or cleaned.startswith("/"):
        raise ValueError(f"image_path must be a relative POSIX path: {value!r}")
    posix = PurePosixPath(cleaned)
    if posix.is_absolute() or Path(cleaned).is_absolute() or ":" in posix.parts[0]:
        raise ValueError(f"image_path must not be absolute or contain drive letters: {value!r}")
    if ".." in posix.parts:
        raise ValueError(f"image_path must not contain parent traversal '..': {value!r}")
    return cleaned


class SubTaskSpec(BaseModel):
    """Structured sub-task inside Activity 2 aligned with SGK sections."""

    task_code: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    sgk_section: str = Field(..., min_length=1)
    discussion_questions: list[str] = Field(..., min_length=1)
    expected_answers: list[str] = Field(..., min_length=1)
    visual_markdown_table: str | None = None
    image_path: str | None = None
    image_paths: list[str] = Field(default_factory=list)

    @field_validator("image_path")
    @classmethod
    def check_image_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_relative_posix_path(value)

    @field_validator("image_paths")
    @classmethod
    def check_image_paths(cls, values: list[str]) -> list[str]:
        return [_validate_relative_posix_path(item) for item in values]

    @property
    def all_image_paths(self) -> tuple[str, ...]:
        """Return deduplicated ordered image paths combining image_path and image_paths."""
        combined: list[str] = []
        if self.image_path is not None:
            combined.append(self.image_path)
        for path in self.image_paths:
            if path not in combined:
                combined.append(path)
        return tuple(combined)


class MisconceptionExample(BaseModel):
    """Counter-example Python snippet and 3-step hand-trace table for bug discovery."""

    title: str = Field(..., min_length=1)
    misconception_summary: str = Field(..., min_length=1)
    buggy_code: str = Field(..., min_length=1)
    fix_explanation: str = Field(..., min_length=1)
    trace_table_markdown: str = Field(..., min_length=1)

    @field_validator("trace_table_markdown")
    @classmethod
    def check_trace_table(cls, value: str) -> str:
        lines = [line.strip() for line in value.strip().splitlines() if line.strip()]
        pipe_lines = [line for line in lines if line.startswith("|") and line.endswith("|")]
        # Expect header + separator + at least 3 trace steps = >= 5 pipe rows
        if len(pipe_lines) < 5:
            raise ValueError(
                "trace_table_markdown must be a Markdown table with header, separator, and >= 3 trace steps."
            )
        return value.strip()


class DifferentiationCue(BaseModel):
    """In-class teacher observation and tiered adjustment script."""

    basic_struggle: str = Field(..., min_length=1)
    basic_hint: str = Field(..., min_length=1)
    advanced_fast_finisher_prompt: str = Field(..., min_length=1)


class ExitCheckItem(BaseModel):
    """Quick formative check item at Step 4 before handing out worksheets."""

    question: str = Field(..., min_length=1)
    expected_answer: str = Field(..., min_length=1)


class LessonEnrichment(BaseModel):
    """Verified 5-component pedagogical enrichment record for a single lesson."""

    bai_so: int = Field(..., ge=16, le=29)
    ten_bai: str = Field(..., min_length=1)
    visual_table_markdown: str | None = None
    sub_tasks: list[SubTaskSpec] = Field(..., min_length=2)
    misconception: MisconceptionExample
    differentiation: DifferentiationCue
    board_summary: str = Field(..., min_length=1)
    exit_checks: list[ExitCheckItem] = Field(..., min_length=2, max_length=2)
    reviewed: bool = True


class PedagogicalEnrichmentDataset(BaseModel):
    """Collection of verified LessonEnrichment records indexed by lesson number."""

    version: str = "1.0"
    lessons: list[LessonEnrichment] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_lessons(self) -> PedagogicalEnrichmentDataset:
        seen: set[int] = set()
        for item in self.lessons:
            if item.bai_so in seen:
                raise ValueError(f"Duplicate bai_so in pedagogical enrichment dataset: {item.bai_so}")
            seen.add(item.bai_so)
        return self


class JsonPedagogicalEnrichmentRepository:
    """Repository loading verified 5-component enrichment from JSON (DIP/Repository Pattern)."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        missing_ok: bool = True,
    ) -> None:
        self._path = path or DEFAULT_ENRICHMENT_PATH
        self._missing_ok = missing_ok
        self._by_lesson: dict[int, LessonEnrichment] | None = None

    def _ensure_loaded(self) -> dict[int, LessonEnrichment]:
        if self._by_lesson is not None:
            return self._by_lesson
        if not self._path.is_file():
            if self._missing_ok:
                self._by_lesson = {}
                return self._by_lesson
            raise FileNotFoundError(f"Pedagogical enrichment file not found: {self._path}")
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        dataset = PedagogicalEnrichmentDataset.model_validate(raw)
        self._by_lesson = {
            item.bai_so: item for item in dataset.lessons if item.reviewed
        }
        return self._by_lesson

    @classmethod
    def from_dataset(
        cls, dataset: PedagogicalEnrichmentDataset
    ) -> JsonPedagogicalEnrichmentRepository:
        """Build an in-memory repository from an already-validated dataset (useful in tests)."""
        repo = cls(missing_ok=True)
        repo._by_lesson = {item.bai_so: item for item in dataset.lessons if item.reviewed}
        return repo

    def get_enrichment(self, bai_so: int) -> LessonEnrichment | None:
        """Return verified 5-component pedagogical enrichment for bai_so, or None."""
        return self._ensure_loaded().get(bai_so)

    def list_lessons(self) -> tuple[LessonEnrichment, ...]:
        """Return all reviewed enrichment records sorted by lesson number."""
        loaded = self._ensure_loaded()
        return tuple(loaded[k] for k in sorted(loaded))


class NullPedagogicalEnrichmentProvider:
    """Null Object provider disabling 5-component enrichment (used by V0/V1)."""

    def get_enrichment(self, bai_so: int) -> LessonEnrichment | None:
        return None

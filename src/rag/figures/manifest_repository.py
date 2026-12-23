"""Repository for loading, validating, and persisting data/review/sgk_figures.json."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import ValidationError

from src.rag.config import RAGConfig
from src.rag.exceptions import FigureManifestError
from src.rag.figures.models import ExcludedFigureRecord, FigureManifest, FigureRecord
from src.rag.taxonomy import TaxonomyProvider, TaxonomyRepository

_FIGURE_CAPTION_RE = re.compile(r"Hình\s+(\d+)\.(\d+)", re.IGNORECASE)
_FIGURE_ID_RE = re.compile(r"^fig(\d+)_(\d+)$", re.IGNORECASE)


def compute_file_sha256(file_path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of a file."""
    if not file_path.is_file():
        raise FigureManifestError(f"Source file not found for SHA-256 check: {file_path}")
    with file_path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def extract_figure_number(caption: str) -> tuple[int, int] | None:
    """Extract (lesson_num, fig_num) from a caption like 'Hình 21.1. ...'."""
    match = _FIGURE_CAPTION_RE.search(caption)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2))


class FigureManifestRepository:
    """Repository encapsulating access and domain validation for FigureManifest."""

    def __init__(
        self,
        config: RAGConfig | None = None,
        taxonomy: TaxonomyProvider | None = None,
    ) -> None:
        self.config = config or RAGConfig()
        self._taxonomy = taxonomy
        if self._taxonomy is None and self.config.taxonomy_file.is_file():
            self._taxonomy = TaxonomyRepository.from_json_file(self.config.taxonomy_file)

    def load(
        self,
        path: Path | None = None,
        *,
        verify_source_sha256: bool = True,
    ) -> FigureManifest:
        """Load and validate a FigureManifest JSON file."""
        manifest_path = path or self.config.figures_manifest_file
        if not manifest_path.is_file():
            raise FigureManifestError(f"Figure manifest file not found: {manifest_path}")

        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = FigureManifest.model_validate(raw)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise FigureManifestError(f"Invalid figure manifest '{manifest_path}': {exc}") from exc

        self.validate_manifest(manifest, verify_source_sha256=verify_source_sha256)
        return manifest

    def save(
        self,
        manifest: FigureManifest,
        path: Path | None = None,
        *,
        validate: bool = False,
        verify_source_sha256: bool = False,
    ) -> Path:
        """Atomically persist a FigureManifest to disk."""
        if validate:
            self.validate_manifest(manifest, verify_source_sha256=verify_source_sha256)

        dest = path or self.config.figures_manifest_file
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp_path.replace(dest)
        return dest

    def validate_manifest(
        self,
        manifest: FigureManifest,
        *,
        verify_source_sha256: bool = True,
    ) -> None:
        """Enforce source SHA-256, page offset, taxonomy bounds, and Hình N.M invariants."""
        if verify_source_sha256:
            pdf_path = self._resolve_source_pdf(manifest.source_pdf)
            actual_sha = compute_file_sha256(pdf_path)
            if actual_sha != manifest.source_sha256:
                raise FigureManifestError(
                    f"Source PDF SHA-256 mismatch for '{pdf_path.name}': "
                    f"expected {manifest.source_sha256}, got {actual_sha}."
                )

        for record in manifest.figures:
            self._validate_entry_invariants(record)
            id_match = _FIGURE_ID_RE.match(record.figure_id)
            if id_match and int(id_match.group(1)) != record.bai_so:
                raise FigureManifestError(
                    f"Figure ID '{record.figure_id}' lesson prefix does not match bai_so={record.bai_so}."
                )

        for excluded in manifest.excluded_figures:
            self._validate_entry_invariants(excluded)

    def _validate_entry_invariants(self, entry: FigureRecord | ExcludedFigureRecord) -> None:
        """Validate page offset, taxonomy page range, and Hình N.M == bai_so."""
        expected_printed = entry.pdf_page - self.config.sgk_printed_page_offset
        if entry.printed_page != expected_printed:
            raise FigureManifestError(
                f"Page offset mismatch for '{entry.caption}': "
                f"printed_page={entry.printed_page}, expected pdf_page ({entry.pdf_page}) "
                f"- offset ({self.config.sgk_printed_page_offset}) = {expected_printed}."
            )

        if self._taxonomy is not None:
            try:
                lesson = self._taxonomy.get_lesson(entry.bai_so)
            except KeyError as exc:
                raise FigureManifestError(f"Unknown lesson bai_so={entry.bai_so} in taxonomy.") from exc
            if not (lesson.sgk_page_start <= entry.printed_page <= lesson.sgk_page_end):
                raise FigureManifestError(
                    f"Printed page {entry.printed_page} for '{entry.caption}' is outside "
                    f"Lesson {entry.bai_so} SGK range [{lesson.sgk_page_start}, {lesson.sgk_page_end}]."
                )

        parsed_num = extract_figure_number(entry.caption)
        if parsed_num is not None and parsed_num[0] != entry.bai_so:
            raise FigureManifestError(
                f"Caption '{entry.caption}' references lesson {parsed_num[0]}, "
                f"which violates bai_so={entry.bai_so}."
            )

    def _resolve_source_pdf(self, source_pdf: str) -> Path:
        candidate = Path(source_pdf)
        if candidate.is_absolute():
            return candidate
        return self.config.project_root / source_pdf

    @staticmethod
    def find_uncovered_captions(
        manifest: FigureManifest,
        captions_by_printed_page: dict[int, list[str]],
    ) -> list[tuple[int, str]]:
        """Return (printed_page, caption) pairs missing from both figures and excluded_figures."""
        covered: set[tuple[int, tuple[int, int] | str]] = set()
        for entry in [*manifest.figures, *manifest.excluded_figures]:
            num = extract_figure_number(entry.caption)
            key: tuple[int, int] | str = num if num is not None else entry.caption.strip().lower()
            covered.add((entry.printed_page, key))

        missing: list[tuple[int, str]] = []
        for page, captions in sorted(captions_by_printed_page.items()):
            for cap in captions:
                num = extract_figure_number(cap)
                key = num if num is not None else cap.strip().lower()
                if (page, key) not in covered:
                    missing.append((page, cap))
        return missing

"""Read-only adapter exposing reviewed textbook figures per lesson."""

from __future__ import annotations

from collections import defaultdict

from src.rag.config import RAGConfig
from src.rag.figures.manifest_repository import FigureManifestRepository
from src.rag.figures.models import FigureManifest


class ManifestFigureCatalog:
    """Adapter wrapping FigureManifestRepository into an immutable LessonFigureCatalog."""

    def __init__(self, hints_by_lesson: dict[int, tuple[str, ...]] | None = None) -> None:
        self._hints_by_lesson: dict[int, tuple[str, ...]] = dict(hints_by_lesson or {})

    @classmethod
    def from_manifest(cls, manifest: FigureManifest) -> ManifestFigureCatalog:
        """Build an immutable catalog from an in-memory FigureManifest (reviewed=True only)."""
        grouped: dict[int, list[str]] = defaultdict(list)
        for record in manifest.figures:
            if not record.reviewed:
                continue
            caption = record.caption.strip()
            if caption:
                grouped[record.bai_so].append(caption)
        return cls({bai_so: tuple(captions) for bai_so, captions in grouped.items()})

    @classmethod
    def from_repository(
        cls,
        repository: FigureManifestRepository | None = None,
        *,
        verify_source_sha256: bool = False,
    ) -> ManifestFigureCatalog:
        """Load manifest via FigureManifestRepository and build a reviewed-only catalog."""
        repo = repository or FigureManifestRepository()
        manifest = repo.load(verify_source_sha256=verify_source_sha256)
        return cls.from_manifest(manifest)

    @classmethod
    def from_config(
        cls,
        config: RAGConfig | None = None,
        *,
        verify_source_sha256: bool = False,
    ) -> ManifestFigureCatalog:
        """Convenience factory constructing a catalog from RAGConfig."""
        repo = FigureManifestRepository(config=config)
        return cls.from_repository(repo, verify_source_sha256=verify_source_sha256)

    def has_figures(self, bai_so: int) -> bool:
        """Return True when the lesson has at least one reviewed figure in the catalog."""
        return bool(self._hints_by_lesson.get(bai_so))

    def list_figure_hints(self, bai_so: int) -> tuple[str, ...]:
        """Return immutable figure captions/hints for the given lesson."""
        return self._hints_by_lesson.get(bai_so, ())

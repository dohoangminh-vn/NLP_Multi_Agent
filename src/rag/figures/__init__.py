"""Textbook figure extraction and figure chunking package (lazy optional renderer import)."""

from src.rag.figures.catalog import ManifestFigureCatalog
from src.rag.figures.chunk_builder import FigureChunkBuilder, load_figure_chunks
from src.rag.figures.docling_locator import DoclingFigureLocator
from src.rag.figures.extraction_service import FigureExtractionService, build_figure_chunk_id
from src.rag.figures.manifest_repository import FigureManifestRepository
from src.rag.figures.models import (
    BoundingBox,
    ExcludedFigureRecord,
    ExtractedFigureArtifact,
    FigureCandidate,
    FigureExtractionReport,
    FigureManifest,
    FigureRecord,
)


def __getattr__(name: str):
    if name == "PdfiumFigureRenderer":
        from src.rag.figures.pdfium_renderer import PdfiumFigureRenderer

        return PdfiumFigureRenderer
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "BoundingBox",
    "DoclingFigureLocator",
    "ExcludedFigureRecord",
    "ExtractedFigureArtifact",
    "FigureCandidate",
    "FigureChunkBuilder",
    "FigureExtractionReport",
    "FigureExtractionService",
    "FigureManifest",
    "FigureManifestRepository",
    "FigureRecord",
    "ManifestFigureCatalog",
    "PdfiumFigureRenderer",
    "build_figure_chunk_id",
    "load_figure_chunks",
]

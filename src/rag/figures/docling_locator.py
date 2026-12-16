"""Offline Docling adapter implementing FigureLocator without leaking Docling types."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from src.rag.config import RAGConfig
from src.rag.exceptions import FigureExtractionError
from src.rag.figures.models import BoundingBox, FigureCandidate

logger = logging.getLogger(__name__)


def _normalize_bbox(raw_bbox: Any, page_height: float | None) -> BoundingBox | None:
    """Convert a Docling BoundingBox (TOPLEFT or BOTTOMLEFT) into top-left PDF points."""
    left = float(getattr(raw_bbox, "l", 0.0))
    right = float(getattr(raw_bbox, "r", 0.0))
    top = float(getattr(raw_bbox, "t", 0.0))
    bottom = float(getattr(raw_bbox, "b", 0.0))

    origin = str(getattr(raw_bbox, "coord_origin", "TOPLEFT")).upper()
    if "BOTTOMLEFT" in origin and page_height is not None and page_height > 0:
        y0 = page_height - max(top, bottom)
        y1 = page_height - min(top, bottom)
    else:
        y0 = min(top, bottom)
        y1 = max(top, bottom)

    x0 = max(0.0, min(left, right))
    x1 = max(0.0, max(left, right))
    y0 = max(0.0, y0)
    y1 = max(0.0, y1)

    if x1 <= x0 or y1 <= y0:
        return None
    return BoundingBox(x0=round(x0, 2), y0=round(y0, 2), x1=round(x1, 2), y1=round(y1, 2))


def _extract_caption(picture: Any, document: Any) -> str | None:
    """Extract caption string from a Docling PictureItem if available."""
    caption_fn = getattr(picture, "caption_text", None)
    if callable(caption_fn):
        try:
            text = caption_fn(document)
            if isinstance(text, str) and text.strip():
                return text.strip()
        except Exception:  # noqa: BLE001
            pass

    raw_caption = getattr(picture, "caption", None)
    if isinstance(raw_caption, str) and raw_caption.strip():
        return raw_caption.strip()
    return None


class DoclingFigureLocator:
    """Offline FigureLocator adapter backed by Docling DocumentConverter."""

    def __init__(
        self,
        converter: Any | None = None,
        config: RAGConfig | None = None,
    ) -> None:
        self.config = config or RAGConfig()
        self._converter = converter

    def _get_converter(self) -> Any:
        if self._converter is not None:
            return self._converter
        try:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption

            options = PdfPipelineOptions(do_ocr=False)
            self._converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
            )
            return self._converter
        except Exception as exc:  # noqa: BLE001
            raise FigureExtractionError(
                f"Failed to initialize Docling DocumentConverter for figure locating: {exc}"
            ) from exc

    def locate_figures(
        self,
        pdf_path: Path,
        start_page: int | None = None,
        end_page: int | None = None,
    ) -> list[FigureCandidate]:
        """Locate candidate figure regions within pdf_path as pure domain DTOs."""
        if not pdf_path.is_file():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        if start_page is not None and start_page < 1:
            raise ValueError(f"start_page must be >= 1, got {start_page}.")
        if start_page is not None and end_page is not None and end_page < start_page:
            raise ValueError(f"end_page ({end_page}) must be >= start_page ({start_page}).")

        converter = self._get_converter()
        try:
            if start_page is not None and end_page is not None:
                conv_res = converter.convert(str(pdf_path), page_range=(start_page, end_page))
            else:
                conv_res = converter.convert(str(pdf_path))
        except Exception as exc:  # noqa: BLE001
            raise FigureExtractionError(
                f"Docling figure locating failed on '{pdf_path}': {exc}"
            ) from exc

        document = getattr(conv_res, "document", None)
        if document is None:
            return []

        pages_map = getattr(document, "pages", {}) or {}
        pictures = getattr(document, "pictures", []) or []

        candidates: list[FigureCandidate] = []
        for pic in pictures:
            provs = getattr(pic, "prov", []) or []
            if not provs:
                continue
            prov = provs[0]
            page_no = int(getattr(prov, "page_no", 0))
            if page_no < 1:
                continue
            if start_page is not None and page_no < start_page:
                continue
            if end_page is not None and page_no > end_page:
                continue

            page_obj = pages_map.get(page_no)
            page_size = getattr(page_obj, "size", None) if page_obj is not None else None
            page_height = float(getattr(page_size, "height", 0.0)) if page_size is not None else None

            raw_bbox = getattr(prov, "bbox", None)
            if raw_bbox is None:
                continue
            bbox = _normalize_bbox(raw_bbox, page_height)
            if bbox is None:
                logger.warning("Skipping degenerate figure bbox on page %d.", page_no)
                continue

            candidates.append(
                FigureCandidate(
                    pdf_page=page_no,
                    bbox=bbox,
                    detected_caption=_extract_caption(pic, document),
                    source_label=str(getattr(pic, "label", "picture")),
                )
            )

        return candidates

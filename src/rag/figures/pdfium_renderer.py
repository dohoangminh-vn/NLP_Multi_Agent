"""PDFium adapter implementing FigureRenderer to crop PDF regions into PNG bytes."""

from __future__ import annotations

import io
from pathlib import Path

try:
    import pypdfium2 as pdfium
except ImportError:  # pragma: no cover - optional in lightweight venv
    pdfium = None

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional in lightweight venv
    Image = None
from pypdf import PdfReader

from src.rag.exceptions import FigureExtractionError
from src.rag.figures.models import BoundingBox


class PdfiumFigureRenderer:
    """FigureRenderer implementation backed by pypdfium2 and Pillow."""

    def render_crop(
        self,
        pdf_path: Path,
        pdf_page: int,
        bbox: BoundingBox,
        dpi: int = 300,
    ) -> bytes:
        """Render a bounding box on 1-based pdf_page at the given DPI as PNG bytes."""
        if not pdf_path.is_file():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        if pdf_page < 1:
            raise ValueError(f"pdf_page must be >= 1, got {pdf_page}.")
        if dpi < 72 or dpi > 600:
            raise ValueError(f"dpi must be within [72, 600], got {dpi}.")

        doc = pdfium.PdfDocument(str(pdf_path))
        page = None
        try:
            total_pages = len(doc)
            if pdf_page > total_pages:
                raise FigureExtractionError(
                    f"Requested pdf_page={pdf_page} exceeds document page count ({total_pages})."
                )

            page = doc[pdf_page - 1]
            page_w, page_h = page.get_size()
            if bbox.x0 >= page_w or bbox.y0 >= page_h:
                raise FigureExtractionError(
                    f"BoundingBox ({bbox.x0}, {bbox.y0}) is outside page {pdf_page} bounds ({page_w:.1f}x{page_h:.1f})."
                )

            scale = dpi / 72.0
            bitmap = page.render(scale=scale)
            pil_image = bitmap.to_pil()

            left = max(0, int(round(bbox.x0 * scale)))
            top = max(0, int(round(bbox.y0 * scale)))
            right = min(pil_image.width, int(round(bbox.x1 * scale)))
            bottom = min(pil_image.height, int(round(bbox.y1 * scale)))

            if right <= left or bottom <= top:
                raise FigureExtractionError(
                    f"Degenerate pixel crop ({left}, {top}, {right}, {bottom}) on page {pdf_page}."
                )

            cropped = pil_image.crop((left, top, right, bottom))
            buffer = io.BytesIO()
            cropped.save(buffer, format="PNG")
            return buffer.getvalue()
        except FigureExtractionError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise FigureExtractionError(
                f"Failed to render crop on '{pdf_path.name}' page {pdf_page}: {exc}"
            ) from exc
        finally:
            if page is not None:
                page.close()
            doc.close()

    def extract_xobject(
        self,
        pdf_path: Path,
        pdf_page: int,
        xobject_index: int,
    ) -> bytes:
        """Extract an embedded XObject image from 1-based pdf_page and convert to PNG bytes."""
        if not pdf_path.is_file():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        if pdf_page < 1:
            raise ValueError(f"pdf_page must be >= 1, got {pdf_page}.")
        if xobject_index < 0:
            raise ValueError(f"xobject_index must be >= 0, got {xobject_index}.")

        try:
            reader = PdfReader(str(pdf_path))
            if pdf_page > len(reader.pages):
                raise FigureExtractionError(
                    f"Requested pdf_page={pdf_page} exceeds document page count ({len(reader.pages)})."
                )
            images = reader.pages[pdf_page - 1].images
            if xobject_index >= len(images):
                raise FigureExtractionError(
                    f"xobject_index={xobject_index} out of range on page {pdf_page} (count={len(images)})."
                )
            raw_bytes = images[xobject_index].data
            with Image.open(io.BytesIO(raw_bytes)) as img:
                buf = io.BytesIO()
                img.convert("RGB").save(buf, format="PNG")
                return buf.getvalue()
        except FigureExtractionError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise FigureExtractionError(
                f"Failed to extract XObject[{xobject_index}] on '{pdf_path.name}' page {pdf_page}: {exc}"
            ) from exc

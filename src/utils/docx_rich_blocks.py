"""Modular rich-block parser and Word renderers for multimodal CV 5512 DOCX export."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional in lightweight venv
    Image = None

from src.tools.ast_guard import ROOT

logger = logging.getLogger(__name__)

BOARD_BOX_FILL = "EEF5FC"  # Distinct from CODE_FILL ("F2F2F2") reserved for Consolas code blocks
BOARD_BORDER_COLOR = "2F5597"

_FENCE_RE = re.compile(r"^\s*```")
_BOARD_START_RE = re.compile(r"^\s*:::board\s*$", re.IGNORECASE)
_BOARD_END_RE = re.compile(r"^\s*:::\s*$")
_FIGURE_LINE_RE = re.compile(r"^\s*:::figure\s+(.+?)\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|(?:\s*:?-{2,}:?\s*\|)+\s*$")


@dataclass(frozen=True)
class RichBlock:
    """Typed block extracted from lesson-plan text without breaking fenced code."""

    kind: Literal["text", "code", "markdown_table", "board_box", "figure"]
    lines: tuple[str, ...]


class RichBlockParser:
    """Splits rich text into text, code, markdown_table, and board_box segments."""

    @staticmethod
    def _is_pipe_row(line: str) -> bool:
        s = line.strip()
        return s.startswith("|") and s.endswith("|") and s.count("|") >= 2

    def parse(self, text: str) -> list[RichBlock]:
        """Parse normalized text into ordered RichBlock items."""
        blocks: list[RichBlock] = []
        mode: Literal["text", "code", "board"] = "text"
        buf: list[str] = []

        def flush_raw() -> None:
            nonlocal buf
            if not buf:
                return
            if mode == "code":
                while buf and not buf[0].strip():
                    buf.pop(0)
                while buf and not buf[-1].strip():
                    buf.pop()
                if buf:
                    blocks.append(RichBlock(kind="code", lines=tuple(buf)))
            elif mode == "board":
                cleaned = [ln for ln in buf if ln.strip()]
                if cleaned:
                    blocks.append(RichBlock(kind="board_box", lines=tuple(cleaned)))
            else:
                blocks.extend(self._split_text_and_tables(buf))
            buf = []

        for line in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            if mode == "text":
                if _FENCE_RE.match(line):
                    flush_raw()
                    mode = "code"
                    continue
                if _BOARD_START_RE.match(line):
                    flush_raw()
                    mode = "board"
                    continue
                fig_match = _FIGURE_LINE_RE.match(line)
                if fig_match:
                    flush_raw()
                    raw_spec = fig_match.group(1)
                    if "|" in raw_spec:
                        img_path, caption = [p.strip() for p in raw_spec.split("|", 1)]
                        blocks.append(RichBlock(kind="figure", lines=(img_path, caption)))
                    else:
                        blocks.append(RichBlock(kind="figure", lines=(raw_spec.strip(), "")))
                    continue
                buf.append(line)
            elif mode == "code":
                if _FENCE_RE.match(line):
                    flush_raw()
                    mode = "text"
                    continue
                if line.rstrip().endswith("```"):
                    buf.append(line.rstrip()[:-3])
                    flush_raw()
                    mode = "text"
                    continue
                buf.append(line)
            else:  # board
                if _BOARD_END_RE.match(line):
                    flush_raw()
                    mode = "text"
                    continue
                buf.append(line)

        flush_raw()
        return blocks

    def _split_text_and_tables(self, lines: list[str]) -> list[RichBlock]:
        out: list[RichBlock] = []
        text_buf: list[str] = []
        i = 0
        n = len(lines)
        while i < n:
            if (
                i + 1 < n
                and self._is_pipe_row(lines[i])
                and _TABLE_SEP_RE.match(lines[i + 1])
            ):
                if text_buf:
                    out.append(RichBlock(kind="text", lines=tuple(text_buf)))
                    text_buf = []
                tbl_lines = [lines[i], lines[i + 1]]
                i += 2
                while i < n and self._is_pipe_row(lines[i]):
                    tbl_lines.append(lines[i])
                    i += 1
                out.append(RichBlock(kind="markdown_table", lines=tuple(tbl_lines)))
                continue
            text_buf.append(lines[i])
            i += 1
        if text_buf:
            out.append(RichBlock(kind="text", lines=tuple(text_buf)))
        return out


class MarkdownTableBlockRenderer:
    """Renders Markdown pipe tables as nested Word tables with explicit borders."""

    def __init__(
        self,
        *,
        add_run_fn: Callable[..., object],
        new_par_fn: Callable[..., object],
        shade_fn: Callable[[object, str], None],
        set_cell_width_fn: Callable[[object, object], None],
        header_fill: str = "D9D9D9",
    ) -> None:
        self._add_run = add_run_fn
        self._new_par = new_par_fn
        self._shade = shade_fn
        self._set_cell_width = set_cell_width_fn
        self._header_fill = header_fill

    @staticmethod
    def parse_rows(lines: tuple[str, ...]) -> list[list[str]]:
        """Extract header and body cells, skipping the separator row."""
        rows: list[list[str]] = []
        for idx, line in enumerate(lines):
            if idx == 1 and _TABLE_SEP_RE.match(line):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows.append(cells)
        return rows

    DEFAULT_TABLE_WIDTH = Cm(9.2)

    def render(
        self,
        container,
        lines: tuple[str, ...],
        *,
        max_width=None,
    ) -> None:
        """Insert a bordered Word table into a document or parent table cell."""
        if max_width is None:
            max_width = self.DEFAULT_TABLE_WIDTH
        rows = self.parse_rows(lines)
        if not rows:
            return
        n_cols = max(len(r) for r in rows)
        if n_cols == 0:
            return

        table = container.add_table(rows=len(rows), cols=n_cols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        self._apply_borders(table)

        col_width = Cm(max_width.cm / n_cols)
        for row_idx, row_data in enumerate(rows):
            row = table.rows[row_idx]
            for col_idx in range(n_cols):
                cell = row.cells[col_idx]
                self._set_cell_width(cell, col_width)
                if row_idx == 0:
                    self._shade(cell._tc.get_or_add_tcPr(), self._header_fill)
                text = row_data[col_idx] if col_idx < len(row_data) else ""
                par = self._new_par(
                    cell,
                    align=WD_ALIGN_PARAGRAPH.CENTER if row_idx == 0 else None,
                    space_after=Pt(1),
                )
                self._add_run(par, text, bold=(row_idx == 0), size=Pt(11))

        grid = table._tbl.tblGrid
        for gc in grid.findall(qn("w:gridCol")):
            gc.set(qn("w:w"), str(int(col_width.twips)))

    @staticmethod
    def _apply_borders(table) -> None:
        borders = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{side}")
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "4")
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), "595959")
            borders.append(el)
        table._tbl.tblPr.insert_element_before(
            borders,
            "w:shd",
            "w:tblLayout",
            "w:tblCellMar",
            "w:tblLook",
            "w:tblCaption",
            "w:tblDescription",
        )


class FigureBlockRenderer:
    """Safely resolves relative figure paths under project root and embeds scaled PNGs."""

    def __init__(
        self,
        *,
        add_run_fn: Callable[..., object],
        new_par_fn: Callable[..., object],
        project_root: Path = ROOT,
    ) -> None:
        self._add_run = add_run_fn
        self._new_par = new_par_fn
        self._root = project_root.resolve()

    def resolve_safe_path(self, image_path: str) -> Path | None:
        """Validate relative POSIX path anchored under project_root (anti-path-traversal)."""
        raw = (image_path or "").strip()
        if not raw or "\\" in raw or raw.startswith("/"):
            return None
        posix = PurePosixPath(raw)
        if posix.is_absolute() or ":" in posix.parts[0] or ".." in posix.parts:
            return None
        candidate = (self._root / posix).resolve()
        if not candidate.is_relative_to(self._root) or not candidate.is_file():
            return None
        return candidate

    def render(
        self,
        container,
        image_path: str,
        caption: str | None = None,
        *,
        max_width_cm: float = 9.0,
    ) -> bool:
        """Embed PNG image scaled to <= max_width_cm with italic caption; degrade safely."""
        resolved = self.resolve_safe_path(image_path)
        if resolved is None:
            logger.warning("Skipping missing or unsafe figure path in DOCX export: %s", image_path)
            if caption:
                par = self._new_par(container, space_after=Pt(2))
                self._add_run(par, f"[Hình minh họa: {caption}]", italic=True, size=Pt(11))
            return False

        target_width_cm = max_width_cm
        if Image is not None:
            try:
                with Image.open(resolved) as img:
                    natural_cm = (img.width / 300.0) * 2.54
                    target_width_cm = min(max_width_cm, max(min(5.0, max_width_cm), natural_cm))
            except Exception:
                target_width_cm = max_width_cm

        img_par = self._new_par(container, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=Pt(2))
        img_par.paragraph_format.space_before = Pt(3)
        run = img_par.add_run()
        run.add_picture(str(resolved), width=Cm(target_width_cm))
        # Ensure font invariants on the picture run if inspected
        self._add_run(img_par, "", size=Pt(11))

        if caption:
            cap_par = self._new_par(
                container, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=Pt(4)
            )
            self._add_run(cap_par, caption.strip(), italic=True, size=Pt(11))
        return True


class BoardSummaryBoxRenderer:
    """Renders 'Kiến thức trọng tâm ghi bảng' in a distinct shaded callout box."""

    def __init__(
        self,
        *,
        add_run_fn: Callable[..., object],
        new_par_fn: Callable[..., object],
        shade_fn: Callable[[object, str], None],
        ppr_after_shd: tuple[str, ...],
        fill: str = BOARD_BOX_FILL,
    ) -> None:
        self._add_run = add_run_fn
        self._new_par = new_par_fn
        self._shade = shade_fn
        self._ppr_after_shd = ppr_after_shd
        self._fill = fill

    def render(self, container, lines: tuple[str, ...]) -> None:
        """Render board summary paragraphs with light-blue shading (never F2F2F2)."""
        for idx, line in enumerate(lines):
            par = self._new_par(container, space_after=Pt(2 if idx < len(lines) - 1 else 4))
            fmt = par.paragraph_format
            fmt.space_before = Pt(4) if idx == 0 else Pt(0)
            fmt.left_indent = Cm(0.2)
            fmt.right_indent = Cm(0.2)
            ppr = par._p.get_or_add_pPr()
            self._apply_box_border(ppr)
            self._shade(ppr, self._fill)
            is_heading = idx == 0 and "kiến thức trọng tâm" in line.lower()
            self._add_run(par, line.strip(), bold=is_heading, size=Pt(13))

    def _apply_box_border(self, ppr) -> None:
        bdr = OxmlElement("w:pBdr")
        for side, sz in (("top", "4"), ("left", "18"), ("bottom", "4"), ("right", "4")):
            el = OxmlElement(f"w:{side}")
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), sz)
            el.set(qn("w:space"), "4")
            el.set(qn("w:color"), BOARD_BORDER_COLOR)
            bdr.append(el)
        ppr.insert_element_before(bdr, "w:shd", *self._ppr_after_shd)

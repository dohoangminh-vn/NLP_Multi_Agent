"""Unit and integration tests for modular multimodal DOCX rendering (feat-mm-13)."""

from __future__ import annotations

import io
import zipfile

import docx
import pytest
from docx.oxml.ns import qn
from src.agents.detail_designer import DetailDesigner
from src.agents.profiler import build_profile
from src.schemas import LessonOutline, LessonRequest, SourceCitation
from src.utils.docx_exporter import export_lesson_docx
from src.utils.docx_rich_blocks import BOARD_BOX_FILL, FigureBlockRenderer, RichBlockParser


def test_rich_block_parser_separates_code_tables_and_board_box() -> None:
    sample = (
        "Đoạn mở đầu\n"
        "```python\n"
        "# a | b inside code must stay code\n"
        "x = 1\n"
        "```\n"
        "| Bước | k | s |\n"
        "| --- | --- | --- |\n"
        "| 1 | 1 | 1 |\n"
        ":::board\n"
        "Kiến thức trọng tâm ghi bảng:\n"
        "Cú pháp while\n"
        ":::\n"
        "Đoạn kết"
    )
    blocks = RichBlockParser().parse(sample)
    kinds = [b.kind for b in blocks]
    assert kinds == ["text", "code", "markdown_table", "board_box", "text"]
    assert "# a | b inside code must stay code" in blocks[1].lines[0]
    assert "Cú pháp while" in blocks[3].lines


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../secret.png",
        "data/../secret.png",
        "/etc/passwd",
        r"data\processed\figures\sgk_b21_p0108_fig21_1.png",
        "C:/Windows/win.ini",
        "data/processed/figures/does_not_exist.png",
    ],
)
def test_figure_block_renderer_rejects_traversal_and_missing_files(unsafe_path: str) -> None:
    renderer = FigureBlockRenderer(add_run_fn=lambda p, t, **kw: p.add_run(t), new_par_fn=lambda c, **kw: c.add_paragraph())
    assert renderer.resolve_safe_path(unsafe_path) is None

    doc = docx.Document()
    rendered = renderer.render(doc, unsafe_path, caption="Hình lỗi")
    assert rendered is False


def test_export_multimodal_docx_embeds_png_nested_tables_board_box_and_keeps_font_parity() -> None:
    req = LessonRequest(target_bai=21, topic_name="Câu lệnh lặp while", scope_mode="45m_theory")
    outline = LessonOutline(
        activity_titles=["Khởi động", "Hình thành kiến thức", "Luyện tập", "Vận dụng"],
        activity_minutes=[5, 20, 12, 8],
    )
    chunks = [
        SourceCitation(
            doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống",
            bai_so=21,
            section_title="1. Lệnh lặp while",
            page_number=108,
            quoted_text="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
            image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
            figure_caption="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
        )
    ]
    plan = DetailDesigner(llm=None).offline_plan(req, outline, build_profile(req), chunks)
    raw_docx = export_lesson_docx(req, plan)
    assert raw_docx[:2] == b"PK"

    with zipfile.ZipFile(io.BytesIO(raw_docx)) as zf:
        media_files = [name for name in zf.namelist() if name.startswith("word/media/")]
        assert len(media_files) >= 1

    doc = docx.Document(io.BytesIO(raw_docx))
    board_pars = []
    for p in doc.element.body.iter(qn("w:p")):
        ppr = p.find(qn("w:pPr"))
        shd = None if ppr is None else ppr.find(qn("w:shd"))
        fill = None if shd is None else shd.get(qn("w:fill"))
        if fill == BOARD_BOX_FILL:
            board_pars.append(p)
        for r in p.iter(qn("w:r")):
            if not any((t.text or "") for t in r.iter(qn("w:t"))):
                continue
            rpr = r.find(qn("w:rPr"))
            rfonts = None if rpr is None else rpr.find(qn("w:rFonts"))
            assert rfonts is not None
            ascii_font = rfonts.get(qn("w:ascii"))
            ea_font = rfonts.get(qn("w:eastAsia"))
            assert ascii_font == ea_font
            if fill == "F2F2F2":
                assert ascii_font == "Consolas"
            else:
                assert ascii_font in ("Times New Roman", "Consolas")

    assert len(board_pars) >= 2
    # Nested Markdown tables exist inside activity 2's 4-step table (Step 2 & Expected Product)
    step_tables = [t for t in doc.tables if t.cell(0, 0).text == "Hoạt động của GV – HS"]
    assert len(step_tables) == 4
    assert len(step_tables[1].cell(2, 0).tables) >= 1
    assert len(step_tables[1].cell(1, 1).tables) >= 1

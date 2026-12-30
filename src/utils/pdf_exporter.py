"""Xuất Kế hoạch bài dạy (Công văn 5512) sang PDF chuẩn A4 hỗ trợ tiếng Việt Unicode."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Sequence

from src.schemas import CriticReport, LessonPlan5512, LessonRequest

# Danh sách font TrueType hỗ trợ đầy đủ tiếng Việt trên Linux (Docker) và Windows
_FONT_CANDIDATES: list[tuple[str, str]] = [
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ),
    (
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ),
    (
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
    ),
]


def _find_unicode_fonts() -> tuple[Optional[str], Optional[str]]:
    for reg, bold in _FONT_CANDIDATES:
        if Path(reg).is_file():
            return reg, bold if Path(bold).is_file() else reg
    return None, None


def _clean_text(text: str, *, unicode_ok: bool) -> str:
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    # Loại bỏ ký tự điều khiển không in được trừ \n
    raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", raw)
    # Chèn điểm ngắt cho chuỗi quá dài không có khoảng trắng (URL/chuỗi liền)
    raw = re.sub(r"(\S{60})(?=\S)", r"\1 ", raw)
    if not unicode_ok:
        return raw.encode("latin-1", "replace").decode("latin-1")
    return raw


def _strip_markdown_inline(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    return s.strip()


def export_lesson_pdf(
    req: LessonRequest,
    plan: LessonPlan5512,
    verification: Sequence[dict] = (),
    *,
    school: str = "",
    teacher: str = "",
    critic_report: Optional[CriticReport] = None,
    department: str = "Tin học",
) -> bytes:
    """Render kế hoạch bài dạy 5512 sang bytes PDF (A4, font tiếng Việt sắc nét)."""
    try:
        from fpdf import FPDF
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Thiếu thư viện fpdf2 để xuất PDF. Hãy cài `pip install fpdf2`.") from exc

    reg_font, bold_font = _find_unicode_fonts()
    use_unicode = reg_font is not None
    font_family = "VNFont" if use_unicode else "Helvetica"

    class _LessonPDF(FPDF):
        def footer(self):
            self.set_y(-14)
            self.set_font(font_family, "", 8.5)
            self.set_text_color(100, 116, 139)
            self.cell(0, 8, f"Trang {self.page_no()}/{{nb}}", align="R")

    pdf = _LessonPDF(orientation="P", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(16, 16, 16)

    if use_unicode and reg_font:
        pdf.add_font(font_family, "", reg_font)
        pdf.add_font(font_family, "B", bold_font or reg_font)

    pdf.add_page()
    content_w = pdf.w - pdf.l_margin - pdf.r_margin

    def _txt(s: str) -> str:
        return _clean_text(_strip_markdown_inline(s), unicode_ok=use_unicode)

    def _heading(title: str) -> None:
        pdf.ln(3)
        pdf.set_font(font_family, "B", 11.5)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(content_w, 6.5, _txt(title), new_x="LMARGIN", new_y="NEXT")
        y = pdf.get_y()
        pdf.set_draw_color(203, 213, 225)
        pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
        pdf.ln(2.5)

    def _kv(label: str, body: str) -> None:
        if not (body or "").strip():
            return
        pdf.set_font(font_family, "B", 9.8)
        pdf.set_text_color(30, 41, 59)
        pdf.multi_cell(content_w, 5.5, _txt(label), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(font_family, "", 9.6)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(content_w, 5.4, _txt(body), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    # 1. Đầu trang hành chính
    meta_top_parts: list[str] = []
    if school:
        meta_top_parts.append(f"Trường: {school}")
    if department:
        meta_top_parts.append(f"Tổ/Bộ môn: {department}")
    if teacher:
        meta_top_parts.append(f"Giáo viên: {teacher}")
    if meta_top_parts:
        pdf.set_font(font_family, "", 9)
        pdf.set_text_color(100, 116, 139)
        pdf.multi_cell(content_w, 5, _txt("  ·  ".join(meta_top_parts)), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    title = f"Bài {req.target_bai} – {req.topic_name}" if req.target_bai else (req.topic_name or "Kế hoạch bài dạy")
    pdf.set_font(font_family, "B", 14.5)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(content_w, 7.5, _txt(f"KẾ HOẠCH BÀI DẠY: {title}"), new_x="LMARGIN", new_y="NEXT")

    sub_parts = [
        f"Chế độ: {'Tài liệu PDF / Tổng quát' if req.lesson_mode == 'general' else 'SGK Tin học 10 (KNTT)'}",
        f"Thời lượng: {req.target_minutes} phút",
        f"Phân hoá: {req.basic_ratio:.0%}/{req.standard_ratio:.0%}/{req.advanced_ratio:.0%}",
    ]
    if req.class_profile_name:
        sub_parts.append(f"Hồ sơ lớp: {req.class_profile_name}")
    pdf.set_font(font_family, "", 9.2)
    pdf.set_text_color(71, 85, 105)
    pdf.multi_cell(content_w, 5.2, _txt(" · ".join(sub_parts)), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # I. Mục tiêu
    _heading("I. MỤC TIÊU BÀI HỌC")
    _kv("1. Kiến thức:", plan.knowledge_goals)
    _kv("2. Năng lực chung:", plan.general_competencies)
    _kv("3. Năng lực Tin học:", plan.cs_competencies)
    _kv("4. Phẩm chất:", plan.qualities)

    # II. Thiết bị dạy học
    _heading("II. THIẾT BỊ DẠY HỌC VÀ HỌC LIỆU")
    pdf.set_font(font_family, "", 9.6)
    pdf.set_text_color(51, 65, 85)
    pdf.multi_cell(content_w, 5.4, _txt(plan.teaching_materials or "Máy tính, máy chiếu, học liệu SGK/PDF."), new_x="LMARGIN", new_y="NEXT")

    # III. Tiến trình dạy học
    _heading("III. TIẾN TRÌNH DẠY HỌC")
    for idx, act in enumerate(plan.activities, start=1):
        bloom_txt = f" · Bloom: {', '.join(act.bloom_levels)}" if act.bloom_levels else ""
        pdf.set_font(font_family, "B", 10.2)
        pdf.set_text_color(3, 105, 161)
        pdf.multi_cell(
            content_w,
            6,
            _txt(f"Hoạt động {idx}: {act.activity_name} ({act.duration_minutes} phút{bloom_txt})"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        _kv("a) Mục tiêu:", act.goal)
        _kv("b) Nội dung & Tổ chức thực hiện:", act.content)
        _kv("c) Sản phẩm dự kiến:", act.expected_product)
        if act.differentiation_notes:
            _kv("d) Phân hoá tại lớp:", act.differentiation_notes)
        pdf.ln(1)

    # IV. Phân tích Bloom & Mô phỏng (nếu có)
    if critic_report and (critic_report.bloom_metrics or critic_report.persona_feedback):
        _heading("IV. PHÂN TÍCH THANG TƯ DUY BLOOM & MÔ PHỎNG LỚP HỌC")
        bm = critic_report.bloom_metrics
        if bm:
            summary_bm = (
                f"Khớp mục tiêu (Alignment): {bm.bloom_alignment:.0%}  ·  "
                f"Bao phủ (Coverage): {bm.bloom_coverage:.0%}  ·  "
                f"Tăng tiến (Progression): {bm.bloom_progression:.0%}  ·  "
                f"Động từ (Verb Consistency): {bm.bloom_verb_consistency:.0%}"
            )
            pdf.set_font(font_family, "", 9.5)
            pdf.set_text_color(51, 65, 85)
            pdf.multi_cell(content_w, 5.5, _txt(summary_bm), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.5)
        for pf in critic_report.persona_feedback or []:
            diff_map = {"too_easy": "Hơi dễ", "appropriate": "Vừa sức", "too_hard": "Hơi khó"}
            note = pf.suggested_scaffolding or pf.persona_summary or ""
            _kv(f"- Nhóm {pf.tier} ({diff_map.get(pf.perceived_difficulty, pf.perceived_difficulty)}):", note)

    # V. Phiếu học tập phân hoá
    if plan.worksheets:
        _heading("V. PHIẾU HỌC TẬP PHÂN HOÁ")
        for idx, ws in enumerate(plan.worksheets, start=1):
            pdf.set_font(font_family, "B", 10.2)
            pdf.set_text_color(15, 23, 42)
            pdf.multi_cell(
                content_w,
                6,
                _txt(f"Phiếu {idx} – Mức {ws.tier} ({ws.bloom_level})"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_font(font_family, "", 9.5)
            pdf.set_text_color(51, 65, 85)
            pdf.multi_cell(content_w, 5.4, _txt(ws.prompt_text), new_x="LMARGIN", new_y="NEXT")
            if ws.starter_code.strip():
                pdf.ln(1)
                pdf.set_fill_color(244, 247, 250)
                pdf.set_draw_color(219, 229, 238)
                pdf.set_font(font_family, "", 8.8)
                pdf.set_text_color(30, 41, 59)
                pdf.multi_cell(
                    content_w,
                    4.8,
                    _clean_text(ws.starter_code.strip(), unicode_ok=use_unicode),
                    border=1,
                    fill=True,
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
            pdf.ln(2.5)

    out = pdf.output()
    return bytes(out)

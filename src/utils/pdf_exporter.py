"""Xuất Kế hoạch bài dạy (Công văn 5512) sang PDF chuẩn A4 giống 1:1 bản Word (.docx).

Cơ chế chính:
  1. Dựng chính xác file `.docx` từ `export_lesson_docx()` (đầy đủ đầu trang, bảng 2 cột 4 bước,
     hình minh hoạ, Phụ lục Phiếu học tập tách trang, Đáp án & kết quả kiểm định).
  2. Chuyển đổi trực tiếp `.docx` → `.pdf` bằng LibreOffice Writer (headless) với hồ sơ tạm cô lập
     cho từng lượt xuất để hỗ trợ nhiều giảng viên tải đồng thời.
  3. Dự phòng (`fpdf2`): chỉ dùng khi chạy trên máy local chưa cài LibreOffice.
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Sequence

from src.schemas import CriticReport, LessonPlan5512, LessonRequest

logger = logging.getLogger(__name__)

# Danh sách font TrueType hỗ trợ tiếng Việt cho chế độ dự phòng fpdf2
_FONT_CANDIDATES: list[tuple[str, str]] = [
    (
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "C:/Windows/Fonts/times.ttf",
        "C:/Windows/Fonts/timesbd.ttf",
    ),
    (
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ),
]

_WINDOWS_SOFFICE_CANDIDATES = (
    Path("C:/Program Files/LibreOffice/program/soffice.exe"),
    Path("C:/Program Files (x86)/LibreOffice/program/soffice.exe"),
)


def find_soffice_executable() -> Optional[str]:
    """Tìm đường dẫn thực thi LibreOffice (`soffice` / `libreoffice`) nếu máy đã cài."""
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    for win_path in _WINDOWS_SOFFICE_CANDIDATES:
        if win_path.is_file():
            return str(win_path)
    return None


def convert_docx_bytes_to_pdf(docx_bytes: bytes, *, timeout_s: int = 45) -> Optional[bytes]:
    """Chuyển trực tiếp bytes `.docx` sang `.pdf` 1:1 bằng LibreOffice headless.

    Trả về `bytes` PDF nếu thành công, hoặc `None` nếu máy chưa cài LibreOffice.
    """
    soffice = find_soffice_executable()
    if not soffice or not docx_bytes:
        return None

    with tempfile.TemporaryDirectory(prefix="khbd_pdf_") as tmp_str:
        tmp_dir = Path(tmp_str)
        profile_dir = tmp_dir / "lo_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        in_docx = tmp_dir / "lesson.docx"
        in_docx.write_bytes(docx_bytes)

        profile_uri = profile_dir.resolve().as_uri()
        cmd = [
            soffice,
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--norestore",
            f"-env:UserInstallation={profile_uri}",
            "--convert-to",
            "pdf:writer_pdf_Export",
            "--outdir",
            str(tmp_dir),
            str(in_docx),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            logger.warning("LibreOffice chuyển PDF thất bại: %s", exc)
            return None

        out_pdf = tmp_dir / "lesson.pdf"
        if proc.returncode == 0 and out_pdf.is_file():
            data = out_pdf.read_bytes()
            if data.startswith(b"%PDF"):
                return data
        logger.warning(
            "LibreOffice trả mã %s khi xuất PDF: %s",
            proc.returncode,
            (proc.stderr or proc.stdout or "").strip()[:300],
        )
        return None


def _find_unicode_fonts() -> tuple[Optional[str], Optional[str]]:
    for reg, bold in _FONT_CANDIDATES:
        if Path(reg).is_file():
            return reg, bold if Path(bold).is_file() else reg
    return None, None


def _clean_text(text: str, *, unicode_ok: bool) -> str:
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", raw)
    raw = re.sub(r"(\S{60})(?=\S)", r"\1 ", raw)
    if not unicode_ok:
        return raw.encode("latin-1", "replace").decode("latin-1")
    return raw


def _strip_markdown_inline(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    return s.strip()


def _export_lesson_pdf_fallback(
    req: LessonRequest,
    plan: LessonPlan5512,
    verification: Sequence[dict] = (),
    *,
    school: str = "",
    teacher: str = "",
    critic_report: Optional[CriticReport] = None,
    department: str = "Tin học",
) -> bytes:
    """Bộ xuất PDF dự phòng bằng fpdf2 khi chạy local không có LibreOffice."""
    try:
        from fpdf import FPDF
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Thiếu LibreOffice và fpdf2 để xuất PDF.") from exc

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

    meta_top_parts: list[str] = []
    if school:
        meta_top_parts.append(f"Trường: {school}")
    if department:
        meta_top_parts.append(f"Tổ: {department}")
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
    pdf.ln(2)

    _heading("I. MỤC TIÊU")
    _kv("1. Kiến thức:", plan.knowledge_goals)
    _kv("2. Năng lực chung:", plan.general_competencies)
    _kv("3. Năng lực Tin học:", plan.cs_competencies)
    _kv("4. Phẩm chất:", plan.qualities)

    _heading("II. THIẾT BỊ DẠY HỌC VÀ HỌC LIỆU")
    pdf.set_font(font_family, "", 9.6)
    pdf.set_text_color(51, 65, 85)
    pdf.multi_cell(content_w, 5.4, _txt(plan.teaching_materials or ""), new_x="LMARGIN", new_y="NEXT")

    _heading("III. TIẾN TRÌNH DẠY HỌC")
    for idx, act in enumerate(plan.activities, start=1):
        pdf.set_font(font_family, "B", 10.2)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(
            content_w,
            6,
            _txt(f"Hoạt động {idx}: {act.activity_name} ({act.duration_minutes} phút)"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        _kv("a) Mục tiêu:", act.goal)
        _kv("b) Nội dung:", act.content)
        _kv("c) Sản phẩm:", act.expected_product)
        steps = [
            ("Bước 1. Chuyển giao nhiệm vụ:", act.step1_transfer),
            ("Bước 2. Thực hiện nhiệm vụ:", act.step2_execute),
            ("Bước 3. Báo cáo, thảo luận:", act.step3_report),
            ("Bước 4. Kết luận, nhận định:", act.step4_conclude),
        ]
        if any(s[1].strip() for s in steps):
            _kv("d) Tổ chức thực hiện:", "\n".join(f"{lbl} {val}" for lbl, val in steps if val.strip()))
        pdf.ln(1)

    if plan.worksheets:
        _heading("PHỤ LỤC – PHIẾU HỌC TẬP PHÂN HOÁ")
        for idx, ws in enumerate(plan.worksheets, start=1):
            _kv(f"Phiếu {idx} – {ws.tier} ({ws.bloom_level}):", ws.prompt_text)
            if ws.starter_code.strip():
                pdf.set_fill_color(244, 247, 250)
                pdf.set_draw_color(219, 229, 238)
                pdf.set_font(font_family, "", 8.8)
                pdf.multi_cell(
                    content_w,
                    4.8,
                    _clean_text(ws.starter_code.strip(), unicode_ok=use_unicode),
                    border=1,
                    fill=True,
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
                pdf.ln(2)

    return bytes(pdf.output())


def export_lesson_pdf(
    req: LessonRequest,
    plan: LessonPlan5512,
    verification: Sequence[dict] = (),
    *,
    school: str = "",
    teacher: str = "",
    critic_report: Optional[CriticReport] = None,
    department: str = "Tin học",
    docx_bytes: Optional[bytes] = None,
) -> bytes:
    """Xuất PDF giống 1:1 bản Word (.docx) chuẩn Công văn 5512."""
    from src.utils.docx_exporter import export_lesson_docx

    raw_docx = docx_bytes
    if raw_docx is None:
        raw_docx = export_lesson_docx(
            req,
            plan,
            verification,
            school=school,
            teacher=teacher,
            critic_report=critic_report,
            department=department,
        )

    converted = convert_docx_bytes_to_pdf(raw_docx)
    if converted is not None:
        return converted

    return _export_lesson_pdf_fallback(
        req,
        plan,
        verification,
        school=school,
        teacher=teacher,
        critic_report=critic_report,
        department=department,
    )

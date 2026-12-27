"""Unit and integration tests for DocxAndPlanCodeGrader (P2P & F2P gates)."""

from __future__ import annotations

import io
import zipfile

from eval.mm_ablation.code_grader import DocxAndPlanCodeGrader
from eval.mm_ablation.variants import AblationVariantFactory
from src.schemas import LessonRequest, SourceCitation
from src.utils.docx_exporter import export_lesson_docx


def test_code_grader_distinguishes_v0_and_v2_on_lesson21_and_lesson22() -> None:
    factory = AblationVariantFactory()
    grader = DocxAndPlanCodeGrader()

    # Lesson 21 (visual lesson)
    req21 = LessonRequest(
        target_bai=21,
        topic_name="Câu lệnh lặp while",
        scope_mode="45m_theory",
        target_minutes=45,
        bypass_hitl=True,
    )
    out21_v0 = factory.build("V0").run_lesson(req21)
    rep21_v0 = grader.grade(req21, out21_v0.plan, out21_v0.docx_bytes, out21_v0.retrieved_chunks)
    assert rep21_v0.p2p_passed is True
    assert rep21_v0.f2p_passed is False

    out21_v2 = factory.build("V2").run_lesson(req21)
    rep21_v2 = grader.grade(req21, out21_v2.plan, out21_v2.docx_bytes, out21_v2.retrieved_chunks)
    assert rep21_v2.p2p_passed is True
    assert rep21_v2.f2p_passed is True
    assert len(rep21_v2.media_sha256s) >= 1

    # Lesson 22 (non-visual lesson): V2 passes both P2P & F2P with 0 unexpected images
    req22 = LessonRequest(
        target_bai=22,
        topic_name="Kiểu dữ liệu danh sách",
        scope_mode="45m_theory",
        target_minutes=45,
        bypass_hitl=True,
    )
    out22_v2 = factory.build("V2").run_lesson(req22)
    rep22_v2 = grader.grade(req22, out22_v2.plan, out22_v2.docx_bytes, out22_v2.retrieved_chunks)
    assert rep22_v2.p2p_passed is True
    assert rep22_v2.f2p_passed is True
    assert rep22_v2.media_sha256s == ()


def test_code_grader_catches_future_figure_leak_and_corrupted_ooxml() -> None:
    factory = AblationVariantFactory()
    grader = DocxAndPlanCodeGrader()

    # Inject Lesson 21 image into Lesson 20 plan -> must fail P2P image_scope_no_future_leak
    req20 = LessonRequest(
        target_bai=20,
        topic_name="Câu lệnh lặp for",
        scope_mode="45m_theory",
        target_minutes=45,
        bypass_hitl=True,
    )
    out20 = factory.build("V2").run_lesson(req20)
    leaked_plan = out20.plan.model_copy(deep=True)
    leaked_plan.activities[1].citations.append(
        SourceCitation(
            doc_name="SGK Tin học 10",
            bai_so=21,
            section_title="1. While",
            page_number=108,
            quoted_text="Hình 21.1",
            image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
            figure_caption="Hình 21.1",
        )
    )
    leaked_docx = export_lesson_docx(req20, leaked_plan)
    leak_report = grader.grade(req20, leaked_plan, leaked_docx, out20.retrieved_chunks)
    assert leak_report.p2p_passed is False
    checks_by_name = {c.name: c for c in leak_report.p2p_checks}
    assert checks_by_name["p2p_image_scope_no_future_leak"].passed is False

    # Corrupt word/_rels/document.xml.rels -> must fail p2p_ooxml_zip_valid
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(out20.docx_bytes), "r") as src_zip, zipfile.ZipFile(
        buf, "w"
    ) as dst_zip:
        for item in src_zip.infolist():
            if item.filename == "word/_rels/document.xml.rels":
                dst_zip.writestr(item, b"<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'/>")
            else:
                dst_zip.writestr(item, src_zip.read(item.filename))
    broken_report = grader.grade(req20, out20.plan, buf.getvalue(), out20.retrieved_chunks)
    assert broken_report.p2p_passed is False
    broken_checks = {c.name: c for c in broken_report.p2p_checks}
    assert broken_checks["p2p_ooxml_zip_valid"].passed is False

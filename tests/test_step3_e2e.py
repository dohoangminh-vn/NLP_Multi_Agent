"""End-to-end Step 3 verification: Retriever -> Profiler -> Outline -> Designer -> Critic C1-C7 -> DOCX."""

from __future__ import annotations

import io
import json
import zipfile

import docx
import pytest
from src.agents.critic import CriticAgent
from src.agents.detail_designer import DetailDesigner
from src.agents.outline_planner import OutlinePlanner
from src.agents.profiler import ClassProfiler
from src.agents.retriever import build_benchmark_retriever
from src.schemas import LessonPlan5512, LessonRequest
from src.utils.docx_exporter import export_lesson_docx
from src.utils.docx_rich_blocks import BOARD_BOX_FILL


def _run_pipeline(bai_so: int, topic_name: str):
    req = LessonRequest(
        target_bai=bai_so,
        topic_name=topic_name,
        scope_mode="45m_theory",
        target_minutes=45,
        bypass_hitl=True,
    )
    retriever = build_benchmark_retriever()
    retrieved_chunks = retriever.retrieve(req)
    assert retrieved_chunks
    assert all(c.bai_so <= bai_so for c in retrieved_chunks)

    profile = json.loads(ClassProfiler()({"request": req})["bloom_matrix_json"])
    outline = OutlinePlanner(llm=None).plan(req, profile, retrieved_chunks)
    outline = outline.model_copy(update={"is_approved": True})

    plan = DetailDesigner(llm=None).design(req, outline, profile, retrieved_chunks)
    assert isinstance(plan, LessonPlan5512)

    review = CriticAgent(llm=None).review(req, plan, retrieved_chunks)
    return req, retrieved_chunks, plan, review.report


@pytest.mark.parametrize(
    "bai_so,topic_name,expect_visual",
    [
        (21, "Câu lệnh lặp while", True),
        (22, "Kiểu dữ liệu danh sách", False),
    ],
)
def test_step3_e2e_passes_critic_and_exports_multimodal_docx(
    bai_so: int,
    topic_name: str,
    expect_visual: bool,
) -> None:
    req, retrieved_chunks, plan, report = _run_pipeline(bai_so, topic_name)

    # Critic C1-C7 deterministic gates
    assert report.is_passed is True, f"Critic failed: {report.revision_instructions}"
    assert report.ast_violations == []
    assert report.sandbox_failures == []
    assert report.total_minutes_checked == 45
    assert report.citation_precision == 1.0
    assert report.differentiation_score == 1.0
    assert len(plan.activities) == 4
    assert sum(a.duration_minutes for a in plan.activities) == 45

    act2 = plan.activities[1]
    assert "Nhiệm vụ 2.1" in act2.content
    assert "Nhiệm vụ 2.2" in act2.content
    assert "Phản ví dụ" in act2.content
    assert "Nhóm Cơ bản" in act2.step2_execute
    assert "Nhóm Nâng cao" in act2.step2_execute
    assert "Kiến thức trọng tâm ghi bảng" in act2.step4_conclude
    assert "Exit Check" in act2.step4_conclude

    if expect_visual:
        assert any(c.image_path for c in retrieved_chunks)
        assert any(c.image_path for c in act2.citations)
    else:
        assert not any(c.image_path for c in retrieved_chunks)

    raw_docx = export_lesson_docx(req, plan)
    assert raw_docx[:2] == b"PK"

    with zipfile.ZipFile(io.BytesIO(raw_docx)) as zf:
        media = [name for name in zf.namelist() if name.startswith("word/media/")]
        if expect_visual:
            assert len(media) >= 1
        else:
            assert media == []

    doc = docx.Document(io.BytesIO(raw_docx))
    step_tables = [t for t in doc.tables if t.cell(0, 0).text == "Hoạt động của GV – HS"]
    assert len(step_tables) == 4
    assert len(step_tables[1].cell(2, 0).tables) >= 1

    # Verify board box fill ('EEF5FC') exists
    fills = {
        shd.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill")
        for shd in doc.element.body.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}shd")
    }
    assert BOARD_BOX_FILL in fills

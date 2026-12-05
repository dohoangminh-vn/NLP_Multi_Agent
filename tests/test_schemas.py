"""Hợp đồng schema (TV1) + Profiler / Outline Planner / Designer (TV3)."""

import json

import pytest
from pydantic import ValidationError

from src.agents.detail_designer import DetailDesigner, bank_worksheets
from src.agents.outline_planner import OutlinePlanner
from src.agents.profiler import ClassProfiler, allocate_minutes, build_profile
from src.schemas import AgentState, LessonOutline, LessonPlan5512, LessonRequest, SourceCitation
from src.utils.llm import ScriptedLLM
from src.utils.pedagogy_validator import PedagogyValidationError


def test_schema_contract():
    with pytest.raises(ValidationError):
        LessonRequest(target_bai=15)
    with pytest.raises(ValidationError):
        LessonRequest(target_bai=20, scope_mode="60m")
    s = AgentState(request=LessonRequest(target_bai=20))
    assert s.iteration == 0 and s.draft_plan is None
    assert set(LessonPlan5512.model_fields) == {"knowledge_goals", "general_competencies", "cs_competencies", "qualities",
                                                "teaching_materials", "activities", "worksheets"}


@pytest.mark.parametrize("mode,target", [("45m_theory", 45), ("45m_practice", 45), ("90m_full", 90)])
@pytest.mark.parametrize("ratios", [(0.3, 0.5, 0.2), (0.5, 0.4, 0.1), (0.15, 0.45, 0.4)])
def test_minutes_always_sum_to_target(mode, target, ratios):
    req = LessonRequest(target_bai=20, scope_mode=mode, target_minutes=target, basic_ratio=ratios[0], standard_ratio=ratios[1], advanced_ratio=ratios[2])
    m = allocate_minutes(req)
    assert sum(m) == target and len(m) == 4 and min(m) >= 5


def test_profile_shifts_time_by_class():
    weak = allocate_minutes(LessonRequest(target_bai=20, basic_ratio=0.5, standard_ratio=0.4, advanced_ratio=0.1))
    strong = allocate_minutes(LessonRequest(target_bai=20, basic_ratio=0.15, standard_ratio=0.45, advanced_ratio=0.4))
    assert weak[1] > strong[1] and weak[3] < strong[3]
    p = build_profile(LessonRequest(target_bai=20, lab_constraints="Phòng máy 2 HS/1 máy"))
    assert [t["tier"] for t in p["tiers"]] == ["Cơ bản", "Đạt chuẩn", "Nâng cao"] and p["lab_notes"]
    assert "bloom_matrix_json" in ClassProfiler()({"request": LessonRequest(target_bai=20)})


def test_outline_llm_bad_minutes_falls_back():
    req = LessonRequest(target_bai=21, topic_name="Câu lệnh lặp while")
    titles = [
        "Khởi động: A",
        "Hình thành kiến thức: B",
        "Luyện tập: C",
        "Vận dụng: D",
    ]
    goals = [
        "Cơ bản (Nhớ/Hiểu): x",
        "Đạt chuẩn (Vận dụng): y",
        "Nâng cao (Phân tích/Sáng tạo): z",
    ]
    # LLM attempts to replace deterministic minutes with an invalid 40-minute split.
    bad = json.dumps({
        "activity_titles": titles,
        "activity_minutes": [10, 10, 10, 10],
        "worksheet_goals": goals,
    })
    o = OutlinePlanner(ScriptedLLM(bad)).plan(req)
    assert o.activity_titles == titles
    assert o.activity_minutes == [5, 20, 12, 8]  # giữ phân bổ tất định 45 phút
    assert OutlinePlanner(ScriptedLLM("không phải json")).plan(req).activity_titles[0].startswith("Khởi động")


def test_designer_llm_and_revision_mode():
    req = LessonRequest(
        target_bai=20, topic_name="Câu lệnh lặp for",
        scope_mode="45m_practice", bypass_hitl=True,
    )
    outline = LessonOutline(
        objective_summary="F10.B20.YC1: Hiểu cấu trúc lặp for; F10.B20.YC2: Viết chương trình sử dụng for.",
        activity_titles=["Khởi động", "Hình thành kiến thức", "Luyện tập", "Vận dụng"],
        activity_minutes=[5, 10, 20, 10],
        worksheet_goals=[
            "Cơ bản (Nhớ/Hiểu): đọc hiểu ví dụ",
            "Đạt chuẩn (Vận dụng): viết chương trình",
            "Nâng cao (Phân tích/Sáng tạo): phân tích trường hợp biên",
        ],
        is_approved=True,
    )
    chunks = [SourceCitation(
        doc_name="SGK fixture", bai_so=20, section_title="Mục kiểm thử",
        page_number=105, quoted_text="Nội dung fixture chính xác.",
    )]
    profile = build_profile(req)
    plan = DetailDesigner(None).offline_plan(req, outline, profile, chunks)

    wrong = plan.model_copy(deep=True)
    wrong.worksheets[0].solution_code = "print('wrong')"
    revision = json.dumps({
        "targets": ["worksheets.0.solution_code"],
        "instructions": "Sửa lời giải của phiếu Cơ bản; giữ nguyên đề và test cases.",
    })
    good_solution = "# reviewed correction\\n" + plan.worksheets[0].solution_code
    patch = json.dumps({"replacements": {"worksheets.0.solution_code": good_solution}})
    llm = ScriptedLLM(["rác", patch])
    d = DetailDesigner(llm)
    out = d.design(
        req, outline, profile, chunks,
        previous=wrong, revision=revision, iteration=1,
    )

    assert out.worksheets[0].solution_code == good_solution
    assert out.worksheets[0].test_cases == wrong.worksheets[0].test_cases
    assert [a.duration_minutes for a in out.activities] == [5, 10, 20, 10]
    assert len(llm.calls) == 2
    assert "REVISION:" in llm.calls[0][0]
    assert "worksheets.0.solution_code" in llm.calls[0][1]

    with pytest.raises(PedagogyValidationError):
        DetailDesigner(ScriptedLLM("rác")).design(
            req, outline, profile, chunks,
            previous=wrong, revision=revision, iteration=1,
        )


def test_bank_has_all_lessons():
    assert all(len(bank_worksheets(b)) == 3 for b in range(16, 30))

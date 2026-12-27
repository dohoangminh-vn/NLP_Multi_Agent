"""Tests for ClassroomPersonaSimulator, Critic Bloom gate, general mode, and Test-Oracle Cross-Check."""

from __future__ import annotations

from src.agents.classroom_simulator import ClassroomPersonaSimulator
from src.agents.critic import CriticAgent, CriticConfig
from src.agents.detail_designer import DetailDesigner
from src.agents.outline_planner import OutlinePlanner
from src.agents.profiler import build_profile
from src.schemas import LessonRequest, TestCase, WorksheetItem


def test_offline_simulator_returns_three_personas():
    req = LessonRequest(target_bai=20, topic_name="Câu lệnh lặp for")
    profile = build_profile(req)
    outline = OutlinePlanner(None).plan(req, profile, [])
    plan = DetailDesigner(None).offline_plan(req, outline, profile, [])
    fb = ClassroomPersonaSimulator(None).simulate(req, plan)
    assert [p.tier for p in fb] == ["Cơ bản", "Đạt chuẩn", "Nâng cao"]


def test_simulator_flags_missing_starter_code_and_missing_edge_case():
    req = LessonRequest(target_bai=20, topic_name="Câu lệnh lặp for")
    profile = build_profile(req)
    outline = OutlinePlanner(None).plan(req, profile, [])
    plan = DetailDesigner(None).offline_plan(req, outline, profile, [])
    plan.worksheets[0].starter_code = ""
    plan.worksheets[2].test_cases = [TestCase(stdin_data="3\n", expected_stdout="6", is_edge_case=False)]
    fb = ClassroomPersonaSimulator(None).simulate(req, plan)
    assert fb[0].perceived_difficulty == "too_hard"
    assert any("starter_code" in b for b in fb[0].bottlenecks)
    assert any("biên" in b for b in fb[2].bottlenecks)


def test_critic_test_oracle_cross_check_warning():
    """Reproduces the Bai 25 LLM wrong-hand-counted expected_stdout failure mode."""
    req = LessonRequest(target_bai=25, topic_name="Một số lệnh làm việc với xâu kí tự")
    profile = build_profile(req)
    outline = OutlinePlanner(None).plan(req, profile, [])
    plan = DetailDesigner(None).offline_plan(req, outline, profile, [])
    # Inject a valid program with a WRONG expected_stdout oracle
    plan.worksheets[2] = WorksheetItem(
        tier="Nâng cao",
        bloom_level="Phân tích",
        prompt_text="Phân tích số lần xuất hiện của xâu con.",
        starter_code="s = input()\n",
        solution_code="s = input()\nprint(len(s))\n",
        test_cases=[TestCase(stdin_data="abc\n", expected_stdout="99", is_edge_case=True)],
        rubric=["Đúng kết quả"],
        points=3.0,
    )
    res = CriticAgent(None, CriticConfig(use_llm=False)).review(req, plan, [])
    assert not res.report.is_passed
    assert res.report.oracle_warnings
    assert "actual='3'" in res.report.oracle_warnings[0]
    assert "TEST ORACLE" in res.report.revision_instructions


def test_critic_general_mode_bypasses_ast_and_sandbox():
    req = LessonRequest(target_bai=1, topic_name="Thông tin và xử lí thông tin", lesson_mode="general")
    profile = build_profile(req)
    outline = OutlinePlanner(None).plan(req, profile, [])
    plan = DetailDesigner(None).offline_plan(req, outline, profile, [])
    res = CriticAgent(None, CriticConfig(use_llm=False)).review(req, plan, [])
    assert res.report.is_passed, res.gate_failures
    assert res.report.ast_violations == []
    assert res.report.sandbox_failures == []
    assert res.report.bloom_metrics is not None

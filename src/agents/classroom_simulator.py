"""Classroom Persona Simulator – mô phỏng 3 Student Personas để phản biện độ vừa sức & phân hóa.

Lấy cảm hứng từ hướng Classroom Simulation trong arXiv:2503.11733v2 (§3.1, EMNLP 2025 Findings):
- Chế độ Online: 1 lời gọi LLM có cấu trúc mô phỏng 3 học sinh (Cơ bản / Đạt chuẩn / Nâng cao).
- Chế độ Offline: phân tích sư phạm deterministic (rule-based) (độ rõ ràng đề bài, gợi ý scaffolding, code mẫu, trường hợp biên).
"""

from __future__ import annotations

import json
from typing import Literal, Optional

from src.schemas import LessonPlan5512, LessonRequest, PersonaFeedback
from src.tools.ast_guard import _get, canonical_tier
from src.tools.bloom_metrics import bloom_index, parse_bloom_labels
from src.utils.llm import LLMClient, extract_json

SIMULATOR_SYSTEM = (
    "Bạn đóng vai 3 học sinh lớp 10 có năng lực khác nhau (Cơ bản, Đạt chuẩn, Nâng cao) "
    "để rà soát bản nháp kế hoạch bài dạy và phiếu học tập. Chỉ trả về MỘT object JSON hợp lệ."
)


def _offline_simulate(request: LessonRequest, plan: LessonPlan5512) -> list[PersonaFeedback]:
    by_tier = {}
    for ws in plan.worksheets:
        t = canonical_tier(ws.tier or "")
        if t:
            by_tier[t] = ws

    feedback: list[PersonaFeedback] = []
    # 1. HS Cơ bản
    ws_basic = by_tier.get("co ban")
    b_bottlenecks: list[str] = []
    b_diff: Literal["too_easy", "appropriate", "too_hard"] = "appropriate"
    if ws_basic is None:
        b_bottlenecks.append("Thiếu phiếu học tập mức Cơ bản.")
        b_diff = "too_hard"
    else:
        parsed = parse_bloom_labels(ws_basic.bloom_level)
        max_b = max((bloom_index(x) for x in parsed), default=0)
        if max_b >= 3:
            b_bottlenecks.append(f"Mức Bloom '{ws_basic.bloom_level}' quá cao so với học sinh Cơ bản.")
            b_diff = "too_hard"
        if request.lesson_mode == "programming" and not (ws_basic.starter_code or "").strip():
            b_bottlenecks.append("Thiếu khung code mẫu (starter_code) cho nhóm cần hỗ trợ.")
            b_diff = "too_hard"
        if len(ws_basic.prompt_text or "") > 520 and not ws_basic.hints:
            b_bottlenecks.append("Đề bài hơi dài nhưng chưa có gợi ý từng bước.")
    feedback.append(
        PersonaFeedback(
            tier="Cơ bản",
            persona_summary="HS nắm kiến thức chậm, cần ví dụ minh họa và bước dẫn rõ ràng.",
            perceived_difficulty=b_diff,
            bottlenecks=b_bottlenecks,
            suggested_scaffolding=(
                "Bổ sung bảng trace (chạy tay), gợi ý 1–2 dòng code mẫu và tách nhỏ câu hỏi."
                if b_bottlenecks
                else "Cấu trúc có điểm tựa tốt, phù hợp để HS tự tin hoàn thành."
            ),
        )
    )

    # 2. HS Đạt chuẩn
    ws_std = by_tier.get("dat chuan")
    s_bottlenecks: list[str] = []
    s_diff: Literal["too_easy", "appropriate", "too_hard"] = "appropriate"
    if ws_std is None:
        s_bottlenecks.append("Thiếu phiếu học tập mức Đạt chuẩn.")
        s_diff = "too_hard"
    else:
        if request.lesson_mode == "programming" and len(ws_std.test_cases) < 2:
            s_bottlenecks.append("Ít ví dụ kiểm thử input/output nên HS khó tự kiểm tra bài làm.")
        if not ws_std.rubric:
            s_bottlenecks.append("Chưa có tiêu chí đánh giá (rubric) rõ ràng để HS tự đối chiếu.")
    feedback.append(
        PersonaFeedback(
            tier="Đạt chuẩn",
            persona_summary="HS trung bình–khá, có thể tự giải bài chuẩn khi rõ yêu cầu đầu vào/đầu ra.",
            perceived_difficulty=s_diff,
            bottlenecks=s_bottlenecks,
            suggested_scaffolding=(
                "Thêm 1 ví dụ minh họa input/output và tiêu chí chấm ngắn gọn."
                if s_bottlenecks
                else "Độ khó vừa sức với yêu cầu chuẩn của bài học."
            ),
        )
    )

    # 3. HS Nâng cao
    ws_adv = by_tier.get("nang cao")
    a_bottlenecks: list[str] = []
    a_diff: Literal["too_easy", "appropriate", "too_hard"] = "appropriate"
    if ws_adv is None:
        a_bottlenecks.append("Thiếu phiếu học tập mức Nâng cao.")
        a_diff = "too_easy"
    else:
        parsed = parse_bloom_labels(ws_adv.bloom_level)
        max_a = max((bloom_index(x) for x in parsed), default=0)
        if max_a < 3:
            a_bottlenecks.append(
                f"Mức Bloom '{ws_adv.bloom_level}' chưa tạo đủ thử thách Phân tích/Đánh giá/Sáng tạo."
            )
            a_diff = "too_easy"
        if request.lesson_mode == "programming" and not any(tc.is_edge_case for tc in ws_adv.test_cases):
            a_bottlenecks.append("Chưa có trường hợp biên (edge case) để thử thách tư duy kiểm thử.")
    feedback.append(
        PersonaFeedback(
            tier="Nâng cao",
            persona_summary="HS khá giỏi, hoàn thành nhanh bài chuẩn và cần tình huống biên/cải tiến thuật toán.",
            perceived_difficulty=a_diff,
            bottlenecks=a_bottlenecks,
            suggested_scaffolding=(
                "Thêm yêu cầu phân tích trường hợp biên, tối ưu thuật toán hoặc tự thiết kế bộ test."
                if a_bottlenecks
                else "Có chiều sâu phân hóa tốt, đủ thử thách cho nhóm hoàn thành sớm."
            ),
        )
    )
    return feedback


class ClassroomPersonaSimulator:
    """Node LangGraph mô phỏng phản hồi 3 Student Personas sau bước thiết kế chi tiết."""

    def __init__(self, llm: Optional[LLMClient] = None):
        self.llm = llm

    def simulate(self, request: LessonRequest, plan: LessonPlan5512) -> list[PersonaFeedback]:
        if not request.enable_simulation:
            return []
        baseline = _offline_simulate(request, plan)
        if self.llm is None:
            return baseline

        ws_brief = [
            {
                "tier": ws.tier,
                "bloom_level": ws.bloom_level,
                "prompt_text": ws.prompt_text[:350],
                "has_starter": bool((ws.starter_code or "").strip()),
                "n_tests": len(ws.test_cases),
                "has_edge_case": any(tc.is_edge_case for tc in ws.test_cases),
                "has_rubric": bool(ws.rubric),
            }
            for ws in plan.worksheets
        ]
        act_brief = [
            {
                "name": a.activity_name,
                "minutes": a.duration_minutes,
                "bloom_levels": a.bloom_levels,
                "goal": a.goal[:180],
                "differentiation_notes": a.differentiation_notes[:180],
            }
            for a in plan.activities
        ]
        prompt = (
            f"Bài {request.target_bai} – {request.topic_name} ({request.target_minutes}p, "
            f"tỉ lệ lớp Cơ bản/Đạt chuẩn/Nâng cao = {request.basic_ratio:.0%}/{request.standard_ratio:.0%}/{request.advanced_ratio:.0%}, "
            f"chế độ = {request.lesson_mode}).\n"
            f"Các hoạt động: {json.dumps(act_brief, ensure_ascii=False)}\n"
            f"3 Phiếu học tập: {json.dumps(ws_brief, ensure_ascii=False)}\n"
            "Hãy trả JSON đúng schema:\n"
            '{"personas": [{"tier": "Cơ bản|Đạt chuẩn|Nâng cao", "persona_summary": str, '
            '"perceived_difficulty": "too_easy|appropriate|too_hard", "bottlenecks": [str], "suggested_scaffolding": str}]}'
        )
        try:
            data = extract_json(self.llm.complete(SIMULATOR_SYSTEM, prompt).text) or {}
            items = [PersonaFeedback.model_validate(x) for x in (data.get("personas") or [])[:3]]
            return items if len(items) == 3 else baseline
        except Exception:
            return baseline

    def __call__(self, state) -> dict:
        req = _get(state, "request")
        req = LessonRequest.model_validate(req) if isinstance(req, dict) else req
        plan = _get(state, "draft_plan")
        if plan is None:
            return {"persona_feedback": []}
        plan = LessonPlan5512.model_validate(plan) if isinstance(plan, dict) else plan
        return {"persona_feedback": self.simulate(req, plan)}


__all__ = ["ClassroomPersonaSimulator"]

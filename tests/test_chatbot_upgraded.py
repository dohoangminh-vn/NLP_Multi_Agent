"""Kiểm thử toàn bộ năng lực nâng cấp của Chatbot Giảng viên (6 intent, AST+Sandbox bài tập, SQLite threads, Gợi ý Q&A)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.agents.chatbot import LessonChatbot, classify_intent_rules, parse_slash_command
from src.classroom.store import ClassroomStore
from src.schemas import LessonPlan5512, LessonRequest, TestCase, WorksheetItem
from src.utils.llm import LLMResponse, ScriptedLLM

MOCKS = Path(__file__).parent / "mocks"


class DummyHit:
    def __init__(self, bai_so: int, text: str, page: int = 105):
        self.bai_so = bai_so
        self.text = text
        self.page = page

    def to_citation(self):
        return {
            "doc_name": "SGK Tin học 10 KNTT",
            "bai_so": self.bai_so,
            "section_title": f"Mục Bài {self.bai_so}",
            "page_number": self.page,
            "quoted_text": self.text,
        }


class DummySearcher:
    def search(self, query: str, max_bai: int, k: int = 5):
        pool = [
            DummyHit(20, "Câu lệnh lặp for kết hợp hàm range(n) tạo dãy 0..n-1.", 105),
            DummyHit(21, "Câu lệnh lặp while lặp khi điều kiện còn đúng.", 108),
            DummyHit(22, "Kiểu dữ liệu danh sách list dùng dấu ngoặc vuông.", 111),
        ]
        return [h for h in pool if h.bai_so <= max_bai][:k]


def _sample_plan() -> LessonPlan5512:
    return LessonPlan5512.model_validate(json.loads((MOCKS / "plan_bai20_clean.json").read_text(encoding="utf-8")))


def _sample_req() -> LessonRequest:
    return LessonRequest.model_validate(json.loads((MOCKS / "request_bai20.json").read_text(encoding="utf-8")))


def test_slash_commands_and_intent_rules():
    assert parse_slash_command("/sinhbaitap 2 bài mức nâng cao") == ("generate_coding", "2 bài mức nâng cao")
    assert parse_slash_command("/tracnghiem 4 câu") == ("generate_quiz", "4 câu")
    assert parse_slash_command("/phantichlop lớp 10A1") == ("classroom_analytics", "lớp 10A1")
    assert parse_slash_command("/giaithich giáo án này") == ("plan_qa", "giáo án này")
    assert parse_slash_command("/suagiaoan tăng Luyện tập lên 25 phút") == ("edit", "tăng Luyện tập lên 25 phút")

    assert classify_intent_rules("Tạo 2 bài tập lập trình vòng lặp for") == "generate_coding"
    assert classify_intent_rules("Sinh 5 câu hỏi trắc nghiệm Bài 20") == "generate_quiz"
    assert classify_intent_rules("Phân tích lỗi sai phổ biến của lớp", has_assignment=True) == "classroom_analytics"
    assert classify_intent_rules("Nhận xét giáo án này có điểm yếu gì?", has_plan=True) == "plan_qa"

    # Giao tiếp tự nhiên / hỏi khả năng của chatbot
    assert classify_intent_rules("m có thể làm những gì") == "general"
    assert classify_intent_rules("chào bạn") == "general"
    assert classify_intent_rules("cảm ơn bạn nhé") == "general"
    assert classify_intent_rules("bạn là ai?") == "general"
    # Không bắt nhầm câu hỏi chuyên môn Python
    assert classify_intent_rules("hàm range có thể làm gì?") == "qa"


def test_general_chat_natural_no_rag_citations():
    bot_off = LessonChatbot(llm=None, searcher=DummySearcher())
    r_off = bot_off.respond("m có thể làm những gì", 20)
    assert r_off.intent == "general" and r_off.ok and r_off.citations == []
    assert "/sinhbaitap" in r_off.answer and "Bài 20" in r_off.answer

    llm = ScriptedLLM("Chào bạn! Mình có thể hỗ trợ hỏi đáp SGK, sinh bài tập Python và phân tích bài nộp của lớp.")
    bot_llm = LessonChatbot(llm=llm, searcher=DummySearcher())
    r_llm = bot_llm.respond("m có thể làm những gì", 20)
    assert r_llm.intent == "general" and r_llm.ok and r_llm.citations == []
    assert "sinh bài tập" in r_llm.answer
    assert "6 NĂNG LỰC THỰC TẾ" in llm.calls[0][1]


def test_scope_all_toggle_in_qa():
    bot = LessonChatbot(llm=None, searcher=DummySearcher())
    strict_reply = bot.answer_question("so sánh for và while", target_bai=20, scope_all=False)
    assert strict_reply.scope_bai == 20
    assert all(c["bai_so"] <= 20 for c in strict_reply.citations)

    wide_reply = bot.answer_question("so sánh for và while", target_bai=20, scope_all=True)
    assert wide_reply.scope_bai == 29
    assert any(c["bai_so"] == 21 for c in wide_reply.citations)


def test_explain_plan_offline_and_llm():
    plan = _sample_plan()
    req = _sample_req()
    bot_off = LessonChatbot(llm=None, searcher=DummySearcher())
    r_off = bot_off.respond("/giaithich Tóm tắt giáo án", 20, request=req, plan=plan)
    assert r_off.intent == "plan_qa" and r_off.ok and "Tóm tắt giáo án đang mở" in r_off.answer

    bot_llm = LessonChatbot(llm=ScriptedLLM("Giáo án phân hoá 3 phiếu hợp lý, tổng 45 phút."), searcher=DummySearcher())
    r_llm = bot_llm.respond("/giaithich Nhận xét giáo án này", 20, request=req, plan=plan)
    assert r_llm.intent == "plan_qa" and "45 phút" in r_llm.answer


def test_generate_coding_offline_and_llm_self_repair():
    # Offline trích bài từ worksheet_bank.json và chạy kiểm định thật AST + Batch Sandbox
    bot_off = LessonChatbot(llm=None, searcher=DummySearcher())
    r_off = bot_off.respond("/sinhbaitap Tạo bài tập Bài 20", 20)
    assert r_off.intent == "generate_coding" and r_off.ok and len(r_off.generated_worksheets) >= 1
    assert all(w["ast_pass"] and w["sandbox_pass"] for w in r_off.generated_worksheets)

    # LLM lượt 1 dùng sum() vượt phạm vi Bài 20 → lượt 2 tự sửa về vòng lặp for chuẩn Bài 20
    bad_json = json.dumps(
        {
            "intro": "Bài tập tính tổng",
            "worksheets": [
                {
                    "tier": "Đạt chuẩn",
                    "bloom_level": "Vận dụng",
                    "prompt_text": "Nhập n, in tổng 1..n",
                    "starter_code": "n = int(input())\n",
                    "solution_code": "n = int(input())\nprint(sum(range(1, n + 1)))\n",
                    "test_cases": [
                        {"stdin_data": "5", "expected_stdout": "15", "is_edge_case": False},
                        {"stdin_data": "1", "expected_stdout": "1", "is_edge_case": True},
                    ],
                }
            ],
        },
        ensure_ascii=False,
    )
    good_json = json.dumps(
        {
            "intro": "Bài tập tính tổng (đã sửa đúng phạm vi Bài 20)",
            "worksheets": [
                {
                    "tier": "Đạt chuẩn",
                    "bloom_level": "Vận dụng",
                    "prompt_text": "Nhập n, in tổng 1..n",
                    "starter_code": "n = int(input())\n",
                    "solution_code": "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
                    "test_cases": [
                        {"stdin_data": "5", "expected_stdout": "15", "is_edge_case": False},
                        {"stdin_data": "1", "expected_stdout": "1", "is_edge_case": True},
                    ],
                }
            ],
        },
        ensure_ascii=False,
    )

    class TwoStepLLM:
        model_name = "fake-two-step"

        def __init__(self):
            self.n = 0

        def complete(self, system, user):
            out = bad_json if self.n == 0 else good_json
            self.n += 1
            return LLMResponse(out, 10, 10)

    bot_llm = LessonChatbot(llm=TwoStepLLM(), searcher=DummySearcher())
    r_llm = bot_llm.respond("/sinhbaitap Tạo 1 bài tính tổng", 20)
    assert r_llm.intent == "generate_coding" and r_llm.ok
    assert "tự sửa lỗi 1 vòng" in r_llm.answer
    assert r_llm.generated_worksheets[0]["ast_pass"] and r_llm.generated_worksheets[0]["sandbox_pass"]


def test_generate_quiz_llm():
    quiz_json = json.dumps(
        {
            "title": "Kiểm tra nhanh Bài 20",
            "intro": "4 câu hỏi trắc nghiệm về vòng lặp for.",
            "questions": [
                {
                    "kind": "mcq",
                    "bloom_level": "Nhớ/Hiểu",
                    "question": "`range(4)` sinh dãy số nào?",
                    "options": ["A. 0, 1, 2, 3", "B. 1, 2, 3, 4", "C. 0, 1, 2, 3, 4", "D. 1, 2, 3"],
                    "answer": "A",
                    "explanation": "range(n) tạo dãy từ 0 đến n-1.",
                }
            ],
        },
        ensure_ascii=False,
    )
    bot = LessonChatbot(llm=ScriptedLLM(quiz_json), searcher=DummySearcher())
    r = bot.respond("/tracnghiem 1 câu về range", 20)
    assert r.intent == "generate_quiz" and r.ok
    assert r.generated_quiz and len(r.generated_quiz["questions"]) == 1
    assert r.generated_quiz["questions"][0]["answer"] == "A"


def test_classroom_analytics_chat_threads_and_suggest_reply(tmp_path):
    store = ClassroomStore(db_path=tmp_path / "chat_and_cls.sqlite")

    # 1. Tạo đợt bài tập, bài nộp lỗi & thắc mắc sinh viên
    ws = WorksheetItem(
        tier="Cơ bản",
        bloom_level="Nhớ/Hiểu",
        prompt_text="Nhập n, in tổng từ 1 đến n.",
        starter_code="n = int(input())\n",
        solution_code="n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
        test_cases=[TestCase(stdin_data="5", expected_stdout="15")],
    )
    a = store.create_assignment(target_bai=20, worksheets=[ws], title="Bài 20 – 10A1", class_name="10A1")
    store.record_submission(
        assignment_id=a["id"],
        student_name="Trần Minh Quân",
        student_code="SV007",
        worksheet_index=0,
        tier="Cơ bản",
        code="n = int(input())\nprint(sum(range(1, n + 1)))",
        auto_score=8.0,
        passed_count=1,
        total_count=1,
        verdict="SCOPE_VIOLATION",
        ast_pass=False,
        ast_messages=["Dùng sum() vượt phạm vi Bài 20"],
        ast_warnings=[],
        cases=[{"index": 0, "passed": True, "status": "PASS"}],
        duration_ms=40,
    )
    q = store.create_question(
        assignment_id=a["id"],
        student_name="Trần Minh Quân",
        student_code="SV007",
        worksheet_index=0,
        tier="Cơ bản",
        question_text="Em dùng sum() bị báo vượt phạm vi, sửa sao ạ?",
        code_snapshot="n = int(input())\nprint(sum(range(1, n + 1)))",
    )

    # 2. Phân tích lớp đích danh SV007
    snap = store.build_analytics_snapshot(a["id"], focus_student_query="Nhận xét bài làm của SV007")
    assert snap is not None and snap["focus_student"]["student_code"] == "SV007"

    bot_off = LessonChatbot(llm=None, searcher=DummySearcher())
    r_ana = bot_off.respond("/phantichlop Nhận xét bài làm của SV007", 20, analytics_snapshot=snap)
    assert r_ana.intent == "classroom_analytics" and r_ana.ok and "SV007" in r_ana.answer

    # 3. Gợi ý trả lời thắc mắc qua API router ở cả 2 chế độ socratic & detailed
    fastapi = pytest.importorskip("fastapi")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.api.classroom_routes import build_classroom_router

    bot_llm = LessonChatbot(llm=ScriptedLLM("Chào em Quân, em hãy thử dùng vòng lặp for để cộng dồn vào biến s nhé."), searcher=DummySearcher())
    router, _, _ = build_classroom_router(store=store, chatbot=bot_llm)
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    s_soc = client.post(f"/api/questions/{q['id']}/suggest-reply", json={"style": "socratic"}).json()
    assert "vòng lặp for" in s_soc["suggested_reply"]
    assert s_soc["style"] == "socratic" and len(s_soc["ast_notes"]) >= 1

    s_det = client.post(f"/api/questions/{q['id']}/suggest-reply", json={"style": "detailed"}).json()
    assert s_det["style"] == "detailed"

    # 4. Lưu / tải / xoá nhiều đoạn hội thoại SQLite
    t1 = store.create_chat_thread(title="Hội thoại mới", target_bai=20, assignment_id=a["id"])
    store.append_chat_message(t1["id"], role="user", content="/phantichlop SV007", intent="classroom_analytics", update_title_if_default=True)
    store.append_chat_message(t1["id"], role="assistant", content="Phân tích xong", intent="classroom_analytics", payload={"ok": True})
    loaded = store.get_chat_thread(t1["id"], include_messages=True)
    assert loaded["title"] == "/phantichlop SV007" and len(loaded["messages"]) == 2
    assert len(store.list_chat_threads()) == 1
    assert store.delete_chat_thread(t1["id"]) is True
    assert store.list_chat_threads() == []

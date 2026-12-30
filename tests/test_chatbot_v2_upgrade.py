"""Kiểm thử toàn diện Chatbot v2: PDF RAG, /tomtat, /tracnghiem từ PDF, /giaithich Bloom+Personas, /datlich HITL, SSE stream & PATCH thread."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from src.agents.chatbot import (
    LessonChatbot,
    _parse_schedule_deterministic,
    classify_intent_rules,
)
from src.schemas import (
    Activity5512,
    BloomMetrics,
    CriticReport,
    LessonPlan5512,
    LessonRequest,
    PersonaFeedback,
)
from src.rag.pdf_service import PDFDocumentService
from src.utils.llm import LLMResponse


class _StreamingMockLLM:
    """Mock LLM hỗ trợ cả complete() lẫn stream() để kiểm thử SSE từng token."""

    def __init__(self, reply_text: str):
        self.reply_text = reply_text
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> LLMResponse:
        self.calls.append((system, user))
        return LLMResponse(text=self.reply_text)

    def stream(self, system: str, user: str) -> Iterator[str]:
        self.calls.append((system, user))
        step = max(1, len(self.reply_text) // 4)
        for i in range(0, len(self.reply_text), step):
            yield self.reply_text[i : i + step]


def _seed_fake_material(pdf_svc: PDFDocumentService, mat_id: str, *, owner_teacher_id=None) -> str:
    """Tạo nhanh một tài liệu PDF đã chuẩn hoá sẵn trên đĩa tạm cho test."""
    pdf_svc._ensure_dirs()
    meta = {
        "material_id": mat_id,
        "id": mat_id,
        "title": "Tiền xử lý dữ liệu và Chuẩn hóa",
        "filename": "data-preprocessing-vi.pdf",
        "category": "Tài liệu giáo viên",
        "lesson_mode": "general",
        "owner_teacher_id": owner_teacher_id,
        "page_count": 6,
        "text_chunks_count": 4,
        "figures_count": 0,
        "tables_count": 0,
        "created_at": "2026-12-29T10:00:00Z",
        "source_type": "upload",
    }
    chunks = [
        {
            "chunk_id": f"{mat_id}_p1_t1",
            "doc_name": "Tiền xử lý dữ liệu và Chuẩn hóa",
            "page_number": 1,
            "section_title": "1. Tổng quan tiền xử lý dữ liệu",
            "bai_so": 0,
            "content": "Tiền xử lý dữ liệu gồm làm sạch dữ liệu, xử lý giá trị thiếu, loại bỏ nhiễu và chuẩn hoá thang đo.",
            "modality": "text",
        },
        {
            "chunk_id": f"{mat_id}_p2_t2",
            "doc_name": "Tiền xử lý dữ liệu và Chuẩn hóa",
            "page_number": 2,
            "section_title": "2. Chuẩn hoá Min-Max và Z-Score",
            "bai_so": 0,
            "content": "Chuẩn hoá Min-Max đưa giá trị về đoạn [0, 1] theo công thức (x - min) / (max - min). Z-Score chuẩn hoá theo trung bình và độ lệch chuẩn.",
            "modality": "text",
        },
        {
            "chunk_id": f"{mat_id}_p4_t3",
            "doc_name": "Tiền xử lý dữ liệu và Chuẩn hóa",
            "page_number": 4,
            "section_title": "3. Tổng hợp dữ liệu (Data Aggregation)",
            "bai_so": 0,
            "content": "Tổng hợp dữ liệu áp dụng các phép toán tóm tắt theo phân cấp thời gian: năm > quý > tháng > tuần > ngày > giờ.",
            "modality": "text",
        },
        {
            "chunk_id": f"{mat_id}_p6_t4",
            "doc_name": "Tiền xử lý dữ liệu và Chuẩn hóa",
            "page_number": 6,
            "section_title": "4. Giảm chiều dữ liệu PCA",
            "bai_so": 0,
            "content": "Phân tích thành phần chính (PCA) giúp giảm số chiều thuộc tính trong khi giữ lại phần lớn phương sai dữ liệu.",
            "modality": "text",
        },
    ]
    reg = pdf_svc._read_registry()
    reg.append(meta)
    pdf_svc._write_registry(reg)
    jsonl_body = "\n".join(json.dumps(c, ensure_ascii=False) for c in chunks) + "\n"
    (pdf_svc.chunks_dir / f"{mat_id}.jsonl").write_text(jsonl_body, encoding="utf-8")
    return mat_id


def test_pdf_service_search_and_overview(tmp_path: Path):
    svc = PDFDocumentService(base_dir=tmp_path / "uploads")
    mat_id = _seed_fake_material(svc, "mat_abc123", owner_teacher_id=7)

    # Tìm kiếm theo cụm từ tiếng Việt + kiểm tra teacher isolation
    hits = svc.search_custom_materials(
        [mat_id],
        "Chuẩn hoá Min-Max công thức là gì?",
        top_k=2,
        teacher_id=7,
        include_neighbors=True,
    )
    assert hits, "Phải tìm thấy đoạn trích khớp Min-Max"
    assert hits[0].page_number == 2
    assert "Min-Max" in hits[0].quoted_text

    # Sai teacher_id không đọc được tài liệu của giảng viên khác
    assert svc.search_custom_materials([mat_id], "Min-Max", top_k=2, teacher_id=999) == []

    # Overview cho /tomtat trả về metadata + danh sách mục + các đoạn rải đều
    ov_meta, ov_chunks = svc.get_materials_overview([mat_id], max_chunks=3, teacher_id=7)
    assert len(ov_meta) == 1
    assert len(ov_meta[0]["sections"]) == 4
    assert len(ov_chunks) == 3
    assert ov_chunks[0].page_number == 1
    assert ov_chunks[-1].page_number == 6


def test_intent_rules_v2():
    assert classify_intent_rules("/tomtat toàn bộ tài liệu", has_plan=False, has_pdf=True) == "summarize_pdf"
    assert classify_intent_rules("Hãy tóm tắt tài liệu PDF này giúp tôi", has_plan=False, has_pdf=True) == "summarize_pdf"
    assert classify_intent_rules("/datlich Sáng thứ 5 dạy Bài 20 lớp 10A1", has_plan=False) == "schedule_event"
    assert classify_intent_rules("Nhắc tôi lịch kiểm tra lớp 10A1 sáng mai 8h", has_plan=False) == "schedule_event"
    assert classify_intent_rules("Tạo 4 câu trắc nghiệm từ tài liệu này", has_plan=False, has_pdf=True) == "generate_quiz"


def test_chatbot_pdf_qa_and_summarize_stream(tmp_path: Path):
    svc = PDFDocumentService(base_dir=tmp_path / "uploads")
    mat_id = _seed_fake_material(svc, "mat_de0001")

    llm = _StreamingMockLLM("Chuẩn hoá Min-Max đưa giá trị về đoạn [0, 1] theo công thức (x - min) / (max - min) [1].")
    bot = LessonChatbot(llm=llm)

    events = list(
        bot.respond_stream(
            "Chuẩn hoá Min-Max trong tài liệu là gì?",
            target_bai=0,
            material_ids=[mat_id],
            source_mode="pdf_only",
            pdf_service=svc,
            stream_tokens=True,
        )
    )
    ev_names = [e[0] for e in events]
    assert ev_names[0] == "meta"
    assert ev_names.count("delta") >= 2
    assert ev_names[-1] == "final"

    final_reply = events[-1][1]
    assert final_reply.intent == "qa"
    assert final_reply.source_mode == "pdf_only"
    assert final_reply.material_ids == [mat_id]
    assert final_reply.citations and final_reply.citations[0]["bai_so"] == 0
    assert "Min-Max" in final_reply.answer

    # Kiểm tra /tomtat
    sum_llm = _StreamingMockLLM("### Tóm tắt tài liệu\n1. Tiền xử lý dữ liệu [1]\n2. Chuẩn hoá Min-Max [2]")
    sum_bot = LessonChatbot(llm=sum_llm)
    sum_reply = sum_bot.respond(
        "/tomtat Tóm tắt các ý chính",
        target_bai=0,
        material_ids=[mat_id],
        source_mode="pdf_only",
        pdf_service=svc,
    )
    assert sum_reply.intent == "summarize_pdf"
    assert sum_reply.ok is True
    assert len(sum_reply.citations) >= 2


def test_chatbot_quiz_from_pdf(tmp_path: Path):
    svc = PDFDocumentService(base_dir=tmp_path / "uploads")
    mat_id = _seed_fake_material(svc, "mat_a10001")

    quiz_json = json.dumps(
        {
            "title": "Kiểm tra nhanh Tiền xử lý dữ liệu",
            "questions": [
                {
                    "type": "mcq",
                    "bloom": "Nhớ",
                    "question": "Chuẩn hoá Min-Max đưa dữ liệu về khoảng nào?",
                    "options": ["A. [-1, 1]", "B. [0, 1]", "C. [0, 100]", "D. (-∞, +∞)"],
                    "answer": "B",
                    "explanation": "Theo tài liệu trang 2, Min-Max đưa giá trị về [0, 1].",
                }
            ],
        },
        ensure_ascii=False,
    )
    bot = LessonChatbot(llm=_StreamingMockLLM(quiz_json))
    rep = bot.respond(
        "/tracnghiem Tạo 1 câu trắc nghiệm về Min-Max",
        target_bai=0,
        material_ids=[mat_id],
        source_mode="pdf_only",
        pdf_service=svc,
    )
    assert rep.intent == "generate_quiz"
    assert rep.ok is True
    assert rep.generated_quiz is not None
    assert len(rep.generated_quiz["questions"]) == 1
    assert rep.citations and rep.citations[0]["bai_so"] == 0


def test_chatbot_explain_pdf_plan_with_bloom_and_personas():
    req = LessonRequest(
        lesson_mode="general",
        target_bai=0,
        topic_name="Tiền xử lý dữ liệu",
        scope_mode="45m_theory",
        target_minutes=45,
        custom_material_ids=["mat_demo01"],
    )
    plan = LessonPlan5512(
        knowledge_goals="Hiểu quy trình làm sạch và chuẩn hoá dữ liệu.",
        general_competencies="Tự chủ và giải quyết vấn đề.",
        cs_competencies="Phân tích dữ liệu.",
        qualities="Cẩn thận, trung thực.",
        teaching_materials="Slide PDF và bảng tính mẫu.",
        activities=[
            Activity5512(
                activity_name="Khởi động",
                duration_minutes=10,
                goal="Nhận diện dữ liệu nhiễu",
                content="Quan sát bảng dữ liệu thiếu",
                expected_product="Phiếu quan sát",
                bloom_levels=["Nhớ", "Hiểu"],
            ),
            Activity5512(
                activity_name="Thực hành chuẩn hoá",
                duration_minutes=35,
                goal="Áp dụng Min-Max",
                content="Tính toán giá trị chuẩn hoá",
                expected_product="Bảng kết quả chuẩn hoá",
                bloom_levels=["Vận dụng", "Phân tích"],
            ),
        ],
        worksheets=[],
    )
    critic = CriticReport(
        is_passed=True,
        bloom_metrics=BloomMetrics(
            bloom_alignment=0.88,
            bloom_coverage=0.67,
            bloom_progression=0.92,
            bloom_verb_consistency=0.85,
            target_distribution={"Nhớ": 0.15, "Hiểu": 0.25, "Vận dụng": 0.35, "Phân tích": 0.15, "Đánh giá": 0.05, "Sáng tạo": 0.05},
            actual_distribution={"Nhớ": 0.2, "Hiểu": 0.25, "Vận dụng": 0.35, "Phân tích": 0.2, "Đánh giá": 0.0, "Sáng tạo": 0.0},
            issues=["Chưa có hoạt động ở bậc Đánh giá"],
        ),
        persona_feedback=[
            PersonaFeedback(
                tier="Cơ bản",
                persona_summary="Học sinh cần ví dụ trực quan",
                perceived_difficulty="too_hard",
                bottlenecks=["Chưa rõ công thức tính độ lệch chuẩn trong Z-Score"],
                suggested_scaffolding="Thêm 1 ví dụ minh hoạ tính tay Min-Max",
            )
        ],
    )

    llm = _StreamingMockLLM("Giáo án đạt Bloom Alignment 88% và cần bổ sung ví dụ cho nhóm Cơ bản.")
    bot = LessonChatbot(llm=llm)
    rep = bot.respond(
        "/giaithich Nhận xét thang Bloom và phản hồi 3 học sinh mô phỏng",
        target_bai=0,
        request=req,
        plan=plan,
        critic_report=critic,
    )
    assert rep.intent == "plan_qa"
    assert rep.ok is True
    # Đảm bảo prompt gửi tới LLM chứa số liệu Bloom & Persona
    assert llm.calls
    sent_user_prompt = llm.calls[-1][1]
    assert "88%" in sent_user_prompt
    assert "Nhóm Cơ bản" in sent_user_prompt
    assert "Min-Max" in sent_user_prompt


def test_schedule_event_parser_and_hitl_draft():
    # Thứ 2 ngày 2026-12-28 → Thứ 5 tuần này là 2026-12-31
    draft = _parse_schedule_deterministic(
        "Sáng thứ 5 tuần này lúc 7h30 dạy Bài 20 lớp 10A1 phòng máy 2",
        teacher_classes=[{"id": 12, "name": "10A1"}, {"id": 13, "name": "10A2"}],
        today=date(2026, 12, 28),
    )
    assert draft["event_date"] == "2026-12-31"
    assert draft["start_time"] == "07:30"
    assert draft["end_time"] == "08:15"
    assert draft["class_id"] == 12
    assert draft["class_name"] == "10A1"
    assert draft["target_bai"] == 20
    assert draft["event_type"] == "teaching"
    assert "Phong May 2" in draft["location"]

    bot = LessonChatbot(llm=None)
    rep = bot.respond(
        "/datlich Sáng mai 8h kiểm tra Bài 20 lớp 10A1",
        target_bai=20,
        teacher_classes=[{"id": 12, "name": "10A1"}],
    )
    assert rep.intent == "schedule_event"
    assert rep.schedule_draft is not None
    assert rep.schedule_draft["event_type"] == "exam"
    assert rep.schedule_draft["class_id"] == 12


def test_api_chat_patch_and_sse_stream(tmp_path: Path, monkeypatch):
    import src.api.main as api_main
    from src.classroom.store import ClassroomStore

    store = ClassroomStore(db_path=tmp_path / "test_chat_v2.db")
    pdf_svc = PDFDocumentService(base_dir=tmp_path / "uploads")
    mat_id = _seed_fake_material(pdf_svc, "mat_a20001")

    mock_llm = _StreamingMockLLM("Theo tài liệu đính kèm [1], chuẩn hoá Min-Max đưa dữ liệu về đoạn [0, 1].")
    bot = LessonChatbot(llm=mock_llm)

    monkeypatch.setattr(api_main, "CLASSROOM_STORE", store)
    monkeypatch.setattr(api_main, "PDF_SERVICE", pdf_svc)
    monkeypatch.setattr(api_main, "CHATBOT", bot)
    monkeypatch.setattr(api_main, "AUTH_REQUIRED", False)

    client = TestClient(api_main.app)

    # 1. Tạo thread kèm PDF & source_mode
    r_create = client.post(
        "/api/chat/threads",
        json={"title": "Hỏi đáp PDF", "target_bai": 0, "material_ids": [mat_id], "source_mode": "pdf_only"},
    )
    assert r_create.status_code == 200
    thread = r_create.json()
    tid = thread["id"]
    assert thread["material_ids"] == [mat_id]
    assert thread["source_mode"] == "pdf_only"

    # 2. PATCH đổi tên + đổi source_mode
    r_patch = client.patch(
        f"/api/chat/threads/{tid}",
        json={"title": "Ôn tập Tiền xử lý dữ liệu", "source_mode": "hybrid"},
    )
    assert r_patch.status_code == 200
    patched = r_patch.json()
    assert patched["title"] == "Ôn tập Tiền xử lý dữ liệu"
    assert patched["source_mode"] == "hybrid"

    # 3. POST /api/chat/stream trả về luồng SSE hoàn chỉnh
    r_stream = client.post(
        "/api/chat/stream",
        json={
            "message": "Chuẩn hoá Min-Max là gì?",
            "chat_thread_id": tid,
            "material_ids": [mat_id],
            "source_mode": "pdf_only",
        },
    )
    assert r_stream.status_code == 200
    assert "text/event-stream" in r_stream.headers["content-type"]
    body_text = r_stream.text
    assert "event: meta" in body_text
    assert "event: delta" in body_text
    assert "event: final" in body_text
    assert "event: done" in body_text

    # 4. Xác nhận tin nhắn đã được lưu vào SQLite
    r_get = client.get(f"/api/chat/threads/{tid}")
    assert r_get.status_code == 200
    msgs = r_get.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"
    assert msgs[1]["payload"]["source_mode"] == "pdf_only"

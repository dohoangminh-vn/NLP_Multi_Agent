"""Trợ lý chat: nhận ý định, hỏi đáp có trích dẫn (không lọt bài chưa học), sửa giáo án + kiểm định, API."""

import json
from pathlib import Path

import pytest

from src.agents.chatbot import LessonChatbot, classify_intent_rules, parse_minute_edit, rebalance_minutes
from src.agents.critic import SYSTEM_PROMPT as CRITIC_SYSTEM
from src.prompts import load_prompt
from src.rag.ingest import load_yccd
from src.schemas import LessonPlan5512, LessonRequest, SourceCitation
from src.utils.llm import LLMResponse, ScriptedLLM

MOCKS = Path(__file__).parent / "mocks"


def load(name):
    return json.loads((MOCKS / name).read_text(encoding="utf-8"))


@pytest.fixture
def plan():
    return LessonPlan5512.model_validate(load("plan_bai20_clean.json"))


@pytest.fixture
def req():
    return LessonRequest.model_validate(load("request_bai20.json"))


@pytest.fixture
def chunks():
    return [SourceCitation.model_validate(c) for c in load("chunks_bai20.json")]


@pytest.fixture(scope="module")
def offline_bot():
    return LessonChatbot(llm=None)


# ---------------------------------------------------------------- nhận ý định

@pytest.mark.parametrize("text,intent", [
    ("tăng Luyện tập lên 25 phút", "edit"),
    ("giảm Khởi động 2 phút", "edit"),
    ("Làm phiếu Nâng cao khó hơn", "edit"),
    ("Sửa phiếu Cơ bản thành bài đếm số chẵn", "edit"),
    ("range(n) trả lại gì?", "qa"),
    ("Đạt chuẩn có mấy test", "qa"),          # "Đạt" không phải "đặt"
    ("Bộ test phiếu nâng cao gồm những gì", "qa"),  # "Bộ" không phải "bỏ"
    ("chuyển đổi kiểu dữ liệu là gì", "qa"),
    ("Giải thích lệnh while", "qa"),
    ("phiếu Đạt chuẩn làm trong 10 phút", "qa"),
])
def test_intent_rules(text, intent):
    assert classify_intent_rules(text) == intent


def test_without_plan_everything_is_qa(offline_bot):
    assert offline_bot.classify("tăng Luyện tập lên 25 phút", has_plan=False) == "qa"


# ---------------------------------------------------------------- sửa số phút

@pytest.mark.parametrize("text,expected", [
    ("tăng Luyện tập lên 25 phút", (2, 25)),
    ("tăng Luyện tập thêm 5 phút", (2, 20)),
    ("giảm Khởi động 2 phút", (0, 3)),
    ("đổi Vận dụng thành 6 phút", (3, 6)),
    ("giảm Vận dụng xuống 4 phút", (3, 4)),
    ("tăng Hình thành kiến thức 3 phút", (1, 18)),
])
def test_parse_minute_edit(plan, text, expected):
    assert parse_minute_edit(text, plan) == expected


def test_parse_minute_edit_ignores_other_text(plan):
    assert parse_minute_edit("Làm phiếu Nâng cao khó hơn", plan) is None
    assert parse_minute_edit("tăng thời gian lên 25 phút", plan) is None  # không nêu hoạt động


@pytest.mark.parametrize("minutes,idx,new,target", [([5, 10, 20, 10], 2, 25, 45), ([10, 30, 32, 18], 0, 8, 90),
                                                    ([5, 10, 20, 10], 1, 3, 45), ([10, 30, 32, 18], 2, 60, 90)])
def test_rebalance_keeps_total_and_floor(minutes, idx, new, target):
    out = rebalance_minutes(minutes, idx, new, target)
    assert out is not None and out[idx] == new and sum(out) == target and min(out) >= 3


@pytest.mark.parametrize("new", [44, 2, 0])
def test_rebalance_rejects_impossible(new):
    assert rebalance_minutes([5, 10, 20, 10], 2 if new > 10 else 0, new, 45) is None


def test_offline_minute_edit_is_verified(offline_bot, req, plan, chunks):
    r = offline_bot.edit_plan("tăng Luyện tập lên 25 phút", req, plan, chunks)
    assert r.ok and r.intent == "edit" and r.plan is not None
    before = [a.duration_minutes for a in plan.activities]  # fixture: [5, 15, 15, 10]
    after = [a.duration_minutes for a in r.plan.activities]
    assert after[2] == 25 and sum(after) == 45 and min(after) >= 3
    assert r.critic_report.is_passed and len(r.verification) == 3
    assert f"Luyện tập: {before[2]} → 25 phút" in r.changes
    assert [a.duration_minutes for a in plan.activities] == before  # bản gốc không bị đổi


def test_offline_content_edit_needs_llm(offline_bot, req, plan):
    r = offline_bot.edit_plan("Làm phiếu Nâng cao khó hơn", req, plan)
    assert not r.ok and r.plan is None and "offline" in r.answer.lower()


# ---------------------------------------------------------------- hỏi đáp

@pytest.mark.parametrize("bai,question", [(20, "Hàm def dùng thế nào?"), (19, "Danh sách append"), (22, "xâu kí tự split")])
def test_qa_never_leaks_future_lessons(offline_bot, bai, question):
    r = offline_bot.answer_question(question, bai)
    assert r.intent == "qa" and r.citations
    assert all(c["bai_so"] <= bai for c in r.citations)


def test_qa_offline_returns_excerpts(offline_bot):
    r = offline_bot.answer_question("Lệnh range(n) trả lại vùng giá trị nào?", 20)
    assert r.mode == "offline" and "Chế độ offline" in r.answer
    assert any(c["bai_so"] == 20 and c["page_number"] in (105, 106, 107) for c in r.citations)


def test_qa_with_llm_uses_context_and_cited_sources(offline_bot):
    llm = ScriptedLLM("range(n) trả lại các số từ 0 đến n − 1 [1]. Ví dụ trong SGK [2].")
    bot = LessonChatbot(llm=llm, searcher=offline_bot.searcher)
    r = bot.answer_question("range(n) trả lại gì?", 20, history=[{"role": "user", "content": "chào"}])
    assert r.mode == "llm" and r.answer.startswith("range(n)")
    assert len(r.citations) == 2  # chỉ các đoạn được trích [1], [2]
    system, user = llm.calls[0]
    assert system == load_prompt("chat_system")
    assert "TÀI LIỆU NGUỒN" in user and "[1]" in user and "Phạm vi cú pháp" in user and "Giáo viên: chào" in user


def test_llm_intent_classifier(offline_bot):
    bot = LessonChatbot(llm=ScriptedLLM('{"intent": "edit"}'), searcher=offline_bot.searcher)
    assert bot.classify("đổi phiếu cơ bản giúp tôi", has_plan=True) == "edit"
    bot = LessonChatbot(llm=ScriptedLLM("không phải json"), searcher=offline_bot.searcher)
    assert bot.classify("range là gì?", has_plan=True) == "qa"  # rơi về luật


# ---------------------------------------------------------------- sửa bằng LLM

class RoutedLLM:
    """Designer/sửa → lần lượt các giáo án; Critic → điểm tối đa, phủ đủ YCCĐ Bài 20."""

    model_name = "fake"

    def __init__(self, plans):
        self.plans, self.n = list(plans), 0

    def complete(self, system, user):
        if system == load_prompt("designer_system"):
            p = self.plans[min(self.n, len(self.plans) - 1)]
            self.n += 1
            return LLMResponse(json.dumps(p, ensure_ascii=False), 10, 10)
        assert system == CRITIC_SYSTEM
        reply = {k: {"score": 5} for k in ("faithfulness", "citation_support", "timing", "differentiation")}
        reply["yccd"] = {"score": 5, "covered": [y["code"] for y in load_yccd(20)]}
        return LLMResponse(json.dumps(reply), 10, 10)


def _bad_plan():
    p = load("plan_bai20_clean.json")
    p["worksheets"][2]["prompt_text"] = "Phiên bản khó hơn"
    p["worksheets"][2]["solution_code"] = "n = int(input())\nA = [int(input()) for i in range(n)]\nprint(max(A))"
    return p


def test_llm_edit_self_repairs_then_applies(req, plan, chunks):
    harder = load("plan_bai20_clean.json")
    harder["worksheets"][2]["prompt_text"] = "Phiên bản khó hơn, có trường hợp biên"
    bot = LessonChatbot(llm=RoutedLLM([_bad_plan(), harder]))
    r = bot.edit_plan("Làm phiếu Nâng cao khó hơn", req, plan, chunks)
    assert r.ok and r.plan is not None and r.critic_report.is_passed
    assert r.plan.worksheets[2].prompt_text.startswith("Phiên bản khó hơn, có trường hợp biên")
    assert any("tự sửa thêm 1 vòng" in c for c in r.changes)


def test_llm_edit_failing_twice_keeps_original(req, plan, chunks):
    bot = LessonChatbot(llm=RoutedLLM([_bad_plan(), _bad_plan()]))
    r = bot.edit_plan("Làm phiếu Nâng cao khó hơn", req, plan, chunks)
    assert not r.ok and r.plan is None and "giữ nguyên" in r.answer
    assert "ListComp" in r.answer or "max" in r.answer


# ---------------------------------------------------------------- API

fastapi = pytest.importorskip("fastapi")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from src.api.main import app

    c = TestClient(app)
    c.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"})
    return c


def _events(resp):
    return [(dict(line.split(": ", 1) for line in b.splitlines())) for b in resp.text.split("\n\n") if b.strip()]


def _start(client, bypass=True):
    body = {"target_bai": 20, "topic_name": "Câu lệnh lặp for", "scope_mode": "45m_practice",
            "basic_ratio": 0.25, "standard_ratio": 0.5, "advanced_ratio": 0.25, "bypass_hitl": bypass}
    return json.loads(_events(client.post("/api/lesson/start", json=body))[0]["data"])["thread_id"]


def test_api_chat_qa(client):
    r = client.post("/api/chat", json={"message": "Lệnh range(n) trả lại gì?", "target_bai": 20}).json()
    assert r["intent"] == "qa" and r["citations"] and all(c["bai_so"] <= 20 for c in r["citations"])


def test_api_chat_edit_persists_and_exports(client):
    pytest.importorskip("docx")
    import io

    import docx

    tid = _start(client)
    r = client.post("/api/chat", json={"message": "tăng Luyện tập lên 25 phút", "thread_id": tid}).json()
    assert r["intent"] == "edit" and r["ok"] and r["plan"]["activities"][2]["duration_minutes"] == 25
    state = client.get(f"/api/lesson/{tid}").json()
    assert [a["duration_minutes"] for a in state["plan"]["activities"]] == [4, 8, 25, 8]
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(client.get(f"/api/lesson/{tid}/export").content)).paragraphs)
    assert "(25 phút)" in text
    # yêu cầu bất khả thi: giáo án giữ nguyên
    r2 = client.post("/api/chat", json={"message": "tăng Luyện tập lên 44 phút", "thread_id": tid}).json()
    assert not r2["ok"] and r2["plan"] is None
    assert client.get(f"/api/lesson/{tid}").json()["plan"]["activities"][2]["duration_minutes"] == 25


def test_api_chat_blocks_edits_when_no_plan(client):
    r = client.post("/api/chat", json={"message": "tăng Luyện tập lên 25 phút", "thread_id": "mock-bai20"}).json()
    assert not r["ok"] and "demo" in r["answer"]
    tid = _start(client, bypass=False)  # đang chờ duyệt khung
    r = client.post("/api/chat", json={"message": "tăng Luyện tập lên 25 phút", "thread_id": tid}).json()
    assert not r["ok"] and "chưa sinh xong" in r["answer"]
    assert client.post("/api/chat", json={"message": "range là gì?", "thread_id": tid}).json()["intent"] == "qa"


def test_api_chat_validation(client):
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "target_bai": 40}).status_code == 422
    assert client.post("/api/chat", json={"message": "", "target_bai": 20}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "thread_id": "khongco"}).status_code == 404

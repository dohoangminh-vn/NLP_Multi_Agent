import copy
import json
from types import SimpleNamespace

import pytest

from src.agents.detail_designer import canonicalize_citations
from src.utils.pedagogy_validator import PedagogyValidationError
from src.utils.tv3_bridge import CriticBridge, wrap_full_critic


def test_citation_metadata_is_replaced_by_exact_retrieved_record():
    source = {
        "doc_name": "SGK Tin học 10 - Kết nối tri thức với cuộc sống",
        "bai_so": 20,
        "section_title": "Hoạt động 1 Làm quen với lệnh lặp for",
        "page_number": 105,
        "quoted_text": "for là lệnh lặp với số lần biết trước.\nSố lần lặp thường được xác định bởi range().",
    }
    plan = {"activities": [{"citations": [{
        "doc_name": "SBT Tin học 10",
        "bai_so": 20,
        "section_title": "Bài tập 20.2",
        "page_number": 42,
        "quoted_text": "for là lệnh lặp với số lần biết trước. Số lần lặp thường được xác định bởi range().",
    }]}]}

    result = canonicalize_citations(plan, {"retrieved_chunks": [source]})
    assert result["activities"][0]["citations"] == [source]


def test_unmatched_or_paraphrased_citation_is_rejected():
    plan = {"activities": [{"citations": [{
        "doc_name": "SGK", "bai_so": 20, "section_title": "Mục", "page_number": 105,
        "quoted_text": "Đây là câu do mô hình tự diễn giải, không có trong nguồn.",
    }]}]}
    with pytest.raises(PedagogyValidationError, match="không khớp nguyên văn"):
        canonicalize_citations(plan, {"retrieved_chunks": [{
            "doc_name": "SGK", "bai_so": 20, "section_title": "Mục", "page_number": 105,
            "quoted_text": "Câu văn chính xác trong tài liệu gốc.",
        }]})


class _FakeCritic:
    def __init__(self):
        self.history = []

    def __call__(self, state):
        result = SimpleNamespace(
            report=SimpleNamespace(is_passed=False, ast_violations=[], sandbox_failures=["Phiếu Cơ bản – test #1: TIMEOUT"]),
            gate_failures=["Sandbox: 1 test lỗi"],
            ast_results=[],
            sandbox_results=[
                SimpleNamespace(passed=False),
                SimpleNamespace(passed=True),
                SimpleNamespace(passed=True),
            ],
        )
        self.history.append(result)
        return {"critic_report": {"is_passed": False, "revision_instructions": "free text"}}


def test_full_critic_bridge_emits_authorized_solution_target_and_shares_history():
    base = _FakeCritic()
    config = SimpleNamespace(use_ast=True, use_sandbox=True)
    bridge = wrap_full_critic(base, config)
    assert isinstance(bridge, CriticBridge)
    assert bridge.history is base.history

    update = bridge({})
    instruction = json.loads(update["critic_report"]["revision_instructions"])
    assert instruction["targets"] == ["worksheets.0.solution_code"]
    assert "test_cases" in instruction["instructions"] and "expected_stdout" in instruction["instructions"]


def test_llm_only_ablation_is_not_wrapped():
    base = _FakeCritic()
    config = SimpleNamespace(use_ast=False, use_sandbox=False)
    assert wrap_full_critic(base, config) is base


def test_timeout_feedback_roundtrips_through_bridge_and_targeted_revision():
    import copy
    from src.agents.detail_designer import DetailDesigner
    from src.utils.prompt_builder import select_examples, dump
    from src.tools.code_sandbox import verify_worksheets

    req = {
        "target_bai": 20, "topic_name": "Bài kiểm thử", "scope_mode": "45m_theory",
        "target_minutes": 45, "basic_ratio": .3, "standard_ratio": .5, "advanced_ratio": .2,
        "lab_constraints": "", "bypass_hitl": True,
    }
    outline = {
        "objective_summary": "Mục tiêu kiểm thử", "activity_titles": ["Khởi động", "Hình thành kiến thức", "Luyện tập", "Vận dụng"],
        "activity_minutes": [5, 20, 12, 8], "worksheet_goals": ["Cơ bản", "Đạt chuẩn", "Nâng cao"], "is_approved": True,
    }
    profile = {k: req[k] for k in ("target_bai", "scope_mode", "target_minutes")}
    chunks = [{"doc_name": "SGK fixture", "bai_so": 20, "section_title": "Mục kiểm thử", "page_number": 105,
               "quoted_text": "Nội dung fixture chính xác."}]
    yccd = [{"code": "F10.B20.YC1", "text": "Mục tiêu kiểm thử", "competency_codes": ["NLc"]}]
    loader = lambda _: yccd

    previous = dump(DetailDesigner(None, yccd_loader=loader).design(req, outline, profile, chunks))
    previous["worksheets"][0]["solution_code"] = "while True:\n    pass"
    # Keep enough wall-clock budget for Python process startup on Windows.
    # The intentionally infinite first solution still times out, while valid
    # second/third worksheet solutions are not misclassified as timeouts.
    test_results = verify_worksheets(previous["worksheets"], timeout=2.0)
    assert test_results[0].cases[0].status == "TIMEOUT"

    class TimeoutCritic:
        def __init__(self): self.history = []
        def __call__(self, state):
            result = SimpleNamespace(
                report=SimpleNamespace(is_passed=False, ast_violations=[], sandbox_failures=test_results[0].failure_messages()),
                gate_failures=["Sandbox: 1 test lỗi"], ast_results=[], sandbox_results=test_results,
            )
            self.history.append(result)
            return {"critic_report": {"is_passed": False, "revision_instructions": "free text"}}

    critic = TimeoutCritic()
    update = wrap_full_critic(critic, SimpleNamespace(use_ast=True, use_sandbox=True))({"draft_plan": previous})
    structured = update["critic_report"]["revision_instructions"]
    instruction = json.loads(structured)
    assert instruction["targets"] == ["worksheets.0.solution_code"]

    good_solution = select_examples(20)[0]["solution_code"]
    class RepairLLM:
        def complete(self, system, user):
            payload = json.loads(user)
            assert payload["revision"]["targets"] == ["worksheets.0.solution_code"]
            return SimpleNamespace(text=json.dumps({"replacements": {"worksheets.0.solution_code": good_solution}}, ensure_ascii=False))

    repaired = dump(DetailDesigner(RepairLLM(), yccd_loader=loader).design(
        req, outline, profile, chunks, previous=previous, revision=structured, iteration=1
    ))
    assert repaired["worksheets"][0]["solution_code"] == good_solution
    assert repaired["worksheets"][0]["test_cases"] == previous["worksheets"][0]["test_cases"]
    assert verify_worksheets(repaired["worksheets"], timeout=1.0)[0].passed


def test_citation_failure_retry_includes_exact_allowed_source_objects():
    from src.agents.detail_designer import DetailDesigner
    from src.utils.prompt_builder import dump

    req = {
        "target_bai": 20, "topic_name": "Bài kiểm thử", "scope_mode": "45m_theory",
        "target_minutes": 45, "basic_ratio": .3, "standard_ratio": .5, "advanced_ratio": .2,
        "lab_constraints": "", "bypass_hitl": True,
    }
    outline = {
        "objective_summary": "Mục tiêu kiểm thử", "activity_titles": ["Khởi động", "Hình thành kiến thức", "Luyện tập", "Vận dụng"],
        "activity_minutes": [5, 20, 12, 8], "worksheet_goals": ["Cơ bản", "Đạt chuẩn", "Nâng cao"], "is_approved": True,
    }
    profile = {k: req[k] for k in ("target_bai", "scope_mode", "target_minutes")}
    chunks = [{"doc_name": "SGK fixture", "bai_so": 20, "section_title": "Mục kiểm thử", "page_number": 105,
               "quoted_text": "Nội dung fixture chính xác."}]
    yccd = [{"code": "F10.B20.YC1", "text": "Mục tiêu kiểm thử", "competency_codes": ["NLc"]}]
    loader = lambda _: yccd
    valid = dump(DetailDesigner(None, yccd_loader=loader).design(req, outline, profile, chunks))
    invalid = copy.deepcopy(valid)
    invalid["activities"][0]["citations"][0]["quoted_text"] = "Một câu được diễn giải, không phải nguyên văn nguồn."

    class RetryLLM:
        def __init__(self): self.calls = 0
        def complete(self, system, user):
            self.calls += 1
            if self.calls == 1:
                return SimpleNamespace(text=json.dumps(invalid, ensure_ascii=False))
            assert "DANH SÁCH CITATION HỢP LỆ" in user
            assert "Nội dung fixture chính xác." in user
            return SimpleNamespace(text=json.dumps(valid, ensure_ascii=False))

    llm = RetryLLM()
    result = dump(DetailDesigner(llm, yccd_loader=loader).design(req, outline, profile, chunks))
    assert llm.calls == 2
    assert result["activities"][0]["citations"] == [chunks[0]]


def test_offline_full_critic_detects_but_does_not_authorize_llm_revision():
    class OfflineCritic(_FakeCritic):
        llm = None

    base = OfflineCritic()
    config = SimpleNamespace(use_ast=True, use_sandbox=True)
    bridge = wrap_full_critic(base, config)
    update = bridge({})
    report = update["critic_report"]
    assert report["is_passed"] is False
    assert report["revision_instructions"] == "free text"

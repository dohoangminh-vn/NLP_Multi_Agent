"""Đồ thị LangGraph: HITL dừng/tiếp tục đúng state, bypass không treo, vòng Revision ≤ 3."""

import copy
import json
from pathlib import Path

import pytest

pytest.importorskip("langgraph")

from src.agents.critic import CriticAgent, CriticConfig  # noqa: E402
from src.graph.workflow import build_graph, resume_with_outline, thread_config  # noqa: E402
from src.schemas import LessonPlan5512, LessonRequest  # noqa: E402

FIX = Path(__file__).parent / "mocks"


def req(bai=20, mode="45m_practice", bypass=False):
    return LessonRequest(target_bai=bai, topic_name="Câu lệnh lặp for", scope_mode=mode,
                         target_minutes=90 if mode == "90m_full" else 45, bypass_hitl=bypass)


def test_hitl_pause_and_resume_keeps_teacher_edits():
    g = build_graph(llm=None)
    cfg = thread_config("hitl")
    list(g.stream({"request": req(mode="90m_full"), "iteration": 0}, cfg))
    snap = g.get_state(cfg)
    assert snap.next == ("human_review",)
    assert "draft_plan" not in snap.values  # chưa sinh chi tiết trước khi GV duyệt
    edited = snap.values["outline"].model_copy(update={"activity_minutes": [8, 30, 34, 18],
                                                       "activity_titles": ["Khởi động: trò chơi đếm", "Hình thành kiến thức: for", "Luyện tập: 3 phiếu", "Vận dụng: tính tiền"]})
    list(resume_with_outline(g, "hitl", edited))
    v = g.get_state(cfg).values
    assert v["outline"].is_approved
    assert [a.duration_minutes for a in v["draft_plan"].activities] == [8, 30, 34, 18]
    assert v["status"] == "done" and v["critic_report"].is_passed


def test_bypass_runs_to_end_without_checkpointer():
    g = build_graph(llm=None, checkpointer=None)
    out = g.invoke({"request": req(bypass=True), "iteration": 0})
    assert out["status"] == "done" and out["iteration"] == 1
    assert all(c.bai_so <= 20 for c in out["retrieved_chunks"])




class FixtureCitationRetriever:
    """Return the plan's own fixture citations as evidence for AST-loop tests.

    These workflow tests isolate AST/Sandbox revision. Exact-quote citation
    validation is tested separately; using the default live retriever here
    makes unrelated retrieval ranking decide whether the revision loop runs.
    """

    def __init__(self, plan):
        self._citations = [
            citation
            for activity in plan.activities
            for citation in activity.citations
        ]

    def retrieve(self, request):
        return list(self._citations)


class FlakyDesigner:
    """Vòng 1 trả bản lỗi, các vòng sau trả bản sạch – kiểm tra Revision Mode nhận đúng chỉ dẫn."""

    def __init__(self, fail_times=1):
        self.calls, self.fail_times, self.revisions = 0, fail_times, []
        clean = json.loads((FIX / "plan_bai20_clean.json").read_text(encoding="utf-8"))
        clean.pop("_note", None)  # fixture documentation is not part of the plan schema
        bad = copy.deepcopy(clean)
        # Keep every non-code gate green so this test exercises only an authorized
        # AST repair; unrelated duration/citation gates must remain fail-closed.
        bad["worksheets"][2]["solution_code"] = (
            "n = int(input())\n"
            "A = [int(input()) for i in range(n)]\n"
            "print(max(A))"
        )
        self.bad = LessonPlan5512.model_validate(bad)
        self.good = LessonPlan5512.model_validate(clean)

    def __call__(self, state):
        self.calls += 1
        rep = state.get("critic_report")
        self.revisions.append(rep.revision_instructions if rep is not None else "")
        return {"draft_plan": self.bad if self.calls <= self.fail_times else self.good}


def test_reflection_loop_revises_then_passes():
    d = FlakyDesigner(fail_times=1)
    g = build_graph(
        llm=None,
        designer=d,
        critic_node=CriticAgent(None, CriticConfig(use_llm=False)),
        retriever=FixtureCitationRetriever(d.good),
        checkpointer=None,
    )
    out = g.invoke({"request": req(bypass=True), "iteration": 0, "trace": []})
    assert d.calls == 2 and out["iteration"] == 2 and out["critic_report"].is_passed
    revision = json.loads(d.revisions[1])
    assert "worksheets.2.solution_code" in revision["targets"]
    assert "ListComp" in revision["instructions"]
    assert [t["status"] for t in out["trace"]] == ["red", "green"]


def test_reflection_loop_stops_at_3():
    d = FlakyDesigner(fail_times=99)
    g = build_graph(
        llm=None,
        designer=d,
        critic_node=CriticAgent(None, CriticConfig(use_llm=False)),
        retriever=FixtureCitationRetriever(d.good),
        checkpointer=None,
    )
    out = g.invoke({"request": req(bypass=True), "iteration": 0})
    assert d.calls == 3 and out["iteration"] == 3 and out["status"] == "done_with_warnings"


@pytest.mark.parametrize("bai", range(16, 30))
def test_offline_pipeline_every_lesson(bai):
    g = build_graph(llm=None, checkpointer=None)
    out = g.invoke({"request": LessonRequest(target_bai=bai, topic_name=f"Bài {bai}", bypass_hitl=True), "iteration": 0})
    r = out["critic_report"]
    assert r.is_passed, (r.ast_violations, r.sandbox_failures)
    assert r.total_minutes_checked == 45


def test_benchmark_multiagent_system_uses_real_graph():
    """eval.baselines.MultiAgentSystem (B3/B4) chạy trên build_graph thật: B3 sót lỗi, B4 bắt & sửa."""
    from eval.baselines import MultiAgentSystem
    from eval.run_benchmark import Evaluator
    from src.utils.llm import LLMResponse

    bad = json.loads((FIX / "plan_bai20_clean.json").read_text(encoding="utf-8"))
    good = json.loads((FIX / "plan_bai20_clean.json").read_text(encoding="utf-8"))
    # _note is fixture documentation, not part of the LessonPlan JSON contract.
    bad.pop("_note", None)
    good.pop("_note", None)
    bad["worksheets"][2]["solution_code"] = "n = int(input())\nA = [int(input()) for i in range(n)]\nprint(max(A))"

    def _value_at_target(plan, target):
        group, index, field = target.split(".")
        return plan[group][int(index)][field]

    class FakeLLM:
        model_name = "fake"

        def __init__(self):
            self.design_calls = 0

        def complete(self, system, user):
            try:
                # DetailDesigner appends validation feedback after the original
                # JSON payload on retries. Parse the leading JSON value instead
                # of treating the whole "JSON + feedback" string as invalid.
                payload, _ = json.JSONDecoder().raw_decode(user.lstrip())
            except (TypeError, ValueError, AttributeError):
                payload = {}

            # OutlinePlanner sends its deterministic baseline in a JSON payload.
            if isinstance(payload, dict) and "baseline" in payload:
                baseline = payload["baseline"]
                refined = {
                    "activity_titles": baseline["activity_titles"],
                    "worksheet_goals": baseline["worksheet_goals"],
                }
                return LLMResponse(json.dumps(refined, ensure_ascii=False), 5, 5)

            # DetailDesigner initial generation sends the validated prompt payload.
            # Ground fixture citations against the actual retrieval result so this
            # integration test exercises B3/B4 reflection rather than stale
            # hard-coded citation metadata from another corpus snapshot.
            if isinstance(payload, dict) and "approved_outline" in payload and "retrieved_chunks" in payload:
                self.design_calls += 1
                sources = payload.get("retrieved_chunks") or []
                if not sources:
                    raise AssertionError("Benchmark fixture requires retrieved source citations")

                grounded_sources = [
                    {
                        key: source[key]
                        for key in ("doc_name", "bai_so", "section_title", "page_number", "quoted_text")
                    }
                    for source in sources
                    if isinstance(source, dict)
                    and all(key in source for key in (
                        "doc_name", "bai_so", "section_title", "page_number", "quoted_text"
                    ))
                    and isinstance(source.get("doc_name"), str)
                    and source.get("doc_name", "").strip()
                    and type(source.get("bai_so")) is int
                    and isinstance(source.get("section_title"), str)
                    and type(source.get("page_number")) is int
                    and source.get("page_number", 0) > 0
                    and isinstance(source.get("quoted_text"), str)
                    and source.get("quoted_text", "").strip()
                ]
                if not grounded_sources:
                    raise AssertionError("Retriever returned no citation rows satisfying the source contract")

                grounded_bad = copy.deepcopy(bad)
                approved_outline = payload["approved_outline"]
                # The clean-plan fixture is a pedagogical example, not a
                # frozen runtime outline. Bind its structural fields to the
                # exact approved outline used by this graph invocation.
                grounded_bad["knowledge_goals"] = approved_outline["objective_summary"]
                for index, activity in enumerate(grounded_bad["activities"]):
                    activity["activity_name"] = approved_outline["activity_titles"][index]
                    activity["duration_minutes"] = approved_outline["activity_minutes"][index]
                    activity["citations"] = [
                        copy.deepcopy(grounded_sources[index % len(grounded_sources)])
                    ]

                return LLMResponse(json.dumps(grounded_bad, ensure_ascii=False), 10, 10)

            # DetailDesigner revision mode must return only authorized replacements.
            if isinstance(payload, dict) and {"previous", "context", "revision"} <= set(payload):
                self.design_calls += 1
                targets = payload["revision"]["targets"]
                replacements = {target: _value_at_target(good, target) for target in targets}
                patch = {"replacements": replacements}
                return LLMResponse(json.dumps(patch, ensure_ascii=False), 10, 10)

            # Critic response (used by both B3 and B4).
            yccd = ["F10.B20.YC1", "F10.B20.YC2"]
            reply = {k: {"score": 5} for k in ("faithfulness", "citation_support", "timing", "differentiation")}
            reply["yccd"] = {"score": 5, "covered": yccd}
            return LLMResponse(json.dumps(reply), 10, 10)

    from src.agents.critic import CriticConfig

    case = {"case_id": "c", "request": req(bypass=True).model_dump()}
    results = {}
    for name, cc in (("B3", CriticConfig.llm_only()), ("B4", CriticConfig.full())):
        out = MultiAgentSystem(name, FakeLLM(), cc, graph_factory=build_graph).generate(req(bypass=True))
        results[name] = Evaluator(judge_llm=None).evaluate(case, name, out)
        results[name].critic_passed = out.critic_passed
    assert results["B3"].critic_passed and results["B3"].n_oos_worksheets == 1  # LLM critic sót
    assert results["B4"].iterations == 2 and results["B4"].n_oos_worksheets == 0 and results["B4"].n_worksheets_code_pass == 3

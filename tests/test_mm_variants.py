"""Unit and integration tests for V0/V1/V2 ablation factory and LLM-mode post-merge."""

from __future__ import annotations

import src.agents.retriever as retriever_mod
from eval.mm_ablation.variants import (
    DEV_LESSONS,
    TEST_LESSONS,
    AblationVariantFactory,
)
from src.agents.detail_designer import DetailDesigner
from src.agents.pedagogy_enrichment import (
    JsonPedagogicalEnrichmentRepository,
    NullPedagogicalEnrichmentProvider,
)
from src.agents.profiler import build_profile
from src.rag.interfaces import PedagogicalEnrichmentProvider
from src.schemas import LessonOutline, LessonRequest, SourceCitation
from src.utils.llm import ScriptedLLM


def test_dev_and_test_splits_are_disjoint_and_cover_topic_f() -> None:
    assert DEV_LESSONS == (16, 19, 20, 21)
    assert TEST_LESSONS == (17, 18, 22, 23, 24, 25, 26, 27, 28, 29)
    assert set(DEV_LESSONS).isdisjoint(TEST_LESSONS)
    assert sorted((*DEV_LESSONS, *TEST_LESSONS)) == list(range(16, 30))


def test_null_provider_conformance_and_llm_post_merge() -> None:
    null_provider = NullPedagogicalEnrichmentProvider()
    assert isinstance(null_provider, PedagogicalEnrichmentProvider)
    assert null_provider.get_enrichment(21) is None

    req = LessonRequest(target_bai=21, topic_name="Câu lệnh lặp while", scope_mode="45m_theory")
    outline = LessonOutline(
        activity_titles=["Khởi động", "Hình thành kiến thức", "Luyện tập", "Vận dụng"],
        activity_minutes=[5, 20, 12, 8],
    )
    chunks = [
        SourceCitation(
            doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống",
            bai_so=21,
            section_title="1. Lệnh lặp while",
            page_number=108,
            quoted_text="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
            image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
            figure_caption="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
        )
    ]

    # Build a valid minimal LLM JSON (missing image_path and 5 pedagogical components)
    short_plan = DetailDesigner(
        llm=None, enrichment_provider=null_provider
    ).offline_plan(req, outline, build_profile(req), [
        chunks[0].model_copy(update={"image_path": None, "figure_caption": None})
    ])
    for act in short_plan.activities:
        act.duration_minutes = 99  # test enforce_outline still applies
    minimal_json = short_plan.model_dump_json()

    # V2 mode: LLM output gets missing figure citation + 5 components merged safely
    v2_designer = DetailDesigner(
        llm=ScriptedLLM(minimal_json),
        enrichment_provider=JsonPedagogicalEnrichmentRepository(),
    )
    v2_plan = v2_designer.design(req, outline, build_profile(req), chunks)
    assert v2_plan is not None
    assert [a.duration_minutes for a in v2_plan.activities] == [5, 20, 12, 8]
    act2 = v2_plan.activities[1]
    assert any(c.image_path == "data/processed/figures/sgk_b21_p0108_fig21_1.png" for c in act2.citations)
    assert ":::figure data/processed/figures/sgk_b21_p0108_fig21_1.png" in act2.content
    assert "Nhiệm vụ 2.1" in act2.content
    assert "Phản ví dụ" in act2.content
    assert "Nhóm Cơ bản" in act2.step2_execute
    assert ":::board" in act2.step4_conclude
    assert "Exit Check" in act2.step4_conclude

    # V0/V1 mode: NullPedagogicalEnrichmentProvider keeps LLM output un-enriched
    v0_designer = DetailDesigner(
        llm=ScriptedLLM(minimal_json),
        enrichment_provider=null_provider,
    )
    v0_plan = v0_designer.design(req, outline, build_profile(req), chunks)
    assert v0_plan is not None
    assert "Nhiệm vụ 2.1" not in v0_plan.activities[1].content
    assert ":::board" not in v0_plan.activities[1].step4_conclude


def test_ablation_variant_factory_isolates_v0_v1_v2_without_mutating_shared_global() -> None:
    before_shared = retriever_mod._SHARED_WORKFLOW_RETRIEVER
    factory = AblationVariantFactory()
    req = LessonRequest(
        target_bai=21,
        topic_name="Câu lệnh lặp while",
        scope_mode="45m_theory",
        target_minutes=45,
        bypass_hitl=True,
    )

    out_v0 = factory.build("V0").run_lesson(req)
    out_v1 = factory.build("V1").run_lesson(req)
    out_v2 = factory.build("V2").run_lesson(req)

    # Shared global singleton untouched
    assert retriever_mod._SHARED_WORKFLOW_RETRIEVER is before_shared

    # V0: no figure chunks, no 5-component enrichment
    assert not any(c.image_path for c in out_v0.retrieved_chunks)
    assert "Nhiệm vụ 2.1" not in out_v0.plan.activities[1].content

    # V1: has figure chunk from Retriever, but no 5-component enrichment
    assert any(c.image_path for c in out_v1.retrieved_chunks)
    assert any(c.image_path for c in out_v1.plan.activities[1].citations)
    assert "Nhiệm vụ 2.1" not in out_v1.plan.activities[1].content
    assert ":::board" not in out_v1.plan.activities[1].step4_conclude

    # V2: has both figure chunk AND all 5 pedagogical components
    assert any(c.image_path for c in out_v2.plan.activities[1].citations)
    assert "Nhiệm vụ 2.1" in out_v2.plan.activities[1].content
    assert ":::board" in out_v2.plan.activities[1].step4_conclude

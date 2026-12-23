"""Unit tests for ActivityEnrichmentBuilder, Rubric-Level-5 prompts, and DetailDesigner wiring."""

from __future__ import annotations

from src.agents.detail_designer import DetailDesigner
from src.agents.profiler import build_profile
from src.schemas import LessonOutline, LessonRequest, SourceCitation


def test_detail_designer_enriches_lesson21_with_figure_and_5_components() -> None:
    req = LessonRequest(target_bai=21, topic_name="Câu lệnh lặp while", scope_mode="45m_theory")
    outline = LessonOutline(
        activity_titles=[
            "Khởi động",
            "Hình thành kiến thức",
            "Luyện tập",
            "Vận dụng",
        ],
        activity_minutes=[5, 20, 12, 8],
    )
    chunks = [
        SourceCitation(
            doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống",
            bai_so=21,
            section_title="1. Lệnh lặp while",
            page_number=108,
            quoted_text="Cú pháp câu lệnh lặp while <điều kiện>: <khối lệnh>.",
        ),
        SourceCitation(
            doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống",
            bai_so=21,
            section_title="1. Lệnh lặp while",
            page_number=108,
            quoted_text="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
            image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
            figure_caption="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
        ),
    ]

    designer = DetailDesigner(llm=None)
    profile = build_profile(req)
    plan = designer.offline_plan(req, outline, profile, chunks)

    assert len(plan.activities) == 4
    assert [a.duration_minutes for a in plan.activities] == [5, 20, 12, 8]

    act2 = plan.activities[1]
    assert act2.activity_name == "Hình thành kiến thức"
    assert "Nhiệm vụ 2.1" in act2.content
    assert "Nhiệm vụ 2.2" in act2.content
    assert "Phản ví dụ" in act2.content
    assert "while k <= 3:" in act2.content
    assert "Nhóm Cơ bản" in act2.step2_execute
    assert "Nhóm Nâng cao" in act2.step2_execute
    assert ":::board" in act2.step4_conclude
    assert "Kiến thức trọng tâm ghi bảng" in act2.step4_conclude
    assert "Exit Check" in act2.step4_conclude

    fig_cits = [c for c in act2.citations if c.image_path]
    assert len(fig_cits) == 1
    assert fig_cits[0].image_path == "data/processed/figures/sgk_b21_p0108_fig21_1.png"
    assert fig_cits[0].figure_caption == "Hình 21.1. Sơ đồ khối của câu lệnh lặp while"

    act3 = plan.activities[2]
    assert "Nhóm Cơ bản" in act3.step2_execute
    assert "Nhóm Nâng cao" in act3.step2_execute

    prompt = designer.build_prompt(req, outline, profile, chunks)
    assert "[IMAGE: data/processed/figures/sgk_b21_p0108_fig21_1.png" in prompt
    assert "GỢI Ý SƯ PHẠM ĐÃ KIỂM CHỨNG" in prompt


def test_detail_designer_handles_non_visual_lesson22_and_missing_enrichment() -> None:
    req = LessonRequest(target_bai=22, topic_name="Kiểu dữ liệu danh sách", scope_mode="45m_theory")
    outline = LessonOutline(
        activity_titles=["Khởi động", "Hình thành kiến thức", "Luyện tập", "Vận dụng"],
        activity_minutes=[5, 20, 12, 8],
    )
    chunks = [
        SourceCitation(
            doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống",
            bai_so=22,
            section_title="1. Kiểu dữ liệu danh sách",
            page_number=111,
            quoted_text="Danh sách được viết trong cặp ngoặc vuông [].",
        )
    ]

    plan = DetailDesigner(llm=None).offline_plan(req, outline, build_profile(req), chunks)
    assert len(plan.activities) == 4
    act2 = plan.activities[1]
    assert "Nhiệm vụ 2.1" in act2.content
    assert "IndexError" in act2.content
    assert not any(c.image_path for c in act2.citations)

    class EmptyProvider:
        def get_enrichment(self, bai_so: int):  # noqa: ANN201
            return None

    fallback_plan = DetailDesigner(
        llm=None, enrichment_provider=EmptyProvider()
    ).offline_plan(req, outline, build_profile(req), chunks)
    assert len(fallback_plan.activities) == 4
    assert "Nhiệm vụ 2.1" not in fallback_plan.activities[1].content

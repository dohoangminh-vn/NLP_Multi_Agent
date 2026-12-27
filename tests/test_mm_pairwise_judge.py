"""Unit tests for eval.mm_ablation.pairwise_judge."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from eval.mm_ablation.pairwise_judge import (
    RUBRIC_AXES,
    BalancedPairwiseJudge,
    export_blind_ab_pack,
)
from eval.mm_ablation.variants import VariantRunOutput
from src.schemas import (
    Activity5512,
    CriticReport,
    LessonPlan5512,
    LessonRequest,
    SourceCitation,
    WorksheetItem,
)
from src.utils.llm import ScriptedLLM


def _make_variant_output(
    variant_id: str,
    bai_so: int,
    *,
    with_enrichment: bool,
) -> VariantRunOutput:
    request = LessonRequest(
        target_bai=bai_so,
        topic_name="Câu lệnh lặp while",
        scope_mode="45m_theory",
        target_minutes=45,
        bypass_hitl=True,
    )
    if with_enrichment:
        content = (
            "Nhiệm vụ 2.1. Quan sát Hình 21.1 (mẫu V2 thử nghiệm).\n"
            "Tình huống ngộ nhận: quên tăng k = k + 1 gây lặp vô hạn.\n"
            "Phân hóa: Cơ bản gợi ý điều kiện dừng; Nâng cao thử giá trị biên.\n"
            ":::board\nCú pháp while <điều kiện>:\n:::\n"
            "Exit Check: 1) Khi nào dùng while? 2) Nếu quên tăng biến đếm?"
        )
        citations = [
            SourceCitation(
                doc_name="SGK Tin học 10 KNTT",
                bai_so=bai_so,
                section_title="1. Câu lệnh lặp while",
                page_number=108,
                quoted_text="Hình 21.1. Sơ đồ khối câu lệnh lặp while",
                image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
                figure_caption="Hình 21.1. Sơ đồ khối câu lệnh lặp while",
            )
        ]
    else:
        content = "Hoạt động đọc SGK mục 1 về câu lệnh lặp while."
        citations = [
            SourceCitation(
                doc_name="SGK Tin học 10 KNTT",
                bai_so=bai_so,
                section_title="1. Câu lệnh lặp while",
                page_number=108,
                quoted_text="Câu lệnh lặp while.",
            )
        ]

    plan = LessonPlan5512(
        knowledge_goals="Hiểu cú pháp và hoạt động của câu lệnh while.",
        general_competencies="Tự chủ và tự học.",
        cs_competencies="Giải quyết vấn đề với sự trợ giúp của máy tính.",
        qualities="Chăm chỉ, trung thực.",
        teaching_materials="SGK Tin học 10 KNTT, máy chiếu.",
        activities=[
            Activity5512(
                activity_name="Hoạt động 1: Khởi động",
                duration_minutes=5,
                goal="Tạo hứng thú",
                content="Đặt vấn đề lặp chưa biết trước số lần.",
            ),
            Activity5512(
                activity_name="Hoạt động 2: Hình thành kiến thức",
                duration_minutes=15,
                goal="Hiểu cấu trúc while",
                content=content,
                expected_product="HS nắm được sơ đồ khối while.",
                step1_transfer="GV giao nhiệm vụ.",
                step2_execute="HS thảo luận nhóm.",
                step3_report="HS báo cáo.",
                step4_conclude="GV chốt kiến thức.",
                citations=citations,
            ),
            Activity5512(
                activity_name="Hoạt động 3: Luyện tập",
                duration_minutes=15,
                goal="Thực hành while",
                content="Giải 3 phiếu học tập.",
            ),
            Activity5512(
                activity_name="Hoạt động 4: Vận dụng",
                duration_minutes=10,
                goal="Vận dụng thực tế",
                content="Bài tập về nhà.",
            ),
        ],
        worksheets=[
            WorksheetItem(tier="Cơ bản", bloom_level="Nhận biết", prompt_text="In 1..5"),
            WorksheetItem(tier="Đạt chuẩn", bloom_level="Thông hiểu", prompt_text="Tổng chẵn"),
            WorksheetItem(tier="Nâng cao", bloom_level="Vận dụng", prompt_text="Số nguyên tố"),
        ],
    )
    return VariantRunOutput(
        variant_id=variant_id,  # type: ignore[arg-type]
        request=request,
        retrieved_chunks=citations,
        plan=plan,
        critic_report=CriticReport(is_passed=True),
        docx_bytes=b"",
    )


def test_balanced_pairwise_judge_consistent_win_and_blind_prompts() -> None:
    out_v0 = _make_variant_output("V0", 21, with_enrichment=False)
    out_v2 = _make_variant_output("V2", 21, with_enrichment=True)

    def _content_aware_reply(_system: str, user: str) -> str:
        # Identify richer plan solely by content markers, never by V0/V2 labels
        part_a, part_b = user.split("================ PHƯƠNG ÁN B ================")
        a_is_rich = "Exit Check" in part_a
        rich_scores = {
            "visual_grounding": 5.0,
            "misconception_handling": 5.0,
            "differentiation_script": 4.5,
            "time_feasibility": 4.5,
        }
        short_scores = {
            "visual_grounding": 2.0,
            "misconception_handling": 1.5,
            "differentiation_script": 2.0,
            "time_feasibility": 4.0,
        }
        return json.dumps(
            {
                "scores_a": rich_scores if a_is_rich else short_scores,
                "scores_b": short_scores if a_is_rich else rich_scores,
                "rationales": {axis: "Đánh giá theo rubric" for axis in RUBRIC_AXES},
                "winner": "A" if a_is_rich else "B",
            },
            ensure_ascii=False,
        )

    llm = ScriptedLLM(_content_aware_reply)
    judge = BalancedPairwiseJudge(llm)
    result = judge.compare(out_v0, out_v2)

    # Mandatory 2-pass A-B swap
    assert len(llm.calls) == 2
    for _sys, usr in llm.calls:
        assert "V0" not in usr
        assert "V1" not in usr
        assert "V2" not in usr

    assert result.position_flip is False
    assert result.calibrated_winner == "Y"
    assert result.winning_variant == "V2"
    assert result.calibrated_scores_y["visual_grounding"] == 5.0
    assert result.calibrated_scores_x["visual_grounding"] == 2.0
    assert result.word_count_y > result.word_count_x
    assert result.word_count_ratio > 1.0
    assert result.time_feasibility_y == 4.5
    assert result.time_feasibility_x == 4.0


def test_balanced_pairwise_judge_catches_position_bias_as_flip_tie() -> None:
    out_v0 = _make_variant_output("V0", 21, with_enrichment=False)
    out_v2 = _make_variant_output("V2", 21, with_enrichment=True)

    # Biased judge always picks A regardless of content
    biased_reply = json.dumps(
        {
            "scores_a": {axis: 5.0 for axis in RUBRIC_AXES},
            "scores_b": {axis: 2.0 for axis in RUBRIC_AXES},
            "rationales": {axis: "Luôn chọn A" for axis in RUBRIC_AXES},
            "winner": "A",
        },
        ensure_ascii=False,
    )
    llm = ScriptedLLM(biased_reply)
    judge = BalancedPairwiseJudge(llm)

    report = judge.compare_many([(out_v0, out_v2)])
    assert len(llm.calls) == 2
    assert report.total_pairs == 1
    assert report.position_flip_count == 1
    assert report.position_flip_rate == 1.0
    assert report.ties == 1
    assert report.wins_x == 0
    assert report.wins_y == 0
    assert report.comparisons[0].position_flip is True
    assert report.comparisons[0].calibrated_winner == "tie"
    assert report.comparisons[0].winning_variant == "tie"


def test_export_blind_ab_pack_reproducible_and_anonymized(tmp_path: Path) -> None:
    pairs = [
        (
            _make_variant_output("V0", 21, with_enrichment=False),
            _make_variant_output("V2", 21, with_enrichment=True),
        ),
        (
            _make_variant_output("V1", 19, with_enrichment=False),
            _make_variant_output("V2", 19, with_enrichment=True),
        ),
    ]

    pack1 = export_blind_ab_pack(pairs, tmp_path / "pack1", seed=2026)
    pack2 = export_blind_ab_pack(pairs, tmp_path / "pack2", seed=2026)

    key1 = json.loads(pack1.answer_key_path.read_text(encoding="utf-8"))
    key2 = json.loads(pack2.answer_key_path.read_text(encoding="utf-8"))
    assert key1 == key2
    assert len(key1["pairs"]) == 2
    assert key1["rubric_axes"] == list(RUBRIC_AXES)

    for md_file in pack1.markdown_files:
        text = md_file.read_text(encoding="utf-8")
        assert "## Phương án A" in text
        assert "## Phương án B" in text
        assert "V0" not in text
        assert "V1" not in text
        assert "V2" not in text

    with pack1.rubric_csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 2
    assert "A_visual_grounding" in rows[0]
    assert "B_time_feasibility" in rows[0]

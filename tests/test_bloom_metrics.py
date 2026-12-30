"""Tests for 6-level Bloom metrics, target distributions, Bloom washing detection, and progression."""

from __future__ import annotations

from src.agents.detail_designer import DetailDesigner
from src.agents.outline_planner import OutlinePlanner
from src.agents.profiler import build_profile
from src.schemas import Activity5512, LessonPlan5512, LessonRequest, TestCase, WorksheetItem
from src.tools.bloom_metrics import (
    BLOOM_LEVELS,
    analyze_plan_bloom,
    check_verb_consistency,
    compute_target_bloom_distribution,
    parse_bloom_labels,
)


def test_target_distribution_sums_to_one_and_shifts_by_class():
    weak = compute_target_bloom_distribution(0.6, 0.3, 0.1, "45m_theory")
    strong = compute_target_bloom_distribution(0.1, 0.35, 0.55, "45m_practice")
    assert set(weak.keys()) == set(BLOOM_LEVELS)
    assert abs(sum(weak.values()) - 1.0) < 1e-3
    assert abs(sum(strong.values()) - 1.0) < 1e-3
    assert (weak["Nhớ"] + weak["Hiểu"]) > (strong["Nhớ"] + strong["Hiểu"])
    assert (strong["Phân tích"] + strong["Đánh giá"] + strong["Sáng tạo"]) > (
        weak["Phân tích"] + weak["Đánh giá"] + weak["Sáng tạo"]
    )


def test_parse_bloom_labels_aliases():
    assert parse_bloom_labels("Nhận biết / Thông hiểu") == ["Nhớ", "Hiểu"]
    assert parse_bloom_labels("Phân tích, Sáng tạo") == ["Phân tích", "Sáng tạo"]
    assert parse_bloom_labels("Vận dụng cao") == ["Phân tích"]


def test_bloom_washing_detection():
    ok, msg = check_verb_consistency(
        "Học sinh chép lại định nghĩa biến và điền khuyết 1 dòng code từ SGK.",
        ["Sáng tạo"],
    )
    assert not ok and msg is not None and "Bloom washing" in msg

    ok2, msg2 = check_verb_consistency(
        "Phân tích trường hợp biên, tìm và sửa lỗi lôgic rồi đề xuất cách cải tiến thuật toán.",
        ["Phân tích", "Sáng tạo"],
    )
    assert ok2 and msg2 is None


def test_analyze_plan_bloom_on_offline_lesson():
    req = LessonRequest(target_bai=20, topic_name="Câu lệnh lặp for", basic_ratio=0.55, standard_ratio=0.35, advanced_ratio=0.1)
    profile = build_profile(req)
    outline = OutlinePlanner(None).plan(req, profile, [])
    plan = DetailDesigner(None).offline_plan(req, outline, profile, [])
    m = analyze_plan_bloom(plan, req, profile["expected_yccd_blooms"])
    assert 0.0 <= m.bloom_alignment <= 1.0
    assert m.bloom_alignment >= 0.65
    assert m.bloom_coverage >= 0.5
    assert m.bloom_progression == 1.0
    assert abs(sum(m.actual_distribution.values()) - 1.0) < 1e-3


def test_analyze_plan_bloom_flags_inverted_progression():
    req = LessonRequest(target_bai=20, topic_name="Vòng lặp for")
    plan = LessonPlan5512(
        activities=[
            Activity5512(activity_name="Khởi động", duration_minutes=5, bloom_levels=["Sáng tạo"], goal="Thiết kế hệ thống"),
            Activity5512(activity_name="Hình thành kiến thức", duration_minutes=20, bloom_levels=["Nhớ"], goal="Nêu khái niệm"),
            Activity5512(activity_name="Luyện tập", duration_minutes=12, bloom_levels=["Hiểu"], goal="Giải thích"),
            Activity5512(activity_name="Vận dụng", duration_minutes=8, bloom_levels=["Nhớ"], goal="Liệt kê"),
        ],
        worksheets=[
            WorksheetItem(tier="Cơ bản", bloom_level="Sáng tạo", prompt_text="Thiết kế bài toán mới"),
            WorksheetItem(tier="Đạt chuẩn", bloom_level="Vận dụng", prompt_text="Viết chương trình tính tổng"),
            WorksheetItem(tier="Nâng cao", bloom_level="Nhớ", prompt_text="Nêu cú pháp for"),
        ],
    )
    m = analyze_plan_bloom(plan, req, ["Hiểu", "Vận dụng"])
    assert m.bloom_progression < 0.75
    assert m.issues


def test_general_lesson_mode_allows_non_programming_topics():
    req = LessonRequest(target_bai=3, topic_name="Một số kiểu dữ liệu và dữ liệu văn bản", lesson_mode="general")
    profile = build_profile(req)
    outline = OutlinePlanner(None).plan(req, profile, [])
    plan = DetailDesigner(None).offline_plan(req, outline, profile, [])
    assert len(plan.worksheets) == 3
    assert all(not w.solution_code for w in plan.worksheets)
    assert all(w.rubric and w.points > 0 for w in plan.worksheets)

def test_verb_consistency_rejects_unknown_verb_for_high_order_label():
    ok, msg = check_verb_consistency(
        "Học sinh khám phá một tình huống mới.",
        ["Sáng tạo"],
    )

    assert not ok
    assert msg is not None

def test_verb_consistency_accepts_matching_high_order_label():
    ok, msg = check_verb_consistency(
        "Học sinh thiết kế thuật toán mới để giải quyết bài toán.",
        ["Sáng tạo"],
    )

    assert ok
    assert msg is None

def test_verb_consistency_accepts_adjacent_bloom_levels():
    ok, msg = check_verb_consistency(
        "Học sinh phân tích nguyên nhân và đề xuất cách sửa lỗi.",
        ["Phân tích", "Đánh giá"],
    )

    assert ok
    assert msg is None
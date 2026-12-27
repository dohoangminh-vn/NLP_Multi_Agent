"""Unit tests for Step 3.1 schemas, PedagogicalEnrichmentProvider, and repository DTOs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from src.agents.pedagogy_enrichment import (
    DifferentiationCue,
    ExitCheckItem,
    JsonPedagogicalEnrichmentRepository,
    LessonEnrichment,
    MisconceptionExample,
    PedagogicalEnrichmentDataset,
    SubTaskSpec,
)
from src.rag.interfaces import PedagogicalEnrichmentProvider
from src.schemas import LessonPlan5512, SourceCitation
from src.tools.ast_guard import ROOT, SyllabusGuard


def _sample_lesson_enrichment(bai_so: int = 21, *, reviewed: bool = True) -> LessonEnrichment:
    return LessonEnrichment(
        bai_so=bai_so,
        ten_bai="Câu lệnh lặp while",
        visual_table_markdown="| Bước | k | s |\n|---|---|---|\n| 1 | 1 | 0 |\n| 2 | 2 | 1 |",
        sub_tasks=[
            SubTaskSpec(
                task_code="Nhiệm vụ 2.1",
                title="Tìm hiểu cấu trúc lặp while",
                sgk_section="1. Lệnh lặp while",
                discussion_questions=["Khi nào vòng lặp while dừng lại?"],
                expected_answers=["Khi biểu thức điều kiện nhận giá trị False."],
                image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
            ),
            SubTaskSpec(
                task_code="Nhiệm vụ 2.2",
                title="Phân biệt điều kiện lặp và bước cập nhật",
                sgk_section="1. Lệnh lặp while",
                discussion_questions=["Nếu biến điều kiện không thay đổi trong thân lặp thì sao?"],
                expected_answers=["Chương trình sẽ lặp vô hạn."],
            ),
        ],
        misconception=MisconceptionExample(
            title="Quên tăng biến đếm k trong vòng lặp while",
            misconception_summary="HS thường viết điều kiện k <= 3 nhưng quên lệnh k = k + 1.",
            buggy_code="k = 1\ns = 0\nwhile k <= 3:\n    s = s + k\nprint(s)",
            fix_explanation="Bổ sung k = k + 1 ở cuối khối lệnh lặp để tiến tới điều kiện dừng.",
            trace_table_markdown=(
                "| Lần lặp | Giá trị k | Điều kiện k <= 3 | Giá trị s |\n"
                "| --- | --- | --- | --- |\n"
                "| 1 | 1 | True | 1 |\n"
                "| 2 | 1 | True | 2 |\n"
                "| 3 | 1 | True (lặp vô hạn) | 3 |"
            ),
        ),
        differentiation=DifferentiationCue(
            basic_struggle="HS nhóm Cơ bản dễ nhầm dấu <= với < hoặc quên khởi tạo biến tích lũy.",
            basic_hint="Yêu cầu HS đối chiếu lại từng khối trên Hình 21.1 và chạy tay 2 bước đầu.",
            advanced_fast_finisher_prompt="Thử thay điều kiện thành k < 3 và giải thích sự khác biệt kết quả.",
        ),
        board_summary="Cú pháp while <điều kiện>: <khối lệnh>; khối lệnh lặp lại khi điều kiện còn True.",
        exit_checks=[
            ExitCheckItem(
                question="Vòng lặp while kiểm tra điều kiện vào thời điểm nào?",
                expected_answer="Trước mỗi lần thực hiện khối lệnh lặp.",
            ),
            ExitCheckItem(
                question="Điều gì xảy ra nếu điều kiện ban đầu đã là False?",
                expected_answer="Khối lệnh bên trong while không được thực hiện lần nào.",
            ),
        ],
        reviewed=reviewed,
    )


def test_schema_source_citation_backward_compatible_and_lesson_plan_locked() -> None:
    assert set(LessonPlan5512.model_fields) == {
        "knowledge_goals",
        "general_competencies",
        "cs_competencies",
        "qualities",
        "teaching_materials",
        "activities",
        "worksheets",
    }

    text_cit = SourceCitation(
        doc_name="SGK Tin học 10",
        bai_so=21,
        section_title="1. Lệnh lặp while",
        page_number=108,
        quoted_text="Cú pháp while",
    )
    assert set(text_cit.model_dump().keys()) == {
        "doc_name",
        "bai_so",
        "section_title",
        "page_number",
        "quoted_text",
    }

    fig_cit = SourceCitation(
        doc_name="SGK Tin học 10",
        bai_so=21,
        section_title="1. Lệnh lặp while",
        page_number=108,
        quoted_text="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
        image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
        figure_caption="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
    )
    dumped = fig_cit.model_dump()
    assert dumped["image_path"] == "data/processed/figures/sgk_b21_p0108_fig21_1.png"
    assert dumped["figure_caption"] == "Hình 21.1. Sơ đồ khối của câu lệnh lặp while"


def test_repository_protocol_and_reviewed_filtering(tmp_path: Path) -> None:
    dataset = PedagogicalEnrichmentDataset(
        lessons=[
            _sample_lesson_enrichment(21, reviewed=True),
            _sample_lesson_enrichment(22, reviewed=False),
        ]
    )
    json_path = tmp_path / "enrichment.json"
    json_path.write_text(
        json.dumps(dataset.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    repo = JsonPedagogicalEnrichmentRepository(json_path, missing_ok=False)
    assert isinstance(repo, PedagogicalEnrichmentProvider)
    assert repo.get_enrichment(21) is not None
    assert repo.get_enrichment(21).bai_so == 21
    # Unreviewed lesson is excluded
    assert repo.get_enrichment(22) is None
    assert len(repo.list_lessons()) == 1

    missing_repo = JsonPedagogicalEnrichmentRepository(tmp_path / "nope.json", missing_ok=True)
    assert missing_repo.get_enrichment(21) is None

    strict_missing = JsonPedagogicalEnrichmentRepository(tmp_path / "nope.json", missing_ok=False)
    with pytest.raises(FileNotFoundError):
        strict_missing.get_enrichment(21)


def test_enrichment_validation_guards() -> None:
    with pytest.raises(ValidationError, match="parent traversal"):
        SubTaskSpec(
            task_code="Nhiệm vụ 2.1",
            title="Test",
            sgk_section="1.",
            discussion_questions=["Q?"],
            expected_answers=["A."],
            image_path="data/../secret.png",
        )

    with pytest.raises(ValidationError, match="parent traversal"):
        SubTaskSpec(
            task_code="Nhiệm vụ 2.1",
            title="Test",
            sgk_section="1.",
            discussion_questions=["Q?"],
            expected_answers=["A."],
            image_paths=["../bad.png"],
        )

    with pytest.raises(ValidationError, match="trace_table_markdown"):
        MisconceptionExample(
            title="Lỗi",
            misconception_summary="Tóm tắt",
            buggy_code="x = 1",
            fix_explanation="Sửa",
            trace_table_markdown="| Bước | x |\n|---|---|\n| 1 | 1 |",  # only 1 trace row
        )

    with pytest.raises(ValidationError, match="Duplicate bai_so"):
        PedagogicalEnrichmentDataset(
            lessons=[_sample_lesson_enrichment(21), _sample_lesson_enrichment(21)]
        )


def test_real_lesson_enrichment_dataset_covers_16_to_29_and_passes_ast_guard() -> None:
    repo = JsonPedagogicalEnrichmentRepository(missing_ok=False)
    lessons = repo.list_lessons()
    assert [item.bai_so for item in lessons] == list(range(16, 30))

    guard = SyllabusGuard.from_file()
    referenced_images: set[str] = set()
    for item in lessons:
        assert len(item.sub_tasks) >= 2
        assert len(item.exit_checks) == 2
        for sub in item.sub_tasks:
            for image_path in sub.all_image_paths:
                assert (ROOT / image_path).is_file(), f"Missing image: {image_path}"
                referenced_images.add(image_path)
        ast_res = guard.check_code(
            item.misconception.buggy_code,
            target_bai=item.bai_so,
            label=f"Bài {item.bai_so} counter-example",
        )
        assert ast_res.passed, f"Bài {item.bai_so} counter-example failed AST guard: {ast_res.errors}"

    figure_chunks_path = ROOT / "data" / "processed" / "figure_chunks.jsonl"
    expected_figure_paths = {
        json.loads(line)["metadata"]["image_path"]
        for line in figure_chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    assert len(expected_figure_paths) == 10
    assert referenced_images >= expected_figure_paths, (
        f"Missing reviewed figures in lesson_enrichment.json: "
        f"{sorted(expected_figure_paths - referenced_images)}"
    )

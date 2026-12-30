"""Hợp đồng dữ liệu Pydantic dùng chung cho hệ thống Multi-Agent thiết kế bài dạy phân hóa."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, SerializerFunctionWrapHandler, model_serializer, model_validator

ScopeMode = Literal["45m_theory", "45m_practice", "90m_full"]
LessonMode = Literal["programming", "general"]
BloomLevel = Literal["Nhớ", "Hiểu", "Vận dụng", "Phân tích", "Đánh giá", "Sáng tạo"]


class LessonRequest(BaseModel):
    target_bai: int = Field(
        ...,
        ge=0,
        le=34,
        description="Bài SGK Tin học 10 KNTT (16–29 lập trình; 0–34 cho học liệu tổng quát)",
    )
    topic_name: str = ""
    scope_mode: ScopeMode = "45m_theory"
    target_minutes: int = Field(45, description="45 hoặc 90")
    basic_ratio: float = 0.3
    standard_ratio: float = 0.5
    advanced_ratio: float = 0.2
    lab_constraints: str = ""
    bypass_hitl: bool = False
    lesson_mode: LessonMode = "programming"
    enable_simulation: bool = True
    custom_material_ids: list[str] = Field(default_factory=list)
    class_profile_name: str = ""

    @model_validator(mode="after")
    def _validate_scope(self) -> LessonRequest:
        if self.lesson_mode == "programming" and not self.custom_material_ids:
            if not (16 <= self.target_bai <= 29):
                raise ValueError(
                    "Chế độ lập trình (SGK Tin học 10 Chủ đề F) yêu cầu target_bai từ 16 đến 29."
                )
        return self


class SourceCitation(BaseModel):
    doc_name: str
    bai_so: int
    section_title: str = ""
    page_number: int
    quoted_text: str = ""
    image_path: str | None = None
    figure_caption: str | None = None

    @model_serializer(mode="wrap")
    def _serialize_backward_compatible(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if data.get("image_path") is None:
            data.pop("image_path", None)
        if data.get("figure_caption") is None:
            data.pop("figure_caption", None)
        return data


class LessonOutline(BaseModel):
    objective_summary: str = ""
    activity_titles: list[str] = Field(default_factory=list)
    activity_minutes: list[int] = Field(default_factory=list)
    worksheet_goals: list[str] = Field(default_factory=list)
    activity_bloom_levels: list[list[str]] = Field(default_factory=list)
    activity_yccd_ids: list[list[str]] = Field(default_factory=list)
    is_approved: bool = False


class Activity5512(BaseModel):
    activity_name: str
    duration_minutes: int
    goal: str = ""
    content: str = ""
    expected_product: str = ""
    step1_transfer: str = ""
    step2_execute: str = ""
    step3_report: str = ""
    step4_conclude: str = ""
    citations: list[SourceCitation] = Field(default_factory=list)
    bloom_levels: list[str] = Field(default_factory=list)
    yccd_ids: list[str] = Field(default_factory=list)
    differentiation_notes: str = ""


class TestCase(BaseModel):
    __test__ = False  # để pytest không nhầm là class test

    stdin_data: str = ""
    expected_stdout: str = ""
    is_edge_case: bool = False


class WorksheetItem(BaseModel):
    tier: str = Field(..., description="Cơ bản | Đạt chuẩn | Nâng cao")
    bloom_level: str = ""
    prompt_text: str = ""
    starter_code: str = ""
    solution_code: str = ""
    test_cases: list[TestCase] = Field(default_factory=list)
    rubric: list[str] = Field(default_factory=list)
    points: float = 0.0
    hints: list[str] = Field(default_factory=list)


class LessonPlan5512(BaseModel):
    knowledge_goals: str = ""
    general_competencies: str = ""
    cs_competencies: str = ""
    qualities: str = ""
    teaching_materials: str = ""
    activities: list[Activity5512] = Field(default_factory=list)
    worksheets: list[WorksheetItem] = Field(default_factory=list)


class BloomMetrics(BaseModel):
    """Chỉ số định lượng thang tư duy Bloom trên toàn bộ kế hoạch bài dạy và phiếu học tập."""

    target_distribution: dict[str, float] = Field(default_factory=dict)
    actual_distribution: dict[str, float] = Field(default_factory=dict)
    bloom_coverage: float = 0.0
    bloom_alignment: float = 0.0
    bloom_progression: float = 0.0
    bloom_verb_consistency: float = 0.0
    issues: list[str] = Field(default_factory=list)


class PersonaFeedback(BaseModel):
    """Phản hồi mô phỏng từ 1 Student Persona trong lớp học phân hóa."""

    tier: str = Field(..., description="Cơ bản | Đạt chuẩn | Nâng cao")
    persona_summary: str = ""
    perceived_difficulty: Literal["too_easy", "appropriate", "too_hard"] = "appropriate"
    bottlenecks: list[str] = Field(default_factory=list)
    suggested_scaffolding: str = ""


class CriticReport(BaseModel):
    is_passed: bool = False
    ast_violations: list[str] = Field(default_factory=list)
    sandbox_failures: list[str] = Field(default_factory=list)
    faithfulness_score: float = 0.0
    citation_precision: float = 0.0
    yccd_coverage: float = 0.0
    differentiation_score: float = 0.0
    total_minutes_checked: int = 0
    revision_instructions: str = ""
    bloom_metrics: BloomMetrics | None = None
    persona_feedback: list[PersonaFeedback] = Field(default_factory=list)
    tt32_competencies_covered: list[str] = Field(default_factory=list)
    oracle_warnings: list[str] = Field(default_factory=list)


class AgentState(BaseModel):
    request: LessonRequest
    retrieved_chunks: list[SourceCitation] = Field(default_factory=list)
    bloom_matrix_json: str = ""
    outline: LessonOutline | None = None
    draft_plan: LessonPlan5512 | None = None
    persona_feedback: list[PersonaFeedback] = Field(default_factory=list)
    critic_report: CriticReport | None = None
    iteration: int = 0

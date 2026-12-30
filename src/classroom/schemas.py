"""Pydantic schemas cho phân hệ bài tập trực tuyến (Giảng viên ↔ Sinh viên)."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from src.schemas import WorksheetItem

ASTMode = Literal["warn", "strict"]
AssignmentStatus = Literal["open", "closed"]


class AssignmentSettings(BaseModel):
    ast_mode: ASTMode = Field(
        "warn",
        description="warn: cảnh báo cú pháp vượt bài nhưng giữ nguyên điểm test; strict: trừ 20% điểm nếu vượt bài",
    )
    hide_edge_cases: bool = Field(
        True,
        description="Ẩn input/output chi tiết của test biên (is_edge_case=True) ở phía học sinh để chống in cứng đáp án",
    )
    max_submissions: int = Field(
        0,
        ge=0,
        le=100,
        description="Số lần nộp tối đa cho mỗi phiếu (0 = không giới hạn)",
    )


class PrepareWorksheetsBody(BaseModel):
    target_bai: int = Field(20, ge=16, le=29)
    basic_count: int = Field(1, ge=0, le=10)
    standard_count: int = Field(1, ge=0, le=10)
    advanced_count: int = Field(1, ge=0, le=10)
    seed_worksheets: Optional[List[WorksheetItem]] = None
    custom_request: str = Field("", max_length=600)
    reuse_seeds: bool = True


class CreateAssignmentBody(BaseModel):
    title: str = Field("", max_length=200)
    class_id: Optional[int] = None
    class_name: str = Field("", max_length=80)
    target_bai: int = Field(20, ge=16, le=29)
    topic_name: str = Field("", max_length=200)
    thread_id: Optional[str] = Field(None, max_length=80)
    worksheets: Optional[List[WorksheetItem]] = None
    selected_indices: Optional[List[int]] = None
    due_at: Optional[str] = Field(None, max_length=64)
    teacher_note: str = Field("", max_length=1000)
    settings: AssignmentSettings = Field(default_factory=AssignmentSettings)


class UpdateAssignmentBody(BaseModel):
    status: Optional[AssignmentStatus] = None
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    class_name: Optional[str] = Field(None, max_length=80)
    due_at: Optional[str] = Field(None, max_length=64)
    teacher_note: Optional[str] = Field(None, max_length=1000)
    settings: Optional[AssignmentSettings] = None


def _clean_identity(val: str) -> str:
    return " ".join((val or "").strip().split())


class StudentIdentityMixin(BaseModel):
    student_name: str = Field("", max_length=100)
    student_code: str = Field("", max_length=60)

    @field_validator("student_name", "student_code")
    @classmethod
    def _strip_spaces(cls, v: str) -> str:
        return _clean_identity(v)


class StudentRunBody(StudentIdentityMixin):
    worksheet_index: int = Field(..., ge=0, le=50)
    code: str = Field(..., max_length=16384)
    custom_stdin: Optional[str] = Field(None, max_length=4096)


class StudentSubmitBody(StudentIdentityMixin):
    worksheet_index: int = Field(..., ge=0, le=50)
    code: str = Field(..., min_length=1, max_length=16384)


class StudentQuestionBody(StudentIdentityMixin):
    worksheet_index: int = Field(0, ge=0, le=50)
    question_text: str = Field(..., min_length=2, max_length=2000)
    code_snapshot: str = Field("", max_length=16384)


class TeacherReviewBody(BaseModel):
    teacher_comment: str = Field("", max_length=2000)
    teacher_score: Optional[float] = Field(None, ge=0.0, le=10.0)


class TeacherReplyBody(BaseModel):
    teacher_reply: str = Field(..., min_length=1, max_length=3000)


# ------------------------------------------------------------------
# Xác thực & Quản lý Danh sách lớp
# ------------------------------------------------------------------


class TeacherLoginBody(BaseModel):
    username: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = True


class TeacherRegisterBody(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=6, max_length=128)
    invite_code: str = Field("", max_length=64)
    email: str = Field("", max_length=120)
    phone: str = Field("", max_length=30)


class TeacherGoogleAuthBody(BaseModel):
    id_token: str = Field(..., min_length=10, max_length=4096)
    invite_code: str = Field("", max_length=64)
    remember_me: bool = True


class UpdateTeacherProfileBody(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=100)
    email: Optional[str] = Field(None, max_length=120)
    phone: Optional[str] = Field(None, max_length=30)
    department: Optional[str] = Field(None, max_length=120)
    organization: Optional[str] = Field(None, max_length=160)
    avatar_url: Optional[str] = Field(None, max_length=400000)


class StudentLoginBody(BaseModel):
    student_code: str = Field(..., min_length=1, max_length=60)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = True


class ChangePasswordBody(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class CreateClassBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    academic_year: str = Field("", max_length=40)
    description: str = Field("", max_length=300)
    force_pwd_change: bool = False
    single_session: bool = False


class UpdateClassBody(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    academic_year: Optional[str] = Field(None, max_length=40)
    description: Optional[str] = Field(None, max_length=300)
    force_pwd_change: Optional[bool] = None
    single_session: Optional[bool] = None


class UpdateStudentBody(BaseModel):
    student_code: Optional[str] = Field(None, min_length=1, max_length=60)
    full_name: Optional[str] = Field(None, min_length=1, max_length=100)
    is_active: Optional[bool] = None
    class_id: Optional[int] = None
    add_class_id: Optional[int] = None
    clear_initial_password: bool = False


class StudentRosterEntry(BaseModel):
    student_code: str = Field(..., min_length=1, max_length=60)
    full_name: str = Field(..., min_length=1, max_length=100)
    password: Optional[str] = Field(None, max_length=128)


class ImportStudentsBody(BaseModel):
    students: List[StudentRosterEntry] = Field(default_factory=list, max_length=500)
    raw_text: str = Field("", max_length=100000, description="Dán trực tiếp từ Excel/CSV (Mã SV, Họ tên)")
    password_mode: Literal["same_as_code", "custom", "random"] = "same_as_code"
    default_password: str = Field("", max_length=128)


class ResetStudentPasswordBody(BaseModel):
    new_password: Optional[str] = Field(None, max_length=128)


EventType = Literal["teaching", "exam", "deadline", "other"]


class CreateScheduleEventBody(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    event_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field("", max_length=5)
    end_time: str = Field("", max_length=5)
    event_type: EventType = "teaching"
    class_id: Optional[int] = None
    class_name: str = Field("", max_length=80)
    target_bai: Optional[int] = Field(None, ge=16, le=29)
    location: str = Field("", max_length=120)
    notes: str = Field("", max_length=1000)
    is_highlighted: bool = False
    repeat_weeks: int = Field(1, ge=1, le=16)


class UpdateScheduleEventBody(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=160)
    event_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: Optional[str] = Field(None, max_length=5)
    end_time: Optional[str] = Field(None, max_length=5)
    event_type: Optional[EventType] = None
    class_id: Optional[int] = None
    class_name: Optional[str] = Field(None, max_length=80)
    target_bai: Optional[int] = Field(None, ge=16, le=29)
    location: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = Field(None, max_length=1000)
    is_highlighted: Optional[bool] = None
    clear_class: bool = False
    clear_bai: bool = False


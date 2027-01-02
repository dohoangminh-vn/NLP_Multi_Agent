"""FastAPI router cho phân hệ Bài tập trực tuyến (có kiểm tra quyền Giảng viên & Sinh viên theo lớp)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, List, Literal, Optional, Tuple

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel

from src.api.auth_routes import get_current_student, get_current_teacher, require_student, require_teacher
from src.classroom.exercise_pool import (
    prepare_worksheets_by_counts,
    sanitize_starter_code,
    split_public_and_hidden_tests,
)
from src.classroom.grader import ClassroomGrader, GradingQueueFullError, StudentBusyError
from src.classroom.schemas import (
    CreateAssignmentBody,
    PrepareWorksheetsBody,
    StudentQuestionBody,
    StudentRunBody,
    StudentSubmitBody,
    TeacherReplyBody,
    TeacherReviewBody,
    UpdateAssignmentBody,
)
from src.classroom.store import ClassroomStore
from src.schemas import LessonPlan5512, LessonRequest, WorksheetItem
from src.tools.ast_guard import scope_summary

PlanResolver = Callable[[str, Optional[int]], Optional[Tuple[LessonRequest, LessonPlan5512]]]


class SuggestReplyBody(BaseModel):
    style: Literal["socratic", "detailed"] = "socratic"


def _is_past_due(due_at: Optional[str]) -> bool:
    if not due_at or not due_at.strip():
        return False
    raw = due_at.strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return False
        return datetime.now(timezone.utc) > dt.astimezone(timezone.utc)
    except ValueError:
        return False


def build_classroom_router(
    *,
    store: Optional[ClassroomStore] = None,
    grader: Optional[ClassroomGrader] = None,
    plan_resolver: Optional[PlanResolver] = None,
    chatbot=None,
    require_auth: bool = False,
) -> Tuple[APIRouter, ClassroomStore, ClassroomGrader]:
    cls_store = store or ClassroomStore()
    cls_grader = grader or ClassroomGrader()
    router = APIRouter(tags=["classroom"])

    def _teacher_id(request: Request) -> Optional[int]:
        if require_auth:
            return int(require_teacher(request, cls_store)["id"])
        t = get_current_teacher(request, cls_store)
        return int(t["id"]) if t else None

    def _check_assignment_owner(assignment_id: int, teacher_id: Optional[int]) -> dict:
        a = cls_store.get_assignment_by_id(assignment_id, owner_teacher_id=teacher_id)
        if not a:
            raise HTTPException(404, "Không tìm thấy đợt bài tập")
        return a

    def _resolve_student_for_assignment(
        request: Request,
        raw_assignment: dict,
        body_code: str = "",
        body_name: str = "",
    ) -> Tuple[str, str, Optional[int]]:
        """Xác thực sinh viên và đối chiếu ánh xạ lớp học; trả về `(student_code, student_name, student_id)` chính chủ."""
        student = require_student(request, cls_store) if require_auth else get_current_student(request, cls_store)
        if student is not None:
            if student.get("force_pwd_change") and student.get("must_change_password"):
                raise HTTPException(
                    403,
                    "MUST_CHANGE_PASSWORD: Lớp học yêu cầu bạn đổi mật khẩu mặc định trước khi vào làm bài tập.",
                )
            student_class_ids = set(student.get("class_ids") or [student["class_id"]])
            if raw_assignment.get("class_id") is not None and int(raw_assignment["class_id"]) not in student_class_ids:
                raise HTTPException(
                    403,
                    f"Đợt bài tập này chỉ dành cho lớp {raw_assignment['class_name'] or raw_assignment['class_id']}. "
                    f"Tài khoản của bạn đang thuộc lớp {', '.join(student.get('class_names') or [student['class_name']])}.",
                )
            return student["student_code"], student["full_name"], int(student["id"])

        # Chế độ không bật bắt buộc đăng nhập (chỉ dùng trong unit test cô lập)
        code = (body_code or "").strip()
        name = (body_name or "").strip()
        if not code or not name:
            raise HTTPException(422, "Thiếu thông tin mã sinh viên hoặc họ tên.")
        return code, name, None

    # ==================================================================
    # NHÓM API GIẢNG VIÊN (cô lập theo owner_teacher_id)
    # ==================================================================

    @router.get("/api/classroom/queue")
    def queue_status(request: Request) -> dict:
        _teacher_id(request)
        return cls_grader.queue_metrics()

    @router.post("/api/assignments/prepare-worksheets")
    def prepare_assignment_worksheets(body: PrepareWorksheetsBody, request: Request) -> dict:
        _teacher_id(request)
        llm_client = getattr(chatbot, "llm", None) if chatbot is not None else None

        def _retrieve_ctx(query_str: str, bai_num: int) -> str:
            if chatbot is None or not hasattr(chatbot, "retrieve"):
                return ""
            cits = chatbot.retrieve(query_str, bai_num, k=3)
            return "\n\n".join(f"[{i}] Bài {c.bai_so} tr.{c.page_number}: {c.quoted_text[:450]}" for i, c in enumerate(cits, 1))

        try:
            return prepare_worksheets_by_counts(
                target_bai=body.target_bai,
                basic_count=body.basic_count,
                standard_count=body.standard_count,
                advanced_count=body.advanced_count,
                seed_worksheets=body.seed_worksheets,
                custom_request=body.custom_request,
                llm=llm_client,
                retriever_fn=_retrieve_ctx,
                reuse_seeds=body.reuse_seeds,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/api/assignments")
    def create_assignment(body: CreateAssignmentBody, request: Request) -> dict:
        tid = _teacher_id(request)
        worksheets: List[WorksheetItem] = []
        target_bai = body.target_bai
        topic_name = body.topic_name

        if body.worksheets:
            worksheets = list(body.worksheets)
        elif body.thread_id and plan_resolver is not None:
            try:
                resolved = plan_resolver(body.thread_id, tid)
            except TypeError:
                resolved = plan_resolver(body.thread_id)
            if not resolved:
                raise HTTPException(404, f"Không tìm thấy giáo án của phiên {body.thread_id!r} để lấy phiếu bài tập.")
            req, plan = resolved
            target_bai = req.target_bai
            topic_name = topic_name or req.topic_name
            worksheets = list(plan.worksheets or [])
        else:
            raise HTTPException(422, "Cần cung cấp danh sách `worksheets` hoặc `thread_id` của giáo án đã soạn.")

        if body.selected_indices is not None:
            chosen = [worksheets[i] for i in body.selected_indices if 0 <= i < len(worksheets)]
            worksheets = chosen

        if not worksheets:
            raise HTTPException(422, "Không có phiếu bài tập nào được chọn để giao.")

        try:
            return cls_store.create_assignment(
                target_bai=target_bai,
                worksheets=worksheets,
                title=body.title,
                class_name=body.class_name,
                class_id=body.class_id,
                owner_teacher_id=tid,
                topic_name=topic_name,
                teacher_note=body.teacher_note,
                source_thread_id=body.thread_id,
                due_at=body.due_at,
                settings=body.settings,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.get("/api/assignments")
    def list_assignments(request: Request) -> dict:
        tid = _teacher_id(request)
        return {"items": cls_store.list_assignments(owner_teacher_id=tid)}

    @router.get("/api/assignments/{assignment_id}")
    def get_assignment_dashboard(assignment_id: int, request: Request) -> dict:
        tid = _teacher_id(request)
        dash = cls_store.get_teacher_dashboard(assignment_id, owner_teacher_id=tid)
        if not dash:
            raise HTTPException(404, "Không tìm thấy đợt bài tập")
        return dash

    @router.patch("/api/assignments/{assignment_id}")
    def update_assignment(assignment_id: int, body: UpdateAssignmentBody, request: Request) -> dict:
        tid = _teacher_id(request)
        _check_assignment_owner(assignment_id, tid)
        updates = body.model_dump(exclude_unset=True)
        updated = cls_store.update_assignment(assignment_id, updates)
        if not updated:
            raise HTTPException(404, "Không tìm thấy đợt bài tập")
        return updated

    @router.delete("/api/assignments/{assignment_id}")
    def delete_assignment(assignment_id: int, request: Request) -> dict:
        tid = _teacher_id(request)
        _check_assignment_owner(assignment_id, tid)
        if not cls_store.delete_assignment(assignment_id, owner_teacher_id=tid):
            raise HTTPException(404, "Không tìm thấy đợt bài tập")
        return {"deleted": True, "id": assignment_id}

    @router.get("/api/assignments/{assignment_id}/export.csv")
    def export_assignment_csv(assignment_id: int, request: Request) -> Response:
        tid = _teacher_id(request)
        assignment = _check_assignment_owner(assignment_id, tid)
        csv_text = cls_store.export_grades_csv(assignment_id, owner_teacher_id=tid) or ""
        fname = f"BangDiem_{assignment['code']}.csv"
        return Response(
            csv_text.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @router.patch("/api/submissions/{submission_id}/review")
    def review_submission(submission_id: int, body: TeacherReviewBody, request: Request) -> dict:
        tid = _teacher_id(request)
        sub = cls_store.get_submission_by_id(submission_id)
        if not sub:
            raise HTTPException(404, "Không tìm thấy bài nộp")
        _check_assignment_owner(sub["assignment_id"], tid)
        updated = cls_store.review_submission(submission_id, body.teacher_comment, body.teacher_score)
        if not updated:
            raise HTTPException(404, "Không tìm thấy bài nộp")
        return updated

    @router.get("/api/assignments/{assignment_id}/questions")
    def list_teacher_questions(assignment_id: int, request: Request) -> dict:
        tid = _teacher_id(request)
        _check_assignment_owner(assignment_id, tid)
        return {"items": cls_store.list_questions(assignment_id)}

    @router.post("/api/questions/{question_id}/reply")
    def reply_student_question(question_id: int, body: TeacherReplyBody, request: Request) -> dict:
        tid = _teacher_id(request)
        q = cls_store.get_question_by_id(question_id)
        if not q:
            raise HTTPException(404, "Không tìm thấy câu hỏi")
        _check_assignment_owner(q["assignment_id"], tid)
        updated = cls_store.reply_question(question_id, body.teacher_reply)
        if not updated:
            raise HTTPException(404, "Không tìm thấy câu hỏi")
        return updated

    @router.post("/api/questions/{question_id}/suggest-reply")
    def suggest_student_question_reply(question_id: int, body: SuggestReplyBody, request: Request) -> dict:
        tid = _teacher_id(request)
        if chatbot is None:
            raise HTTPException(503, "Trợ lý AI chưa được cấu hình cho tuyến này.")
        q = cls_store.get_question_by_id(question_id)
        if not q:
            raise HTTPException(404, "Không tìm thấy câu hỏi")
        assignment = _check_assignment_owner(q["assignment_id"], tid)
        worksheets = assignment.get("worksheets") or []
        ws_idx = q["worksheet_index"] if 0 <= q["worksheet_index"] < len(worksheets) else 0
        ws = worksheets[ws_idx] if worksheets else {}

        hist = cls_store.get_student_history(assignment["id"], q["student_code"], hide_edge_cases=False)
        latest_sub = next(
            (s for s in (hist.get("submissions") or []) if int(s["worksheet_index"]) == int(ws_idx)),
            None,
        )
        return chatbot.suggest_question_reply(
            target_bai=assignment["target_bai"],
            tier=ws.get("tier") or q["tier"] or f"Phiếu #{ws_idx + 1}",
            prompt_text=ws.get("prompt_text", ""),
            student_name=q["student_name"],
            student_code=q["student_code"],
            question_text=q["question_text"],
            code_snapshot=q.get("code_snapshot") or "",
            latest_submission=latest_sub,
            style=body.style,
        )

    # ==================================================================
    # NHÓM API SINH VIÊN / HỌC SINH (đối chiếu tài khoản & danh sách lớp)
    # ==================================================================

    def _require_raw_assignment(code: str) -> dict:
        raw = cls_store.get_assignment_raw_by_code(code)
        if not raw:
            raise HTTPException(404, f"Không tìm thấy mã bài tập {(code or '').upper()!r}. Hãy kiểm tra lại mã giảng viên gửi.")
        return raw

    @router.get("/api/student/assignments/{code}")
    def get_student_assignment(code: str, request: Request) -> dict:
        pub = cls_store.get_public_assignment(code)
        if not pub:
            raise HTTPException(404, f"Không tìm thấy mã bài tập {(code or '').upper()!r}. Hãy kiểm tra lại mã giảng viên gửi.")
        student = require_student(request, cls_store) if require_auth else get_current_student(request, cls_store)
        if student is not None:
            if student.get("force_pwd_change") and student.get("must_change_password"):
                raise HTTPException(
                    403,
                    "MUST_CHANGE_PASSWORD: Lớp học yêu cầu bạn đổi mật khẩu mặc định trước khi vào làm bài tập.",
                )
            student_class_ids = set(student.get("class_ids") or [student["class_id"]])
            if pub.get("class_id") is not None and int(pub["class_id"]) not in student_class_ids:
                raise HTTPException(
                    403,
                    f"Đợt bài tập này chỉ dành cho lớp {pub['class_name'] or pub['class_id']}. "
                    f"Tài khoản của bạn đang thuộc lớp {', '.join(student.get('class_names') or [student['class_name']])}.",
                )
        return {
            **pub,
            "scope_summary": scope_summary(pub["target_bai"]),
        }

    @router.get("/api/student/assignments/{code}/history")
    def get_student_history(
        code: str,
        request: Request,
        student_code: Optional[str] = Query(None, max_length=60),
    ) -> dict:
        raw = _require_raw_assignment(code)
        eff_code, _, _ = _resolve_student_for_assignment(request, raw, body_code=student_code or "", body_name="student")
        hide_edge = bool(raw["settings"].get("hide_edge_cases", True))
        hist = cls_store.get_student_history(raw["id"], eff_code, hide_edge_cases=hide_edge)
        questions = cls_store.list_questions(raw["id"], student_code=eff_code)
        return {**hist, "questions": questions}

    @router.post("/api/student/assignments/{code}/run")
    async def student_run_code(code: str, body: StudentRunBody, request: Request) -> dict:
        raw = _require_raw_assignment(code)
        eff_code, eff_name, eff_sid = _resolve_student_for_assignment(request, raw, body.student_code, body.student_name)
        worksheets = raw["worksheets"]
        if body.worksheet_index < 0 or body.worksheet_index >= len(worksheets):
            raise HTTPException(422, "Chỉ số phiếu bài tập không hợp lệ.")
        ws = worksheets[body.worksheet_index]
        hide_edge = bool(raw["settings"].get("hide_edge_cases", True))
        all_tcs = ws.get("test_cases") or []
        pub_meta, _ = split_public_and_hidden_tests(all_tcs, hide_edge)
        public_tcs = [all_tcs[m["index"]] for m in pub_meta if 0 <= m["index"] < len(all_tcs)]
        if not public_tcs and all_tcs and not hide_edge:
            public_tcs = all_tcs
        clean_starter = sanitize_starter_code(
            ws.get("starter_code", ""),
            ws.get("solution_code", ""),
            ws.get("tier", ""),
            all_tcs,
            run_sandbox_check=False,
        )

        try:
            result = await cls_grader.run_trial(
                assignment_code=raw["code"],
                student_code=eff_code,
                code=body.code,
                target_bai=raw["target_bai"],
                tier=ws.get("tier", ""),
                public_test_cases=public_tcs,
                custom_stdin=body.custom_stdin,
                starter_code=clean_starter,
                solution_code=ws.get("solution_code", ""),
            )
        except StudentBusyError as exc:
            raise HTTPException(429, str(exc)) from exc
        except GradingQueueFullError as exc:
            raise HTTPException(503, str(exc)) from exc

        run_count = cls_store.record_run(
            raw["id"],
            eff_name,
            eff_code,
            body.worksheet_index,
            body.code,
            student_id=eff_sid,
        )
        return {**result, "run_count": run_count}

    @router.post("/api/student/assignments/{code}/submit")
    async def student_submit_code(code: str, body: StudentSubmitBody, request: Request) -> dict:
        raw = _require_raw_assignment(code)
        eff_code, eff_name, eff_sid = _resolve_student_for_assignment(request, raw, body.student_code, body.student_name)
        if raw["status"] != "open" or _is_past_due(raw.get("due_at")):
            raise HTTPException(403, "Đợt bài tập này đã đóng hoặc hết hạn nộp bài.")

        worksheets = raw["worksheets"]
        if body.worksheet_index < 0 or body.worksheet_index >= len(worksheets):
            raise HTTPException(422, "Chỉ số phiếu bài tập không hợp lệ.")

        settings = raw["settings"]
        max_sub = int(settings.get("max_submissions") or 0)
        if max_sub > 0:
            used = cls_store.count_student_submissions(raw["id"], eff_code, body.worksheet_index)
            if used >= max_sub:
                raise HTTPException(403, f"Bạn đã dùng hết số lần nộp tối đa ({max_sub} lần) cho phiếu này.")

        ws = worksheets[body.worksheet_index]
        hide_edge = bool(settings.get("hide_edge_cases", True))
        ast_mode = str(settings.get("ast_mode", "warn"))
        all_tcs = ws.get("test_cases") or []
        clean_starter = sanitize_starter_code(
            ws.get("starter_code", ""),
            ws.get("solution_code", ""),
            ws.get("tier", ""),
            all_tcs,
            run_sandbox_check=False,
        )

        try:
            graded = await cls_grader.grade_submission(
                assignment_code=raw["code"],
                student_code=eff_code,
                code=body.code,
                target_bai=raw["target_bai"],
                tier=ws.get("tier", ""),
                all_test_cases=all_tcs,
                ast_mode=ast_mode,
                hide_edge_cases=hide_edge,
                starter_code=clean_starter,
                solution_code=ws.get("solution_code", ""),
            )
        except StudentBusyError as exc:
            raise HTTPException(429, str(exc)) from exc
        except GradingQueueFullError as exc:
            raise HTTPException(503, str(exc)) from exc

        saved = cls_store.record_submission(
            assignment_id=raw["id"],
            student_name=eff_name,
            student_code=eff_code,
            worksheet_index=body.worksheet_index,
            tier=ws.get("tier", f"Phiếu #{body.worksheet_index + 1}"),
            code=body.code,
            auto_score=graded["auto_score"],
            passed_count=graded["passed_count"],
            total_count=graded["total_count"],
            verdict=graded["verdict"],
            ast_pass=graded["ast_pass"],
            ast_messages=graded["ast_messages"],
            ast_warnings=graded["ast_warnings"],
            cases=graded["cases"],
            duration_ms=graded["duration_ms"],
            student_id=eff_sid,
        )
        return cls_store.get_submission_by_id(saved["id"], mask_hidden_cases=hide_edge)

    @router.post("/api/student/assignments/{code}/questions")
    def student_ask_question(code: str, body: StudentQuestionBody, request: Request) -> dict:
        raw = _require_raw_assignment(code)
        eff_code, eff_name, eff_sid = _resolve_student_for_assignment(request, raw, body.student_code, body.student_name)
        worksheets = raw["worksheets"]
        ws_idx = body.worksheet_index if 0 <= body.worksheet_index < len(worksheets) else 0
        tier = worksheets[ws_idx].get("tier", f"Phiếu #{ws_idx + 1}") if worksheets else ""
        return cls_store.create_question(
            assignment_id=raw["id"],
            student_name=eff_name,
            student_code=eff_code,
            worksheet_index=ws_idx,
            tier=tier,
            question_text=body.question_text,
            code_snapshot=body.code_snapshot,
            student_id=eff_sid,
        )

    @router.get("/api/student/assignments/{code}/questions")
    def student_list_questions(
        code: str,
        request: Request,
        student_code: Optional[str] = Query(None, max_length=60),
    ) -> dict:
        raw = _require_raw_assignment(code)
        eff_code, _, _ = _resolve_student_for_assignment(request, raw, body_code=student_code or "", body_name="student")
        return {"items": cls_store.list_questions(raw["id"], student_code=eff_code)}

    return router, cls_store, cls_grader

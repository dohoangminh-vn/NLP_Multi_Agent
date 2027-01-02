"""FastAPI router cho Xác thực Giảng viên / Sinh viên, Quản lý Danh sách Lớp học & Lịch sử Giáo án."""

from __future__ import annotations

import hmac
import os
from typing import Dict, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request, Response

from src.classroom.auth import (
    SESSION_REMEMBER_TTL_SECONDS,
    SESSION_TTL_SECONDS,
    STUDENT_COOKIE,
    TEACHER_COOKIE,
    LoginRateLimiter,
    google_oauth_client_id,
    teacher_invite_code,
    verify_google_id_token,
)
from src.classroom.schemas import (
    ChangePasswordBody,
    CreateClassBody,
    CreateScheduleEventBody,
    ImportStudentsBody,
    ResetStudentPasswordBody,
    StudentLoginBody,
    TeacherGoogleAuthBody,
    TeacherLoginBody,
    TeacherRegisterBody,
    UpdateClassBody,
    UpdateScheduleEventBody,
    UpdateStudentBody,
    UpdateTeacherProfileBody,
)
from src.classroom.store import ClassroomStore, GoogleEmailConflictError, GoogleSignupNotAllowedError


def _set_auth_cookie(
    response: Response,
    name: str,
    token: str,
    request: Request,
    max_age: Optional[int] = SESSION_TTL_SECONDS,
) -> None:
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        key=name,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
    )


def _clear_auth_cookie(response: Response, name: str) -> None:
    response.delete_cookie(key=name, path="/")


def get_current_teacher(request: Request, store: ClassroomStore) -> Optional[Dict]:
    token = request.cookies.get(TEACHER_COOKIE)
    return store.get_session_user(token, expected_role="teacher")


def require_teacher(request: Request, store: ClassroomStore) -> Dict:
    teacher = get_current_teacher(request, store)
    if not teacher:
        raise HTTPException(401, "Vui lòng đăng nhập tài khoản giảng viên để tiếp tục.")
    return teacher


def _client_ip(request: Request) -> str:
    cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf_ip:
        return cf_ip
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_current_student(request: Request, store: ClassroomStore) -> Optional[Dict]:
    token = request.cookies.get(STUDENT_COOKIE)
    student = store.get_session_user(token, expected_role="student")
    if student is not None and not student.get("is_active", True):
        return None
    return student


def require_student(request: Request, store: ClassroomStore) -> Dict:
    student = get_current_student(request, store)
    if not student:
        raise HTTPException(401, "Vui lòng đăng nhập tài khoản sinh viên/học sinh để tiếp tục.")
    return student


def build_auth_router(
    store: ClassroomStore,
    rate_limiter: Optional[LoginRateLimiter] = None,
) -> APIRouter:
    router = APIRouter(tags=["auth", "classes"])
    limiter = rate_limiter or LoginRateLimiter()

    # ==================================================================
    # CẤU HÌNH XÁC THỰC CÔNG KHAI (cho Frontend biết các phương thức bật)
    # ==================================================================

    @router.get("/api/auth/config")
    def auth_config() -> dict:
        g_id = google_oauth_client_id()
        methods = ["password"]
        if g_id:
            methods.append("google")
        return {
            "google_client_id": g_id,
            "invite_required": bool(teacher_invite_code()),
            "methods": methods,
            "remember_days": 30,
            "student_portal_url": os.environ.get("STUDENT_PORTAL_URL", "").strip().rstrip("/"),
        }

    # ==================================================================
    # XÁC THỰC GIẢNG VIÊN
    # ==================================================================

    @router.get("/api/auth/teacher/me")
    def teacher_me(request: Request) -> dict:
        teacher = get_current_teacher(request, store)
        if not teacher:
            return {"authenticated": False, "teacher": None}
        return {
            "authenticated": True,
            "teacher": {k: v for k, v in teacher.items() if not k.startswith("_")},
        }

    @router.post("/api/auth/teacher/login")
    def teacher_login(body: TeacherLoginBody, request: Request, response: Response) -> dict:
        ip = _client_ip(request)
        locked_s = limiter.check_locked("teacher", ip, body.username)
        if locked_s > 0:
            raise HTTPException(
                429,
                f"Bạn đã nhập sai quá nhiều lần. Vui lòng thử lại sau {max(1, (locked_s + 59) // 60)} phút ({locked_s} giây).",
            )
        teacher = store.authenticate_teacher(body.username, body.password)
        if not teacher:
            new_lock = limiter.record_failure("teacher", ip, body.username)
            if new_lock > 0:
                raise HTTPException(
                    429,
                    f"Tài khoản tạm bị khoá đăng nhập do nhập sai nhiều lần. Vui lòng thử lại sau {max(1, new_lock // 60)} phút.",
                )
            raise HTTPException(401, "Sai tên đăng nhập / email / số điện thoại hoặc mật khẩu.")
        limiter.record_success("teacher", ip, body.username)
        ttl = SESSION_REMEMBER_TTL_SECONDS if body.remember_me else SESSION_TTL_SECONDS
        token = store.create_session("teacher", teacher["id"], ttl_seconds=ttl)
        _set_auth_cookie(response, TEACHER_COOKIE, token, request, max_age=ttl if body.remember_me else None)
        return {"authenticated": True, "teacher": teacher}

    @router.post("/api/auth/teacher/register")
    def teacher_register(body: TeacherRegisterBody, request: Request, response: Response) -> dict:
        expected_code = teacher_invite_code()
        if expected_code and not hmac.compare_digest(body.invite_code.strip(), expected_code):
            raise HTTPException(403, "Mã mời đăng ký giảng viên không đúng.")
        try:
            teacher = store.register_teacher(
                body.username,
                body.full_name,
                body.password,
                email=body.email,
                phone=body.phone,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        token = store.create_session("teacher", teacher["id"], ttl_seconds=SESSION_REMEMBER_TTL_SECONDS)
        _set_auth_cookie(response, TEACHER_COOKIE, token, request, max_age=SESSION_REMEMBER_TTL_SECONDS)
        return {"authenticated": True, "teacher": teacher}

    @router.post("/api/auth/teacher/google")
    def teacher_google_login(body: TeacherGoogleAuthBody, request: Request, response: Response) -> dict:
        client_id = google_oauth_client_id()
        if not client_id:
            raise HTTPException(
                501,
                "Máy chủ chưa cấu hình GOOGLE_OAUTH_CLIENT_ID trong .env. Hãy dùng Tài khoản / Email / SĐT hoặc thêm Client ID để bật đăng nhập Google.",
            )
        expected_code = teacher_invite_code()
        invite_ok = not expected_code or hmac.compare_digest(body.invite_code.strip(), expected_code)
        try:
            info = verify_google_id_token(body.id_token, client_id)
            teacher, is_new = store.authenticate_or_create_google_teacher(
                google_sub=info["sub"],
                email=info["email"],
                full_name=info["name"],
                picture=info["picture"],
                allow_create=invite_ok,
            )
        except GoogleEmailConflictError as exc:
            raise HTTPException(409, str(exc)) from exc
        except GoogleSignupNotAllowedError as exc:
            # 403 → frontend hỏi mã mời rồi gửi lại cùng id_token (mã mời giống luồng đăng ký mật khẩu).
            raise HTTPException(403, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(401, str(exc)) from exc
        ttl = SESSION_REMEMBER_TTL_SECONDS if body.remember_me else SESSION_TTL_SECONDS
        token = store.create_session("teacher", teacher["id"], ttl_seconds=ttl)
        _set_auth_cookie(response, TEACHER_COOKIE, token, request, max_age=ttl if body.remember_me else None)
        return {"authenticated": True, "teacher": teacher, "is_new": is_new}

    @router.post("/api/auth/teacher/link-google")
    def teacher_link_google(body: TeacherGoogleAuthBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        client_id = google_oauth_client_id()
        if not client_id:
            raise HTTPException(501, "Máy chủ chưa cấu hình GOOGLE_OAUTH_CLIENT_ID trong .env.")
        try:
            info = verify_google_id_token(body.id_token, client_id)
            updated = store.link_google_to_teacher(
                teacher["id"],
                google_sub=info["sub"],
                email=info["email"],
                picture=info["picture"],
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"teacher": updated}

    @router.patch("/api/auth/teacher/profile")
    def teacher_update_profile(body: UpdateTeacherProfileBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        try:
            updated = store.update_teacher_profile(
                teacher["id"],
                full_name=body.full_name,
                email=body.email,
                phone=body.phone,
                department=body.department,
                organization=body.organization,
                avatar_url=body.avatar_url,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not updated:
            raise HTTPException(404, "Không tìm thấy tài khoản.")
        return {"teacher": updated}

    @router.post("/api/auth/teacher/logout")
    def teacher_logout(request: Request, response: Response) -> dict:
        store.delete_session(request.cookies.get(TEACHER_COOKIE))
        _clear_auth_cookie(response, TEACHER_COOKIE)
        return {"authenticated": False}

    @router.post("/api/auth/teacher/change-password")
    def teacher_change_password(body: ChangePasswordBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        if not store.change_teacher_password(teacher["id"], body.old_password, body.new_password):
            raise HTTPException(400, "Mật khẩu hiện tại không đúng.")
        return {"ok": True}

    # ==================================================================
    # XÁC THỰC SINH VIÊN / HỌC SINH
    # ==================================================================

    @router.get("/api/auth/student/me")
    def student_me(request: Request) -> dict:
        student = get_current_student(request, store)
        if not student:
            return {"authenticated": False, "student": None, "assignments": []}
        clean_student = {k: v for k, v in student.items() if not k.startswith("_")}
        return {
            "authenticated": True,
            "student": clean_student,
            "assignments": store.list_assignments_for_student(clean_student),
        }

    @router.post("/api/auth/student/login")
    def student_login(body: StudentLoginBody, request: Request, response: Response) -> dict:
        ip = _client_ip(request)
        locked_s = limiter.check_locked("student", ip, body.student_code)
        if locked_s > 0:
            raise HTTPException(
                429,
                f"Bạn đã nhập sai quá nhiều lần. Vui lòng thử lại sau {max(1, (locked_s + 59) // 60)} phút ({locked_s} giây).",
            )
        student, err_code = store.check_student_login(body.student_code, body.password)
        if err_code == "locked":
            raise HTTPException(403, "Tài khoản của bạn đang bị giảng viên tạm khoá. Vui lòng liên hệ giảng viên để được mở lại.")
        if not student:
            new_lock = limiter.record_failure("student", ip, body.student_code)
            if new_lock > 0:
                raise HTTPException(
                    429,
                    f"Tài khoản tạm bị khoá đăng nhập do nhập sai 5 lần liên tiếp. Vui lòng thử lại sau {max(1, new_lock // 60)} phút.",
                )
            raise HTTPException(401, "Sai mã sinh viên/học sinh hoặc mật khẩu.")
        limiter.record_success("student", ip, body.student_code)
        ttl = SESSION_REMEMBER_TTL_SECONDS if body.remember_me else SESSION_TTL_SECONDS
        token = store.create_session(
            "student",
            student["id"],
            ttl_seconds=ttl,
            replace_existing=bool(student.get("single_session")),
        )
        _set_auth_cookie(response, STUDENT_COOKIE, token, request, max_age=ttl if body.remember_me else None)
        return {
            "authenticated": True,
            "student": student,
            "assignments": store.list_assignments_for_student(student),
        }

    @router.post("/api/auth/student/logout")
    def student_logout(request: Request, response: Response) -> dict:
        store.delete_session(request.cookies.get(STUDENT_COOKIE))
        _clear_auth_cookie(response, STUDENT_COOKIE)
        return {"authenticated": False}

    @router.post("/api/auth/student/change-password")
    def student_change_password(body: ChangePasswordBody, request: Request) -> dict:
        student = require_student(request, store)
        if body.old_password == body.new_password:
            raise HTTPException(400, "Mật khẩu mới không được trùng với mật khẩu hiện tại.")
        cur_token = request.cookies.get(STUDENT_COOKIE)
        if not store.change_student_password(student["id"], body.old_password, body.new_password, except_token=cur_token):
            raise HTTPException(400, "Mật khẩu hiện tại không đúng.")
        return {"ok": True}

    # ==================================================================
    # QUẢN LÝ DANH SÁCH LỚP HỌC & TÀI KHOẢN SINH VIÊN (GIẢNG VIÊN)
    # ==================================================================

    @router.get("/api/classes")
    def list_classes(request: Request) -> dict:
        teacher = require_teacher(request, store)
        return {"items": store.list_classes(teacher["id"])}

    @router.post("/api/classes")
    def create_class(body: CreateClassBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        try:
            return store.create_class(
                teacher_id=teacher["id"],
                name=body.name,
                academic_year=body.academic_year,
                description=body.description,
                force_pwd_change=body.force_pwd_change,
                single_session=body.single_session,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.patch("/api/classes/{class_id}")
    def update_class(class_id: int, body: UpdateClassBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        try:
            updated = store.update_class(
                class_id,
                teacher["id"],
                name=body.name,
                academic_year=body.academic_year,
                description=body.description,
                force_pwd_change=body.force_pwd_change,
                single_session=body.single_session,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not updated:
            raise HTTPException(404, "Không tìm thấy lớp học.")
        return updated

    @router.get("/api/classes/{class_id}")
    def get_class_detail(class_id: int, request: Request) -> dict:
        teacher = require_teacher(request, store)
        cls_obj = store.get_class_by_id(class_id, teacher_id=teacher["id"])
        if not cls_obj:
            raise HTTPException(404, "Không tìm thấy lớp học.")
        return cls_obj

    @router.delete("/api/classes/{class_id}")
    def delete_class(class_id: int, request: Request) -> dict:
        teacher = require_teacher(request, store)
        if not store.delete_class(class_id, teacher["id"]):
            raise HTTPException(404, "Không tìm thấy lớp học.")
        return {"deleted": True, "id": class_id}

    @router.post("/api/classes/{class_id}/students/import")
    def import_class_students(class_id: int, body: ImportStudentsBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        entries = [s.model_dump() for s in body.students]
        if body.raw_text.strip():
            entries.extend(store.parse_roster_text(body.raw_text))
        if not entries:
            raise HTTPException(422, "Chưa có dòng sinh viên hợp lệ nào (cần ít nhất Mã SV và Họ tên).")
        try:
            return store.import_students(
                class_id=class_id,
                teacher_id=teacher["id"],
                entries=entries,
                password_mode=body.password_mode,
                default_password=body.default_password,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.patch("/api/classes/{class_id}/students/{student_id}")
    def update_class_student(
        class_id: int,
        student_id: int,
        body: UpdateStudentBody,
        request: Request,
    ) -> dict:
        teacher = require_teacher(request, store)
        if not store.get_class_by_id(class_id, teacher_id=teacher["id"]):
            raise HTTPException(404, "Không tìm thấy lớp học.")
        try:
            updated = store.update_student(
                student_id,
                teacher["id"],
                student_code=body.student_code,
                full_name=body.full_name,
                is_active=body.is_active,
                class_id=body.class_id,
                add_class_id=body.add_class_id,
                clear_initial_password=body.clear_initial_password,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not updated:
            raise HTTPException(404, "Không tìm thấy sinh viên trong lớp.")
        return updated

    @router.delete("/api/classes/{class_id}/students/{student_id}")
    def remove_student_from_class(class_id: int, student_id: int, request: Request) -> dict:
        teacher = require_teacher(request, store)
        if not store.get_class_by_id(class_id, teacher_id=teacher["id"]):
            raise HTTPException(404, "Không tìm thấy lớp học.")
        if not store.delete_student(student_id, teacher["id"], class_id=class_id):
            raise HTTPException(404, "Không tìm thấy sinh viên trong lớp.")
        return {"deleted": True, "id": student_id}

    @router.post("/api/classes/{class_id}/students/{student_id}/reset-password")
    def reset_class_student_password(
        class_id: int,
        student_id: int,
        body: ResetStudentPasswordBody,
        request: Request,
    ) -> dict:
        teacher = require_teacher(request, store)
        if not store.get_class_by_id(class_id, teacher_id=teacher["id"]):
            raise HTTPException(404, "Không tìm thấy lớp học.")
        res = store.reset_student_password(student_id, teacher["id"], body.new_password)
        if not res:
            raise HTTPException(404, "Không tìm thấy sinh viên.")
        return res

    # ==================================================================
    # LỊCH SỬ GIÁO ÁN RIÊNG CỦA GIẢNG VIÊN
    # ==================================================================

    @router.get("/api/teacher/lessons")
    def list_teacher_lessons(request: Request) -> dict:
        teacher = require_teacher(request, store)
        return {"items": store.list_teacher_lessons(teacher["id"])}

    @router.get("/api/teacher/lessons/{thread_id}")
    def get_teacher_lesson(thread_id: str, request: Request) -> dict:
        teacher = require_teacher(request, store)
        item = store.get_teacher_lesson(thread_id, teacher_id=teacher["id"])
        if not item:
            raise HTTPException(404, "Không tìm thấy giáo án trong lịch sử của bạn.")
        return item

    @router.delete("/api/teacher/lessons/{thread_id}")
    def delete_teacher_lesson(thread_id: str, request: Request) -> dict:
        teacher = require_teacher(request, store)
        if not store.delete_teacher_lesson(thread_id, teacher["id"]):
            raise HTTPException(404, "Không tìm thấy giáo án.")
        return {"deleted": True, "thread_id": thread_id}

    # ==================================================================
    # LỊCH TRÌNH GIẢNG DẠY & SỰ KIỆN NỔI BẬT (CALENDAR)
    # ==================================================================

    @router.get("/api/schedule/events")
    def list_schedule_events(
        request: Request,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> dict:
        teacher = require_teacher(request, store)
        return {
            "items": store.list_teacher_events(
                teacher["id"],
                start_date=start_date,
                end_date=end_date,
            )
        }

    @router.post("/api/schedule/events")
    def create_schedule_event(body: CreateScheduleEventBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        try:
            items = store.create_teacher_events(
                teacher_id=teacher["id"],
                title=body.title,
                event_date=body.event_date,
                start_time=body.start_time,
                end_time=body.end_time,
                event_type=body.event_type,
                class_id=body.class_id,
                class_name=body.class_name,
                target_bai=body.target_bai,
                location=body.location,
                notes=body.notes,
                is_highlighted=body.is_highlighted,
                repeat_weeks=body.repeat_weeks,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"items": items, "event": items[0] if items else None}

    @router.get("/api/schedule/events/{event_id}")
    def get_schedule_event(event_id: int, request: Request) -> dict:
        teacher = require_teacher(request, store)
        ev = store.get_teacher_event(event_id, teacher["id"])
        if not ev:
            raise HTTPException(404, "Không tìm thấy sự kiện trên lịch.")
        return ev

    @router.patch("/api/schedule/events/{event_id}")
    def update_schedule_event(event_id: int, body: UpdateScheduleEventBody, request: Request) -> dict:
        teacher = require_teacher(request, store)
        try:
            updated = store.update_teacher_event(
                event_id,
                teacher["id"],
                title=body.title,
                event_date=body.event_date,
                start_time=body.start_time,
                end_time=body.end_time,
                event_type=body.event_type,
                class_id=body.class_id,
                class_name=body.class_name,
                target_bai=body.target_bai,
                location=body.location,
                notes=body.notes,
                is_highlighted=body.is_highlighted,
                clear_class=body.clear_class,
                clear_bai=body.clear_bai,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not updated:
            raise HTTPException(404, "Không tìm thấy sự kiện trên lịch.")
        return updated

    @router.delete("/api/schedule/events/{event_id}")
    def delete_schedule_event(event_id: int, request: Request) -> dict:
        teacher = require_teacher(request, store)
        if not store.delete_teacher_event(event_id, teacher["id"]):
            raise HTTPException(404, "Không tìm thấy sự kiện trên lịch.")
        return {"deleted": True, "id": event_id}

    return router

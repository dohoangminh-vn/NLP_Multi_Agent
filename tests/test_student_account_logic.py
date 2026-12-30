"""Kiểm thử toàn bộ logic nâng cấp cho Tài khoản Sinh viên & Quản lý lớp học."""

from __future__ import annotations

from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.api.auth_routes import build_auth_router  # noqa: E402
from src.api.classroom_routes import build_classroom_router  # noqa: E402
from src.classroom.auth import LoginRateLimiter  # noqa: E402
from src.classroom.grader import ClassroomGrader  # noqa: E402
from src.classroom.store import ClassroomStore  # noqa: E402
from src.schemas import TestCase, WorksheetItem  # noqa: E402


def _make_app(tmp_path: Path):
    store = ClassroomStore(db_path=tmp_path / "student_logic.sqlite")
    grader = ClassroomGrader(max_workers=4)
    limiter = LoginRateLimiter(max_account_attempts=5, account_window_s=60, account_lock_s=120)
    app = FastAPI()
    app.include_router(build_auth_router(store, rate_limiter=limiter))
    cls_router, _, _ = build_classroom_router(store=store, grader=grader, require_auth=True)
    app.include_router(cls_router)
    return app, store


def _sample_ws() -> dict:
    return WorksheetItem(
        tier="Đạt chuẩn",
        bloom_level="Vận dụng",
        prompt_text="Nhập n, in bình phương của n.",
        starter_code="n = int(input())\n",
        solution_code="n = int(input())\nprint(n * n)\n",
        test_cases=[
            TestCase(stdin_data="3", expected_stdout="9", is_edge_case=False),
            TestCase(stdin_data="-4", expected_stdout="16", is_edge_case=True),
        ],
    ).model_dump()


def test_encrypted_initial_pwd_and_bruteforce_lockout(tmp_path):
    app, store = _make_app(tmp_path)
    c_gv = TestClient(app)
    c_sv = TestClient(app)

    assert c_gv.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"}).status_code == 200
    cls = c_gv.post("/api/classes", json={"name": "10A1"}).json()
    imp = c_gv.post(
        f"/api/classes/{cls['id']}/students/import",
        json={"raw_text": "SV101, Nguyễn Minh An", "password_mode": "custom", "default_password": "secret99"},
    ).json()
    sid = imp["created"][0]["id"]

    # 1. Mật khẩu gốc KHÔNG nằm plaintext trong SQLite
    with store._connect() as conn:
        raw_val = conn.execute("SELECT initial_password FROM students WHERE id = ?", (sid,)).fetchone()["initial_password"]
    assert raw_val.startswith("enc:v1:")
    assert "secret99" not in raw_val

    # Nhưng GV vẫn giải mã xem được trước khi SV tự đổi MK
    cls_detail = c_gv.get(f"/api/classes/{cls['id']}").json()
    assert cls_detail["students"][0]["initial_password"] == "secret99"

    # 2. Nhập sai 5 lần liên tiếp -> khoá tạm 429
    for _ in range(4):
        r = c_sv.post("/api/auth/student/login", json={"student_code": "SV101", "password": "wrong"})
        assert r.status_code == 401
    r5 = c_sv.post("/api/auth/student/login", json={"student_code": "SV101", "password": "wrong"})
    assert r5.status_code == 429
    # Kể cả nhập đúng lúc đang bị khoá vẫn bị 429
    r_locked = c_sv.post("/api/auth/student/login", json={"student_code": "SV101", "password": "secret99"})
    assert r_locked.status_code == 429


def test_force_pwd_change_single_session_and_revoke_on_change(tmp_path):
    app, store = _make_app(tmp_path)
    c_gv = TestClient(app)
    c_dev1 = TestClient(app)
    c_dev2 = TestClient(app)

    assert c_gv.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"}).status_code == 200
    cls = c_gv.post(
        "/api/classes",
        json={"name": "10A_SEC", "force_pwd_change": True, "single_session": True},
    ).json()
    c_gv.post(
        f"/api/classes/{cls['id']}/students/import",
        json={"raw_text": "SV2010, Trần Thu Hà", "password_mode": "same_as_code"},
    )
    assign = c_gv.post(
        "/api/assignments",
        json={"title": "KT Bảo mật", "class_id": cls["id"], "target_bai": 18, "worksheets": [_sample_ws()]},
    ).json()
    code = assign["code"]

    # 1. Đăng nhập thiết bị 1 -> last_login_at được ghi nhận
    r1 = c_dev1.post("/api/auth/student/login", json={"student_code": "SV2010", "password": "SV2010"})
    assert r1.status_code == 200
    assert r1.json()["student"]["last_login_at"] != ""

    # 2. Chưa đổi mật khẩu mặc định mà cố vào đề -> bị chặn 403 MUST_CHANGE_PASSWORD!
    r_block = c_dev1.get(f"/api/student/assignments/{code}")
    assert r_block.status_code == 403
    assert "MUST_CHANGE_PASSWORD" in r_block.text

    # 3. Đăng nhập thiết bị 2 khi bật single_session -> thiết bị 1 bị đá ra ngay!
    assert c_dev2.post("/api/auth/student/login", json={"student_code": "SV2010", "password": "SV2010"}).status_code == 200
    assert c_dev1.get("/api/auth/student/me").json()["authenticated"] is False
    assert c_dev2.get("/api/auth/student/me").json()["authenticated"] is True

    # 4. Đổi mật khẩu ngắn (<6) -> 422; trùng mật khẩu cũ -> 400
    assert c_dev2.post(
        "/api/auth/student/change-password",
        json={"old_password": "SV2010", "new_password": "123"},
    ).status_code == 422
    assert c_dev2.post(
        "/api/auth/student/change-password",
        json={"old_password": "SV2010", "new_password": "SV2010"},
    ).status_code == 400

    # 5. Đổi mật khẩu mới trên thiết bị 2 -> initial_password bị xoá, thiết bị 2 vẫn sống, vào được đề!
    assert c_dev2.post(
        "/api/auth/student/change-password",
        json={"old_password": "SV2010", "new_password": "StrongPassword1"},
    ).status_code == 200
    assert c_dev2.get(f"/api/student/assignments/{code}").status_code == 200
    cls_after = c_gv.get(f"/api/classes/{cls['id']}").json()
    assert cls_after["students"][0]["initial_password"] == ""

    # 6. Mở thêm 1 phiên khác khi tạm tắt single_session, rồi đổi MK -> phiên kia bị thu hồi!
    c_gv.patch(f"/api/classes/{cls['id']}", json={"single_session": False})
    c_dev3 = TestClient(app)
    assert c_dev3.post("/api/auth/student/login", json={"student_code": "SV2010", "password": "StrongPassword1"}).status_code == 200
    assert c_dev2.get("/api/auth/student/me").json()["authenticated"] is True
    assert c_dev3.post(
        "/api/auth/student/change-password",
        json={"old_password": "StrongPassword1", "new_password": "NewPassword2"},
    ).status_code == 200
    assert c_dev2.get("/api/auth/student/me").json()["authenticated"] is False
    assert c_dev3.get("/api/auth/student/me").json()["authenticated"] is True


def test_multi_class_enrollment_lock_edit_sync_and_delete_cleanup(tmp_path):
    app, store = _make_app(tmp_path)
    c_gv = TestClient(app)
    c_sv = TestClient(app)

    assert c_gv.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"}).status_code == 200
    cls1 = c_gv.post("/api/classes", json={"name": "10A1"}).json()
    cls2 = c_gv.post("/api/classes", json={"name": "10A_DT"}).json()

    # 1. Import SV301 vào lớp 10A1, sau đó import tiếp vào lớp 10A_DT -> SV có mặt ở CẢ 2 LỚP!
    imp1 = c_gv.post(f"/api/classes/{cls1['id']}/students/import", json={"raw_text": "SV301, Lê Minh"}).json()
    sid = imp1["created"][0]["id"]
    c_gv.post(f"/api/classes/{cls2['id']}/students/import", json={"raw_text": "SV301, Lê Minh"})

    d1 = c_gv.get(f"/api/classes/{cls1['id']}").json()
    d2 = c_gv.get(f"/api/classes/{cls2['id']}").json()
    assert len(d1["students"]) == 1 and d1["students"][0]["other_classes"] == ["10A_DT"]
    assert len(d2["students"]) == 1 and d2["students"][0]["other_classes"] == ["10A1"]

    # 2. Giao bài cho cả 2 lớp -> SV301 đăng nhập thấy ĐỦ 2 bài tập
    a1 = c_gv.post("/api/assignments", json={"class_id": cls1["id"], "target_bai": 18, "worksheets": [_sample_ws()]}).json()
    a2 = c_gv.post("/api/assignments", json={"class_id": cls2["id"], "target_bai": 18, "worksheets": [_sample_ws()]}).json()
    r_login = c_sv.post("/api/auth/student/login", json={"student_code": "SV301", "password": "SV301"})
    assert r_login.status_code == 200
    assert {a["code"] for a in r_login.json()["assignments"]} == {a1["code"], a2["code"]}

    # SV nộp bài ở lớp 10A1
    sub = c_sv.post(
        f"/api/student/assignments/{a1['code']}/submit",
        json={"worksheet_index": 0, "code": "n = int(input())\nprint(n * n)\n"},
    )
    assert sub.status_code == 200 and sub.json()["auto_score"] == 10.0

    # 3. GV sửa Mã SV từ SV301 -> SV301_NEW và đổi tên -> Lịch sử bài nộp & điểm vẫn đi liền 100%!
    r_edit = c_gv.patch(
        f"/api/classes/{cls1['id']}/students/{sid}",
        json={"student_code": "SV301_NEW", "full_name": "Lê Minh Hoàng"},
    )
    assert r_edit.status_code == 200
    dash1 = c_gv.get(f"/api/assignments/{a1['id']}").json()
    assert dash1["stats"]["n_submitted_students"] == 1
    assert dash1["submissions"][0]["student_code"] == "SV301_NEW"
    assert dash1["submissions"][0]["student_name"] == "Lê Minh Hoàng"

    # 4. Khoá tài khoản -> phiên hiện tại bị thu hồi ngay & không đăng nhập lại được (403)
    assert c_gv.patch(f"/api/classes/{cls1['id']}/students/{sid}", json={"is_active": False}).status_code == 200
    assert c_sv.get("/api/auth/student/me").json()["authenticated"] is False
    assert c_sv.post("/api/auth/student/login", json={"student_code": "SV301_NEW", "password": "SV301"}).status_code == 403

    # Mở khoá lại -> đăng nhập được bình thường
    assert c_gv.patch(f"/api/classes/{cls1['id']}/students/{sid}", json={"is_active": True}).status_code == 200
    assert c_sv.post("/api/auth/student/login", json={"student_code": "SV301_NEW", "password": "SV301"}).status_code == 200

    # 5. Xoá lớp 10A_DT -> SV301_NEW vẫn còn trong lớp 10A1 và phiên vẫn sống!
    assert c_gv.delete(f"/api/classes/{cls2['id']}").status_code == 200
    assert len(c_gv.get(f"/api/classes/{cls1['id']}").json()["students"]) == 1
    assert c_sv.get("/api/auth/student/me").json()["authenticated"] is True

    # 6. Xoá nốt lớp 10A1 -> SV bị xoá và auth_sessions cũng được dọn sạch!
    assert c_gv.delete(f"/api/classes/{cls1['id']}").status_code == 200
    assert c_sv.get("/api/auth/student/me").json()["authenticated"] is False
    with store._connect() as conn:
        left_sess = conn.execute("SELECT COUNT(*) AS c FROM auth_sessions WHERE role = 'student'").fetchone()["c"]
        assert int(left_sess) == 0

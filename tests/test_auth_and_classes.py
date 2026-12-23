"""Kiểm thử Xác thực Giảng viên/Sinh viên, Tách phiên đa GV, Danh sách lớp ánh xạ bài tập & Chịu tải 60 SV đăng nhập đồng thời."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.api.auth_routes import build_auth_router  # noqa: E402
from src.api.classroom_routes import build_classroom_router  # noqa: E402
from src.classroom.grader import ClassroomGrader  # noqa: E402
from src.classroom.store import ClassroomStore  # noqa: E402
from src.schemas import TestCase, WorksheetItem  # noqa: E402


def _make_auth_app(tmp_path: Path):
    store = ClassroomStore(db_path=tmp_path / "auth_test.sqlite")
    grader = ClassroomGrader(max_workers=4)
    app = FastAPI()
    app.include_router(build_auth_router(store))
    cls_router, _, _ = build_classroom_router(store=store, grader=grader, require_auth=True)
    app.include_router(cls_router)
    return app, store


def _sample_worksheet() -> dict:
    ws = WorksheetItem(
        tier="Cơ bản",
        bloom_level="Nhớ/Hiểu",
        prompt_text="Nhập n, in tổng từ 1 đến n.",
        starter_code="n = int(input())\n",
        solution_code="n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
        test_cases=[
            TestCase(stdin_data="5", expected_stdout="15"),
            TestCase(stdin_data="10", expected_stdout="55"),
            TestCase(stdin_data="0", expected_stdout="0", is_edge_case=True),
        ],
    )
    return ws.model_dump()


def test_teacher_auth_isolation_and_class_roster_mapping(tmp_path):
    app, store = _make_auth_app(tmp_path)
    c_anon = TestClient(app)
    c_a = TestClient(app)
    c_b = TestClient(app)
    c_st_a1 = TestClient(app)
    c_st_b1 = TestClient(app)

    # 1. Chưa đăng nhập bị chặn 401 ở mọi API bảo vệ
    assert c_anon.get("/api/classes").status_code == 401
    assert c_anon.get("/api/assignments").status_code == 401
    assert c_anon.get("/api/teacher/lessons").status_code == 401

    # 2. Sai mật khẩu -> 401; đúng mặc định admin/admin123 -> 200
    assert c_a.post("/api/auth/teacher/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    r_login = c_a.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"})
    assert r_login.status_code == 200 and r_login.json()["authenticated"] is True
    teacher_a = r_login.json()["teacher"]

    # 3. Đăng ký GV B sai mã mời -> 403; đúng mã mời GIAOVIEN2026 -> 200
    assert c_b.post(
        "/api/auth/teacher/register",
        json={"username": "gv_binh", "full_name": "Cô Bình", "password": "password123", "invite_code": "SAI"},
    ).status_code == 403
    r_reg = c_b.post(
        "/api/auth/teacher/register",
        json={"username": "gv_binh", "full_name": "Cô Bình", "password": "password123", "invite_code": "GIAOVIEN2026"},
    )
    assert r_reg.status_code == 200 and r_reg.json()["teacher"]["username"] == "gv_binh"
    teacher_b = r_reg.json()["teacher"]

    # 4. GV A lưu 1 giáo án riêng; GV B không thấy và không mở được
    store.save_teacher_lesson(
        thread_id="thr_a_01",
        teacher_id=teacher_a["id"],
        request_dict={"target_bai": 20, "topic_name": "Câu lệnh lặp for", "scope_mode": "45m_theory", "target_minutes": 45},
        plan_dict={"activities": [], "worksheets": []},
    )
    assert len(c_a.get("/api/teacher/lessons").json()["items"]) == 1
    assert len(c_b.get("/api/teacher/lessons").json()["items"]) == 0
    assert c_b.get("/api/teacher/lessons/thr_a_01").status_code == 404

    # 5. GV A tạo lớp 10A1 và dán danh sách từ Excel/CSV (3 SV)
    cls_a = c_a.post("/api/classes", json={"name": "10A1", "academic_year": "2025-2026"}).json()
    imp_a = c_a.post(
        f"/api/classes/{cls_a['id']}/students/import",
        json={
            "raw_text": "Mã SV, Họ tên\nSV101, Nguyễn Minh An\nSV102\tTrần Thu Hà\nSV103; Lê Hoàng Nam",
            "password_mode": "same_as_code",
        },
    ).json()
    assert len(imp_a["created"]) == 3
    assert imp_a["created"][0]["initial_password"] == "SV101"

    # GV B tạo lớp 10B1 với chế độ mật khẩu ngẫu nhiên
    cls_b = c_b.post("/api/classes", json={"name": "10B1"}).json()
    imp_b = c_b.post(
        f"/api/classes/{cls_b['id']}/students/import",
        json={"raw_text": "SV201, Phạm Gia Bảo", "password_mode": "random"},
    ).json()
    st_b_pwd = imp_b["created"][0]["initial_password"]
    assert len(st_b_pwd) == 6

    # Tách biệt lớp giữa GV A & GV B
    assert len(c_b.get("/api/classes").json()["items"]) == 1
    assert c_b.get(f"/api/classes/{cls_a['id']}").status_code == 404

    # 6. GV A giao bài tập ánh xạ trực tiếp tới lớp 10A1
    assign_a = c_a.post(
        "/api/assignments",
        json={
            "title": "Thực hành Bài 20 – Lớp 10A1",
            "class_id": cls_a["id"],
            "target_bai": 20,
            "worksheets": [_sample_worksheet()],
        },
    ).json()
    code_a = assign_a["code"]
    assert assign_a["class_id"] == cls_a["id"]
    assert assign_a["class_name"] == "10A1"
    # GV B không thấy đợt bài tập của GV A
    assert len(c_b.get("/api/assignments").json()["items"]) == 0
    assert c_b.get(f"/api/assignments/{assign_a['id']}").status_code == 404

    # 7. Sinh viên chưa đăng nhập không mở được bài tập -> 401
    assert c_st_a1.get(f"/api/student/assignments/{code_a}").status_code == 401

    # 8. SV101 (lớp 10A1) đăng nhập -> thấy ngay bài tập lớp 10A1 & đổi mật khẩu thành công
    r_st_login = c_st_a1.post("/api/auth/student/login", json={"student_code": "sv101", "password": "SV101"})
    assert r_st_login.status_code == 200
    me_a1 = c_st_a1.get("/api/auth/student/me").json()
    assert me_a1["authenticated"] is True
    assert me_a1["student"]["class_name"] == "10A1"
    assert len(me_a1["assignments"]) == 1 and me_a1["assignments"][0]["code"] == code_a

    assert c_st_a1.post(
        "/api/auth/student/change-password",
        json={"old_password": "SV101", "new_password": "newpass123"},
    ).status_code == 200

    # 9. SV201 (lớp 10B1) đăng nhập -> bị chặn 403 khi cố vào bài lớp 10A1!
    assert c_st_b1.post("/api/auth/student/login", json={"student_code": "SV201", "password": st_b_pwd}).status_code == 200
    assert c_st_b1.get(f"/api/student/assignments/{code_a}").status_code == 403
    assert c_st_b1.post(
        f"/api/student/assignments/{code_a}/submit",
        json={"worksheet_index": 0, "code": "print(1)"},
    ).status_code == 403

    # 10. SV101 nộp bài và cố giả mạo student_code="SV102" -> server PHẢI ghi nhận đúng là SV101!
    good_code = "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n"
    r_sub = c_st_a1.post(
        f"/api/student/assignments/{code_a}/submit",
        json={"student_code": "SV102", "student_name": "Kẻ giả mạo", "worksheet_index": 0, "code": good_code},
    )
    assert r_sub.status_code == 200
    sub_data = r_sub.json()
    assert sub_data["student_code"] == "SV101"
    assert sub_data["student_name"] == "Nguyễn Minh An"
    assert sub_data["verdict"] == "ACCEPTED" and sub_data["final_score"] == 10.0

    # 11. Bảng điểm của GV A hiển thị ĐỦ 100% 3 sinh viên lớp 10A1 (1 Đã nộp, 2 Chưa vào làm) + CSV có đủ!
    dash = c_a.get(f"/api/assignments/{assign_a['id']}").json()
    assert dash["stats"]["roster_size"] == 3
    assert dash["stats"]["n_submitted_students"] == 1
    assert dash["stats"]["n_not_started"] == 2
    by_code = {s["student_code"]: s for s in dash["students"]}
    assert set(by_code.keys()) == {"SV101", "SV102", "SV103"}
    assert by_code["SV101"]["activity_state"] == "submitted"
    assert by_code["SV102"]["activity_state"] == "not_started"
    assert by_code["SV103"]["activity_state"] == "not_started"

    csv_text = c_a.get(f"/api/assignments/{assign_a['id']}/export.csv").text
    assert "Chưa vào làm" in csv_text and "SV103" in csv_text

    # 12. GV A đặt lại mật khẩu cho SV101 -> SV101 đăng nhập được bằng mật khẩu mới
    st101_id = imp_a["created"][0]["id"]
    reset_res = c_a.post(f"/api/classes/{cls_a['id']}/students/{st101_id}/reset-password", json={}).json()
    c_st_new = TestClient(app)
    assert c_st_new.post(
        "/api/auth/student/login",
        json={"student_code": "SV101", "password": reset_res["new_password"]},
    ).status_code == 200


def test_load_60_authenticated_students_concurrently(tmp_path):
    """Kiểm thử tải thực tế: 60 sinh viên có tài khoản đăng nhập + mở bài + nộp bài ĐỒNG THỜI."""
    app, _ = _make_auth_app(tmp_path)
    c_teacher = TestClient(app)
    assert c_teacher.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"}).status_code == 200

    cls = c_teacher.post("/api/classes", json={"name": "10A_LOAD60"}).json()
    roster_lines = "\n".join(f"SV{i:03d}, Sinh viên số {i:03d}" for i in range(1, 61))
    imp = c_teacher.post(
        f"/api/classes/{cls['id']}/students/import",
        json={"raw_text": roster_lines, "password_mode": "same_as_code"},
    ).json()
    assert len(imp["created"]) == 60

    assign = c_teacher.post(
        "/api/assignments",
        json={
            "title": "Bài kiểm tra tải 60 SV có xác thực",
            "class_id": cls["id"],
            "target_bai": 20,
            "worksheets": [_sample_worksheet()],
        },
    ).json()
    code = assign["code"]
    good_code = "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n"

    async def run_60():
        transport = httpx.ASGITransport(app=app)

        async def one_student(idx: int):
            sid = f"SV{idx:03d}"
            t0 = time.perf_counter()
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                r1 = await ac.post("/api/auth/student/login", json={"student_code": sid, "password": sid})
                assert r1.status_code == 200
                r2 = await ac.get(f"/api/student/assignments/{code}")
                assert r2.status_code == 200
                r3 = await ac.post(
                    f"/api/student/assignments/{code}/submit",
                    json={"worksheet_index": 0, "code": good_code},
                )
                assert r3.status_code == 200
                body = r3.json()
                assert body["student_code"] == sid and body["verdict"] == "ACCEPTED"
            return time.perf_counter() - t0

        t_all = time.perf_counter()
        latencies = await asyncio.gather(*(one_student(i) for i in range(1, 61)))
        return time.perf_counter() - t_all, latencies

    total_s, latencies = asyncio.run(run_60())
    dash = c_teacher.get(f"/api/assignments/{assign['id']}").json()
    assert dash["stats"]["roster_size"] == 60
    assert dash["stats"]["n_submitted_students"] == 60
    assert dash["stats"]["n_not_started"] == 0
    assert len(latencies) == 60
    assert total_s < 25.0, f"60 SV xác thực + nộp bài chạy quá chậm: {total_s:.2f}s"


def test_teacher_schedule_calendar_crud_and_isolation(tmp_path):
    """Kiểm thử Lịch dạy & Sự kiện nổi bật: Thêm (có lặp tuần), Xem, Sửa, Xoá và tách biệt giữa 2 GV."""
    app, _ = _make_auth_app(tmp_path)
    c_anon = TestClient(app)
    c_a = TestClient(app)
    c_b = TestClient(app)

    assert c_anon.get("/api/schedule/events").status_code == 401

    assert c_a.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"}).status_code == 200
    assert c_b.post(
        "/api/auth/teacher/register",
        json={"username": "gv_calendar", "full_name": "Thầy Lịch", "password": "password123", "invite_code": "GIAOVIEN2026"},
    ).status_code == 200

    cls_a = c_a.post("/api/classes", json={"name": "10A2"}).json()

    # 1. Tạo lịch dạy lặp 3 tuần, đánh dấu nổi bật
    r_create = c_a.post(
        "/api/schedule/events",
        json={
            "title": "Dạy Bài 20 – Vòng lặp for",
            "event_date": "2026-12-16",
            "start_time": "07:30",
            "end_time": "08:15",
            "event_type": "teaching",
            "class_id": cls_a["id"],
            "target_bai": 20,
            "location": "Phòng máy B2",
            "notes": "Chuẩn bị 3 phiếu phân hoá",
            "is_highlighted": True,
            "repeat_weeks": 3,
        },
    )
    assert r_create.status_code == 200
    created_items = r_create.json()["items"]
    assert len(created_items) == 3
    assert [it["event_date"] for it in created_items] == ["2026-12-16", "2026-12-23", "2026-12-30"]
    assert created_items[0]["class_name"] == "10A2" and created_items[0]["is_highlighted"] is True

    # 2. Giờ kết thúc < giờ bắt đầu -> 400
    assert c_a.post(
        "/api/schedule/events",
        json={"title": "Sai giờ", "event_date": "2026-12-18", "start_time": "10:00", "end_time": "09:00"},
    ).status_code == 400

    # 3. Tách biệt giữa GV A và GV B
    ev0_id = created_items[0]["id"]
    assert len(c_a.get("/api/schedule/events").json()["items"]) == 3
    assert len(c_b.get("/api/schedule/events").json()["items"]) == 0
    assert c_b.get(f"/api/schedule/events/{ev0_id}").status_code == 404
    assert c_b.patch(f"/api/schedule/events/{ev0_id}", json={"title": "Sửa trộm"}).status_code == 404
    assert c_b.delete(f"/api/schedule/events/{ev0_id}").status_code == 404

    # 4. GV A sửa chi tiết sự kiện đầu tiên
    r_upd = c_a.patch(
        f"/api/schedule/events/{ev0_id}",
        json={
            "title": "Kiểm tra thực hành Bài 20",
            "event_type": "exam",
            "start_time": "08:30",
            "end_time": "09:15",
            "is_highlighted": False,
        },
    )
    assert r_upd.status_code == 200
    upd = r_upd.json()
    assert upd["title"] == "Kiểm tra thực hành Bài 20"
    assert upd["event_type"] == "exam"
    assert upd["is_highlighted"] is False

    # 5. GV A xoá sự kiện
    assert c_a.delete(f"/api/schedule/events/{ev0_id}").status_code == 200
    assert len(c_a.get("/api/schedule/events").json()["items"]) == 2


def test_teacher_multi_login_profile_and_auth_config(tmp_path, monkeypatch):
    """Kiểm thử đăng nhập bằng username/email/SĐT, cập nhật hồ sơ My Account, remember_me & Google config."""
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    app, _ = _make_auth_app(tmp_path)
    c1 = TestClient(app)
    c2 = TestClient(app)

    # 1. GET /api/auth/config phản ánh trạng thái chưa cấu hình Google
    cfg = c1.get("/api/auth/config")
    assert cfg.status_code == 200
    cfg_data = cfg.json()
    assert cfg_data["google_client_id"] == ""
    assert "password" in cfg_data["methods"]
    assert "google" not in cfg_data["methods"]

    # Google endpoint trả 501 rõ ràng khi chưa có GOOGLE_OAUTH_CLIENT_ID
    r_google = c1.post("/api/auth/teacher/google", json={"id_token": "fake.jwt.token"})
    assert r_google.status_code == 501

    # 2. Đăng ký GV kèm email & SĐT (dạng +84...)
    r_reg = c1.post(
        "/api/auth/teacher/register",
        json={
            "username": "gv_multi",
            "full_name": "Thầy Đa Phương Thức",
            "email": "GV.Multi@Truong.edu.vn",
            "phone": "+84 912 345 678",
            "password": "secretpassword",
            "invite_code": "GIAOVIEN2026",
        },
    )
    assert r_reg.status_code == 200
    t_obj = r_reg.json()["teacher"]
    assert t_obj["email"] == "GV.Multi@Truong.edu.vn"
    assert t_obj["phone"] == "+84 912 345 678"

    # 3. Đăng nhập bằng Email (không phân biệt hoa thường) + remember_me=True -> Set-Cookie có Max-Age
    r_email = c2.post(
        "/api/auth/teacher/login",
        json={"username": "gv.multi@truong.edu.vn", "password": "secretpassword", "remember_me": True},
    )
    assert r_email.status_code == 200
    assert "max-age=" in r_email.headers.get("set-cookie", "").lower()

    # 4. Đăng nhập bằng SĐT chuẩn hoá 0912345678 + remember_me=False -> không đặt Max-Age (session cookie)
    c3 = TestClient(app)
    r_phone = c3.post(
        "/api/auth/teacher/login",
        json={"username": "0912345678", "password": "secretpassword", "remember_me": False},
    )
    assert r_phone.status_code == 200
    assert "max-age=" not in r_phone.headers.get("set-cookie", "").lower()

    # 5. Cập nhật hồ sơ My Account
    r_prof = c1.patch(
        "/api/auth/teacher/profile",
        json={
            "full_name": "Thầy Mạnh Updated",
            "email": "manh.updated@truong.edu.vn",
            "phone": "0988777666",
            "department": "Tổ Tin học",
            "organization": "THPT Chuyên Demo",
            "avatar_url": "https://example.com/avatar.png",
        },
    )
    assert r_prof.status_code == 200
    upd = r_prof.json()["teacher"]
    assert upd["full_name"] == "Thầy Mạnh Updated"
    assert upd["email"] == "manh.updated@truong.edu.vn"
    assert upd["department"] == "Tổ Tin học"
    assert upd["organization"] == "THPT Chuyên Demo"
    assert upd["avatar_url"] == "https://example.com/avatar.png"

    # 6. Chặn scheme avatar độc hại (javascript:)
    r_bad_av = c1.patch(
        "/api/auth/teacher/profile",
        json={"avatar_url": "javascript:alert(1)"},
    )
    assert r_bad_av.status_code == 400

    # 7. Đăng ký GV khác trùng email đã dùng -> 400
    r_dup = TestClient(app).post(
        "/api/auth/teacher/register",
        json={
            "username": "gv_dup",
            "full_name": "Trùng Email",
            "email": "MANH.UPDATED@truong.edu.vn",
            "password": "secretpassword",
            "invite_code": "GIAOVIEN2026",
        },
    )
    assert r_dup.status_code == 400




def test_google_login_requires_invite_and_never_auto_links_by_email(tmp_path, monkeypatch):
    """Google: tạo TK mới cần mã mời; email trùng TK có sẵn (chưa xác minh) → 409, không chiếm quyền."""
    import src.api.auth_routes as auth_routes

    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "test-client.apps.googleusercontent.com")
    monkeypatch.setenv("TEACHER_INVITE_CODE", "MA-MOI-TEST")
    identities = {
        "google-token-victim": {"sub": "google-sub-victim", "email": "victim@truong.edu.vn", "name": "Nạn Nhân", "picture": ""},
        "google-token-new": {"sub": "google-sub-new", "email": "moi@truong.edu.vn", "name": "GV Mới", "picture": ""},
    }
    monkeypatch.setattr(auth_routes, "verify_google_id_token", lambda token, client_id: dict(identities[token]))
    app, _ = _make_auth_app(tmp_path)

    # Kẻ xấu đăng ký trước bằng email của nạn nhân (email không được xác minh khi đăng ký mật khẩu)
    attacker = TestClient(app)
    r = attacker.post(
        "/api/auth/teacher/register",
        json={
            "username": "ke_xau",
            "full_name": "Kẻ Xấu",
            "email": "victim@truong.edu.vn",
            "password": "attackerpass",
            "invite_code": "MA-MOI-TEST",
        },
    )
    assert r.status_code == 200

    # Nạn nhân đăng nhập Google KHÔNG bị đưa vào tài khoản của kẻ xấu
    victim = TestClient(app)
    r = victim.post("/api/auth/teacher/google", json={"id_token": "google-token-victim", "invite_code": "MA-MOI-TEST"})
    assert r.status_code == 409
    assert victim.get("/api/auth/teacher/me").json()["authenticated"] is False

    # Tài khoản Google mới: thiếu / sai mã mời → 403, đúng mã → tạo mới
    newbie = TestClient(app)
    assert newbie.post("/api/auth/teacher/google", json={"id_token": "google-token-new"}).status_code == 403
    assert newbie.post("/api/auth/teacher/google", json={"id_token": "google-token-new", "invite_code": "SAI"}).status_code == 403
    r = newbie.post("/api/auth/teacher/google", json={"id_token": "google-token-new", "invite_code": "MA-MOI-TEST"})
    assert r.status_code == 200 and r.json()["is_new"] is True
    new_id = r.json()["teacher"]["id"]

    # Lần sau đã liên kết google_sub → đăng nhập không cần mã mời, đúng tài khoản cũ
    again = TestClient(app)
    r = again.post("/api/auth/teacher/google", json={"id_token": "google-token-new"})
    assert r.status_code == 200 and r.json()["is_new"] is False
    assert r.json()["teacher"]["id"] == new_id

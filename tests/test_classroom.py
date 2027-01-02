"""Kiểm thử phân hệ Bài tập trực tuyến & Chấm tự động + Kiểm thử chịu tải 60 sinh viên đồng thời."""

from __future__ import annotations

import asyncio
import json
import time

import pytest

pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.api.classroom_routes import build_classroom_router  # noqa: E402
from src.classroom.grader import ClassroomGrader  # noqa: E402
from src.classroom.store import ClassroomStore  # noqa: E402
from src.schemas import LessonPlan5512, LessonRequest, TestCase, WorksheetItem  # noqa: E402


def _sample_worksheets() -> list[WorksheetItem]:
    return [
        WorksheetItem(
            tier="Cơ bản",
            bloom_level="Nhớ/Hiểu",
            prompt_text="Nhập số nguyên dương `n`. In tổng các số từ 1 đến `n`.",
            starter_code="n = int(input())\ns = 0\n# Viết vòng lặp for tại đây\n",
            solution_code="n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
            test_cases=[
                TestCase(stdin_data="5", expected_stdout="15", is_edge_case=False),
                TestCase(stdin_data="10", expected_stdout="55", is_edge_case=False),
                TestCase(stdin_data="1", expected_stdout="1", is_edge_case=True),
            ],
        ),
        WorksheetItem(
            tier="Nâng cao",
            bloom_level="Phân tích/Sáng tạo",
            prompt_text="Nhập `n`, đếm số lượng số dương chia hết cho 3 và nhỏ hơn hoặc bằng `n`.",
            starter_code="n = int(input())\n",
            solution_code="n = int(input())\ndem = 0\nfor i in range(1, n + 1):\n    if i % 3 == 0:\n        dem = dem + 1\nprint(dem)\n",
            test_cases=[
                TestCase(stdin_data="10", expected_stdout="3", is_edge_case=False),
                TestCase(stdin_data="2", expected_stdout="0", is_edge_case=True),
            ],
        ),
    ]


@pytest.fixture()
def classroom_app(tmp_path):
    store = ClassroomStore(db_path=tmp_path / "classroom_test.sqlite")
    grader = ClassroomGrader(max_workers=4)

    def resolver(thread_id: str):
        if thread_id == "thread-b20":
            req = LessonRequest(target_bai=20, topic_name="Câu lệnh lặp for")
            plan = LessonPlan5512(worksheets=_sample_worksheets())
            return req, plan
        return None

    router, _, _ = build_classroom_router(store=store, grader=grader, plan_resolver=resolver)
    app = FastAPI()
    app.include_router(router)
    return app


def test_assignment_lifecycle_no_solution_leak_and_qa(classroom_app):
    client = TestClient(classroom_app)

    # 1. Giảng viên tạo đợt bài tập từ thread_id với chế độ AST strict & ẩn test biên
    created = client.post(
        "/api/assignments",
        json={
            "title": "Thực hành Bài 20 – Lớp 10A1",
            "class_name": "10A1",
            "target_bai": 20,
            "thread_id": "thread-b20",
            "settings": {"ast_mode": "strict", "hide_edge_cases": True, "max_submissions": 3},
        },
    )
    assert created.status_code == 200
    a_data = created.json()
    code = a_data["code"]
    aid = a_data["id"]
    assert code.startswith("B20-")

    # 2. Sinh viên lấy đề: TUYỆT ĐỐI không được chứa `solution_code` hay chi tiết test biên ẩn
    pub_resp = client.get(f"/api/student/assignments/{code}")
    assert pub_resp.status_code == 200
    pub_raw = pub_resp.text
    assert "solution_code" not in pub_raw
    pub = pub_resp.json()
    assert pub["worksheets"][0]["hidden_test_cases"] == 1
    assert len(pub["worksheets"][0]["public_test_cases"]) == 2

    # 3. Sinh viên chạy thử (Run) với test mẫu & với custom_stdin
    run1 = client.post(
        f"/api/student/assignments/{code}/run",
        json={
            "student_name": "Nguyễn Văn An",
            "student_code": "SV001",
            "worksheet_index": 0,
            "code": "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
        },
    ).json()
    assert run1["passed_count"] == 2 and run1["total_count"] == 2 and run1["run_count"] == 1

    run_custom = client.post(
        f"/api/student/assignments/{code}/run",
        json={
            "student_name": "Nguyễn Văn An",
            "student_code": "SV001",
            "worksheet_index": 0,
            "code": "n = int(input())\nprint(n * 2)\n",
            "custom_stdin": "21",
        },
    ).json()
    assert run_custom["status"] == "OK" and run_custom["stdout"].strip() == "42"

    # 4. Sinh viên dùng `sum()` (chỉ mở từ Bài 29, vượt phạm vi Bài 20) ở chế độ strict → bị trừ 20% điểm (8.0/10)
    sub_scope = client.post(
        f"/api/student/assignments/{code}/submit",
        json={
            "student_name": "Nguyễn Văn An",
            "student_code": "SV001",
            "worksheet_index": 0,
            "code": "n = int(input())\nprint(sum(range(1, n + 1)))\n",
        },
    ).json()
    assert sub_scope["verdict"] == "SCOPE_VIOLATION"
    assert sub_scope["auto_score"] == 8.0
    assert not sub_scope["ast_pass"]
    # Test biên ẩn không bị lộ input/expected cho sinh viên
    edge_cases = [c for c in sub_scope["cases"] if c["is_edge_case"]]
    assert edge_cases and "expected" not in edge_cases[0]

    # 5. Sinh viên sửa lại đúng phạm vi Bài 20 → đạt 10/10 ACCEPTED
    sub_ok = client.post(
        f"/api/student/assignments/{code}/submit",
        json={
            "student_name": "Nguyễn Văn An",
            "student_code": "SV001",
            "worksheet_index": 0,
            "code": "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
        },
    ).json()
    assert sub_ok["verdict"] == "ACCEPTED" and sub_ok["auto_score"] == 10.0

    # 6. Sinh viên gửi thắc mắc kèm code → Giảng viên thấy và phản hồi → Sinh viên đọc được phản hồi
    q = client.post(
        f"/api/student/assignments/{code}/questions",
        json={
            "student_name": "Nguyễn Văn An",
            "student_code": "SV001",
            "worksheet_index": 1,
            "question_text": "Thầy ơi ở Phiếu Nâng cao nếu n = 2 thì kết quả in ra 0 đúng không ạ?",
            "code_snapshot": "n = int(input())\n",
        },
    ).json()
    assert q["status"] == "open"

    dash = client.get(f"/api/assignments/{aid}").json()
    assert dash["stats"]["n_open_questions"] == 1
    # Giảng viên thấy ĐẦY ĐỦ cả expected/actual của test biên ẩn
    teacher_edge = [c for c in dash["submissions"][0]["cases"] if c["is_edge_case"]]
    assert teacher_edge and teacher_edge[0]["expected"] == "1"

    replied = client.post(
        f"/api/questions/{q['id']}/reply",
        json={"teacher_reply": "Đúng rồi em, không có số dương nào <= 2 chia hết cho 3 nên in 0 nhé."},
    ).json()
    assert replied["status"] == "answered"

    # Giảng viên ghi nhận xét vào bài nộp & xuất bảng điểm CSV
    rev = client.patch(
        f"/api/submissions/{sub_ok['id']}/review",
        json={"teacher_comment": "Bài làm rất sạch và đúng chuẩn cú pháp Bài 20!", "teacher_score": 10.0},
    )
    assert rev.status_code == 200

    hist = client.get(f"/api/student/assignments/{code}/history", params={"student_code": "SV001"}).json()
    assert hist["questions"][0]["teacher_reply"].startswith("Đúng rồi em")
    assert hist["submissions"][0]["teacher_comment"].startswith("Bài làm rất sạch")

    csv_resp = client.get(f"/api/assignments/{aid}/export.csv")
    assert csv_resp.status_code == 200 and "Nguyễn Văn An" in csv_resp.text and "SV001" in csv_resp.text

    # 7. Đóng đợt bài tập → chặn nộp mới (403)
    client.patch(f"/api/assignments/{aid}", json={"status": "closed"})
    closed_sub = client.post(
        f"/api/student/assignments/{code}/submit",
        json={"student_name": "Nguyễn Văn An", "student_code": "SV001", "worksheet_index": 0, "code": "print(1)"},
    )
    assert closed_sub.status_code == 403


def test_error_handling_syntax_runtime_and_timeout(classroom_app):
    client = TestClient(classroom_app)
    a = client.post("/api/assignments", json={"target_bai": 20, "thread_id": "thread-b20"}).json()
    code = a["code"]

    # Lỗi cú pháp (xử lý tức thì trên RAM, 0 subprocess)
    syn = client.post(
        f"/api/student/assignments/{code}/submit",
        json={"student_name": "SV B", "student_code": "SV002", "worksheet_index": 0, "code": "for i in range(5)\n    print(i)"},
    ).json()
    assert syn["verdict"] == "SYNTAX_ERROR" and syn["auto_score"] == 0.0

    # Lỗi runtime (ZeroDivisionError)
    rt = client.post(
        f"/api/student/assignments/{code}/submit",
        json={"student_name": "SV B", "student_code": "SV002", "worksheet_index": 0, "code": "x = 1 / 0\nprint(x)"},
    ).json()
    assert rt["verdict"] == "RUNTIME_ERROR" and rt["auto_score"] == 0.0


def test_load_60_concurrent_students(classroom_app):
    """Giả lập 60 sinh viên cùng lúc mở đề, nộp bài (đúng / sai / lỗi cú pháp / vượt phạm vi) và gửi thắc mắc."""

    async def run_60_students():
        transport = httpx.ASGITransport(app=classroom_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as ac:
            create_resp = await ac.post(
                "/api/assignments",
                json={"title": "Kiểm thử chịu tải 60 SV", "class_name": "CNTT-K69", "target_bai": 20, "thread_id": "thread-b20"},
            )
            assert create_resp.status_code == 200
            assignment = create_resp.json()
            code = assignment["code"]
            aid = assignment["id"]

            code_variants = [
                # Nhóm 0: Đúng chuẩn Bài 20 (10/10)
                "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
                # Nhóm 1: Sai công thức (thiếu +1 trong range -> WRONG_ANSWER)
                "n = int(input())\ns = 0\nfor i in range(1, n):\n    s = s + i\nprint(s)\n",
                # Nhóm 2: Lỗi cú pháp (SYNTAX_ERROR)
                "n = int(input(\nprint(n)",
                # Nhóm 3: Dùng sum() vượt bài (ở chế độ warn mặc định -> vẫn 10/10 nhưng ast_pass=False)
                "n = int(input())\nprint(sum(range(1, n + 1)))\n",
            ]

            async def simulate_one_student(idx: int):
                sid = f"SV{idx:03d}"
                sname = f"Sinh viên {idx:02d}"
                t0 = time.perf_counter()

                # Bước A: Mở đề bài đồng thời
                r_get = await ac.get(f"/api/student/assignments/{code}")
                assert r_get.status_code == 200
                assert "solution_code" not in r_get.text

                # Bước B: Nộp bài đồng thời
                chosen_code = code_variants[idx % len(code_variants)]
                r_sub = await ac.post(
                    f"/api/student/assignments/{code}/submit",
                    json={
                        "student_name": sname,
                        "student_code": sid,
                        "worksheet_index": 0,
                        "code": chosen_code,
                    },
                )
                assert r_sub.status_code == 200, f"{sid} lỗi submit: {r_sub.text}"

                # Bước C: 15 sinh viên đầu đồng thời gửi thắc mắc trong lúc hệ thống đang chấm
                if idx <= 15:
                    r_q = await ac.post(
                        f"/api/student/assignments/{code}/questions",
                        json={
                            "student_name": sname,
                            "student_code": sid,
                            "worksheet_index": 0,
                            "question_text": f"Em {sid} hỏi về vòng lặp range(1, n+1)?",
                            "code_snapshot": chosen_code,
                        },
                    )
                    assert r_q.status_code == 200

                return time.perf_counter() - t0, r_sub.json()

            t_all = time.perf_counter()
            results = await asyncio.gather(*(simulate_one_student(i) for i in range(1, 61)))
            elapsed_all = time.perf_counter() - t_all

            latencies = sorted(lat for lat, _ in results)
            p50 = latencies[len(latencies) // 2]
            p95 = latencies[int(len(latencies) * 0.95) - 1]

            dash_resp = await ac.get(f"/api/assignments/{aid}")
            assert dash_resp.status_code == 200
            dash = dash_resp.json()
            assert dash["stats"]["n_submitted_students"] == 60
            assert dash["stats"]["n_submissions"] == 60
            assert dash["stats"]["n_open_questions"] == 15

            return {
                "students": 60,
                "elapsed_total_s": round(elapsed_all, 3),
                "p50_s": round(p50, 3),
                "p95_s": round(p95, 3),
                "verdicts": dash["stats"]["verdict_counts"],
            }

    metrics = asyncio.run(run_60_students())
    print("\nLOAD_60_METRICS:", json.dumps(metrics, ensure_ascii=False))
    # Cả 60 sinh viên nộp đồng thời phải hoàn tất gọn mà không có bất kỳ lỗi lock/timeout nào
    assert metrics["students"] == 60
    assert metrics["elapsed_total_s"] < 20.0, f"Quá chậm cho 60 SV: {json.dumps(metrics)}"


def test_delete_assignment_cascades_and_evicts_cache(classroom_app):
    client = TestClient(classroom_app)

    r_create = client.post(
        "/api/assignments",
        json={
            "title": "Đợt bài tập sẽ xoá",
            "class_name": "10A1",
            "target_bai": 20,
            "worksheets": [w.model_dump() for w in _sample_worksheets()],
        },
    )
    assert r_create.status_code == 200
    created = r_create.json()
    aid = created["id"]
    code = created["code"]

    # Gửi 1 bài nộp để kiểm tra ON DELETE CASCADE
    r_sub = client.post(
        f"/api/student/assignments/{code}/submit",
        json={
            "student_code": "SV01",
            "student_name": "Nguyễn An",
            "worksheet_index": 0,
            "code": "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n",
        },
    )
    assert r_sub.status_code == 200

    # Nạp cache công khai rồi xoá đợt bài tập
    assert client.get(f"/api/student/assignments/{code}").status_code == 200
    r_del = client.delete(f"/api/assignments/{aid}")
    assert r_del.status_code == 200
    assert r_del.json() == {"deleted": True, "id": aid}

    # Sau khi xoá: dashboard, mã công khai và danh sách đều không còn đợt bài này
    assert client.get(f"/api/assignments/{aid}").status_code == 404
    assert client.get(f"/api/student/assignments/{code}").status_code == 404
    assert all(it["id"] != aid for it in client.get("/api/assignments").json()["items"])


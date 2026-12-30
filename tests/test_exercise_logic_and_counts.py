"""Kiểm thử chuyên sâu: Chống lộ đáp án, chống nộp code mẫu/hardcode & Tuỳ chỉnh số lượng bài tập theo mức độ."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("fastapi")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.api.classroom_routes import build_classroom_router  # noqa: E402
from src.classroom.exercise_pool import load_bank_worksheets, prepare_worksheets_by_counts  # noqa: E402
from src.classroom.grader import ClassroomGrader  # noqa: E402
from src.classroom.store import ClassroomStore  # noqa: E402
from src.schemas import TestCase, WorksheetItem  # noqa: E402
from src.tools.ast_guard import SyllabusGuard, worksheet_label  # noqa: E402
from src.tools.code_sandbox import verify_worksheet  # noqa: E402


@pytest.fixture()
def cls_env(tmp_path):
    store = ClassroomStore(db_path=tmp_path / "exercise_logic.sqlite")
    grader = ClassroomGrader(max_workers=4)
    router, _, _ = build_classroom_router(store=store, grader=grader)
    app = FastAPI()
    app.include_router(router)
    return TestClient(app), store


def test_leaked_starter_code_is_sanitized_on_create_and_legacy_read(cls_env):
    """Nếu LLM vô tình đặt lời giải hoàn chỉnh vào `starter_code`, hệ thống tự thu gọn về khung sườn."""
    client, store = cls_env
    sol = "n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s = s + i\nprint(s)\n"
    leaked_ws = WorksheetItem(
        tier="Đạt chuẩn",
        bloom_level="Vận dụng",
        prompt_text="Nhập n, tính tổng từ 1 đến n.",
        starter_code=sol,  # Lỗi phổ biến của LLM: starter_code y hệt solution_code!
        solution_code=sol,
        test_cases=[
            TestCase(stdin_data="5", expected_stdout="15", is_edge_case=False),
            TestCase(stdin_data="10", expected_stdout="55", is_edge_case=False),
        ],
    )

    resp = client.post(
        "/api/assignments",
        json={"title": "Test lọc lộ lời giải", "target_bai": 20, "worksheets": [leaked_ws.model_dump()]},
    )
    assert resp.status_code == 200
    code = resp.json()["code"]

    pub = client.get(f"/api/student/assignments/{code}").json()
    ws_pub = pub["worksheets"][0]
    # 1. Starter code không còn chứa vòng lặp tính tổng hoàn chỉnh
    assert "for i in range(1, n + 1):" not in ws_pub["starter_code"]
    assert "n = int(input())" in ws_pub["starter_code"]
    # 2. Dù cả 2 test đều quên gắn is_edge_case=True, hệ thống tự động ẩn ít nhất 1 test chấm điểm
    assert ws_pub["hidden_test_cases"] == 1
    assert len(ws_pub["public_test_cases"]) == 1

    # 3. Kể cả bản ghi cũ đã lưu trong SQLite bị lộ starter_code == solution_code cũng được lọc khi SV mở đề
    with store._write_lock, store._connect() as conn:
        conn.execute(
            "UPDATE assignments SET worksheets_json = ? WHERE code = ?",
            (json.dumps([leaked_ws.model_dump()], ensure_ascii=False), code),
        )
    store._invalidate_cache(code)
    pub_legacy = client.get(f"/api/student/assignments/{code}").json()
    assert "for i in range(1, n + 1):" not in pub_legacy["worksheets"][0]["starter_code"]


def test_untouched_starter_and_placeholder_submissions_never_pass(cls_env):
    """Sinh viên không sửa code khung (kể cả bài Nâng cao có sẵn code lỗi qua được test thường) phải bị 0 điểm."""
    client, _ = cls_env
    b20_bank = [w.model_dump() for w in load_bank_worksheets(20)]
    created = client.post("/api/assignments", json={"target_bai": 20, "worksheets": b20_bank}).json()
    code = created["code"]
    pub = client.get(f"/api/student/assignments/{code}").json()

    # Mức 0 (Cơ bản - còn `___`), Mức 1 (Đạt chuẩn - chỉ có khung), Mức 2 (Nâng cao - code lỗi từng ăn 2/5 test = 4 điểm!)
    for idx in range(3):
        starter = pub["worksheets"][idx]["starter_code"]
        sub = client.post(
            f"/api/student/assignments/{code}/submit",
            json={"student_name": "SV Lười", "student_code": "SV_LAZY", "worksheet_index": idx, "code": starter},
        ).json()
        assert sub["verdict"] == "INCOMPLETE", f"Phiếu {idx} không được chấm đậu khi giữ nguyên starter_code"
        assert sub["auto_score"] == 0.0
        assert sub["passed_count"] == 0

        # Thêm dòng comment giả vờ sửa nhưng logic giữ nguyên -> vẫn phải bị chặn INCOMPLETE 0.0!
        sub_comment = client.post(
            f"/api/student/assignments/{code}/submit",
            json={
                "student_name": "SV Lười",
                "student_code": "SV_LAZY",
                "worksheet_index": idx,
                "code": starter + "\n# Em nộp bài ạ\n",
            },
        ).json()
        assert sub_comment["verdict"] == "INCOMPLETE" and sub_comment["auto_score"] == 0.0


def test_no_input_exercises_hide_answers_and_block_hardcoding(cls_env):
    """Bài 16–17 không có input(): ẩn toàn bộ output mẫu và chặn `print()` cứng kết quả."""
    client, _ = cls_env
    b16_bank = [w.model_dump() for w in load_bank_worksheets(16)]
    b17_bank = [w.model_dump() for w in load_bank_worksheets(17)]
    created = client.post(
        "/api/assignments",
        json={"target_bai": 17, "worksheets": [b16_bank[0], b17_bank[0]]},
    ).json()
    code = created["code"]

    pub = client.get(f"/api/student/assignments/{code}").json()
    # Không lộ expected_stdout ra bảng Test mẫu của sinh viên
    assert pub["worksheets"][0]["public_test_cases"] == []
    assert pub["worksheets"][0]["hidden_test_cases"] == 3
    assert "3\n2" not in json.dumps(pub, ensure_ascii=False)
    assert "8 3" not in json.dumps(pub, ensure_ascii=False)

    # SV cố tình in cứng `print(3); print(2)` ở Bài 16 Cơ bản -> 0 điểm WRONG_ANSWER
    cheat_16 = client.post(
        f"/api/student/assignments/{code}/submit",
        json={"student_name": "SV Hardcode", "student_code": "SV_HC", "worksheet_index": 0, "code": "print(3)\nprint(2)\n"},
    ).json()
    assert cheat_16["verdict"] == "WRONG_ANSWER" and cheat_16["auto_score"] == 0.0

    # SV viết đúng biểu thức `17 // 5` và `17 % 5` -> 10/10 ACCEPTED
    legit_16 = client.post(
        f"/api/student/assignments/{code}/submit",
        json={
            "student_name": "SV Chăm",
            "student_code": "SV_GOOD",
            "worksheet_index": 0,
            "code": "print(17 // 5)\nprint(17 % 5)\n",
        },
    ).json()
    assert legit_16["verdict"] == "ACCEPTED" and legit_16["auto_score"] == 10.0

    # SV gian lận gán thẳng hằng số `a, b = 8, 3` ở Bài 17 Cơ bản -> 0 điểm WRONG_ANSWER
    cheat_17 = client.post(
        f"/api/student/assignments/{code}/submit",
        json={
            "student_name": "SV Hardcode",
            "student_code": "SV_HC",
            "worksheet_index": 1,
            "code": "a, b = 3, 8\na, b = 8, 3\nprint(a, b)\n",
        },
    ).json()
    assert cheat_17["verdict"] == "WRONG_ANSWER" and cheat_17["auto_score"] == 0.0

    # SV hoán đổi biến thật sự `a, b = b, a` -> 10/10 ACCEPTED
    legit_17 = client.post(
        f"/api/student/assignments/{code}/submit",
        json={
            "student_name": "SV Chăm",
            "student_code": "SV_GOOD",
            "worksheet_index": 1,
            "code": "a, b = 3, 8\na, b = b, a\nprint(a, b)\n",
        },
    ).json()
    assert legit_17["verdict"] == "ACCEPTED" and legit_17["auto_score"] == 10.0


def test_input_driven_exercise_blocks_constant_print_guessing(cls_env):
    """Bài có input() (VD Chẵn / Lẻ): in cứng `print('Chẵn')` không đọc input() không được ăn điểm lẻ."""
    client, _ = cls_env
    b19_bank = [w.model_dump() for w in load_bank_worksheets(19)]
    created = client.post("/api/assignments", json={"target_bai": 19, "worksheets": [b19_bank[0]]}).json()
    code = created["code"]

    guess = client.post(
        f"/api/student/assignments/{code}/submit",
        json={"student_name": "SV Đoán Mò", "student_code": "SV_GUESS", "worksheet_index": 0, "code": 'print("Chẵn")\n'},
    ).json()
    assert guess["verdict"] == "WRONG_ANSWER"
    assert guess["auto_score"] == 0.0
    assert guess["passed_count"] == 0


def test_custom_exercise_counts_per_tier_and_large_assignment(cls_env):
    """Giảng viên tuỳ chỉnh số lượng bài ở từng mức độ (VD: 2 Cơ bản + 3 Đạt chuẩn + 1 Nâng cao, hoặc > 20 bài)."""
    client, _ = cls_env

    prep = client.post(
        "/api/assignments/prepare-worksheets",
        json={"target_bai": 20, "basic_count": 2, "standard_count": 3, "advanced_count": 1},
    )
    assert prep.status_code == 200
    pdata = prep.json()
    assert pdata["counts"] == {"basic": 2, "standard": 3, "advanced": 1, "total": 6}
    tiers = [w["tier"] for w in pdata["worksheets"]]
    assert tiers == ["Cơ bản 1", "Cơ bản 2", "Đạt chuẩn 1", "Đạt chuẩn 2", "Đạt chuẩn 3", "Nâng cao"]
    # Đảm bảo cả 6 bài đều khác đề nhau
    assert len({w["prompt_text"] for w in pdata["worksheets"]}) == 6

    # Thử nghiệm mức 0 ở Cơ bản & Nâng cao (chỉ giao 4 bài Đạt chuẩn)
    prep_std_only = client.post(
        "/api/assignments/prepare-worksheets",
        json={"target_bai": 19, "basic_count": 0, "standard_count": 4, "advanced_count": 0},
    ).json()
    assert [w["tier"] for w in prep_std_only["worksheets"]] == ["Đạt chuẩn 1", "Đạt chuẩn 2", "Đạt chuẩn 3", "Đạt chuẩn 4"]

    # Tạo đợt bài tập lớn 24 bài (8 + 8 + 8) vượt mốc cũ le=20 và nộp bài ở phiếu thứ 24 (index = 23)
    big_prep = client.post(
        "/api/assignments/prepare-worksheets",
        json={"target_bai": 18, "basic_count": 8, "standard_count": 8, "advanced_count": 8},
    ).json()
    assert len(big_prep["worksheets"]) == 24
    big_assign = client.post(
        "/api/assignments",
        json={"title": "Đợt bài tập lớn 24 bài", "target_bai": 18, "worksheets": big_prep["worksheets"]},
    ).json()
    sol_23 = big_prep["worksheets"][23]["solution_code"]
    sub_23 = client.post(
        f"/api/student/assignments/{big_assign['code']}/submit",
        json={"student_name": "SV Chăm", "student_code": "SV24", "worksheet_index": 23, "code": sol_23},
    )
    assert sub_23.status_code == 200
    assert sub_23.json()["verdict"] == "ACCEPTED" and sub_23.json()["auto_score"] == 10.0


@pytest.mark.parametrize("bai", list(range(16, 30)))
def test_all_14_lessons_pool_variants_pass_strict_ast_and_sandbox(bai):
    """Kiểm định toàn bộ 14 bài (Bài 16–29) khi sinh 2 Cơ bản + 2 Đạt chuẩn + 2 Nâng cao = 6 bài/bài học."""
    guard = SyllabusGuard.from_file(strict=True)
    res = prepare_worksheets_by_counts(
        target_bai=bai,
        basic_count=2,
        standard_count=2,
        advanced_count=2,
        llm=None,
    )
    items = [WorksheetItem.model_validate(w) for w in res["worksheets"]]
    assert len(items) == 6
    for ws in items:
        g = guard.check_code(ws.solution_code, bai, worksheet_label(ws.tier))
        assert g.errors == [], f"Bài {bai} ({ws.tier}) lỗi AST: {g.messages()}"
        assert g.warnings == [], f"Bài {bai} ({ws.tier}) cảnh báo AST: {[w.message for w in g.warnings]}"
        sb = verify_worksheet(ws)
        assert sb.passed, f"Bài {bai} ({ws.tier}) lỗi Sandbox: {sb.failure_messages()}"
        assert ws.starter_code.strip() != ws.solution_code.strip()

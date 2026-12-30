"""Integration tests for ported features on manh: PDF service, Class Profiles, General Mode, Bloom & Personas."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from src.classroom.store import ClassroomStore
from src.rag.pdf_service import PDFDocumentService, detect_mojibake_ratio
from src.utils.docx_exporter import export_lesson_docx


def _make_sample_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_pdf_service_mojibake_and_upload_lifecycle(tmp_path: Path):
    assert detect_mojibake_ratio("Bài 20: Câu lệnh lặp for trong Python.") == 0.0
    assert detect_mojibake_ratio("ЖЯФЩШЪЫЭЮЯ\ufffd\ufffd\ue001") > 0.5

    svc = PDFDocumentService(base_dir=tmp_path / "uploads")
    pdf_bytes = _make_sample_pdf_bytes()
    summary = svc.ingest_uploaded_pdf(
        pdf_bytes,
        filename="bai_giang_demo.pdf",
        title="Bài giảng An toàn thông tin",
        owner_teacher_id=1,
    )
    assert summary.material_id.startswith("mat_")
    assert summary.page_count == 1

    # Teacher 1 sees it; Teacher 2 does not
    m1 = [m for m in svc.list_materials(teacher_id=1) if m["source_type"] == "upload"]
    m2 = [m for m in svc.list_materials(teacher_id=2) if m["source_type"] == "upload"]
    assert len(m1) == 1
    assert len(m2) == 0

    assert svc.delete_material(summary.material_id, teacher_id=2) is False
    assert svc.delete_material(summary.material_id, teacher_id=1) is True
    assert svc.get_material_detail(summary.material_id, teacher_id=1) is None


def test_class_profiles_store_isolation_and_defaults(tmp_path: Path):
    store = ClassroomStore(tmp_path / "cls.sqlite")
    t1 = store.register_teacher("gv_one", "Giảng viên Một", "Pass123456")
    t2 = store.register_teacher("gv_two", "Giảng viên Hai", "Pass123456")

    p1 = store.list_class_profiles(owner_teacher_id=t1["id"])
    assert len(p1) == 3

    created = store.create_class_profile(
        {"name": "10A9 Custom", "basic_ratio": 0.4, "standard_ratio": 0.4, "advanced_ratio": 0.2},
        owner_teacher_id=t1["id"],
    )
    assert created["name"] == "10A9 Custom"
    assert store.get_class_profile(created["id"], owner_teacher_id=t2["id"]) is None
    assert store.delete_class_profile(created["id"], owner_teacher_id=t2["id"]) is False
    assert store.delete_class_profile(created["id"], owner_teacher_id=t1["id"]) is True


def test_api_profiles_materials_and_general_lesson_export(tmp_path: Path, monkeypatch):
    import src.api.main as api_main

    temp_store = ClassroomStore(tmp_path / "api_test.sqlite")
    temp_pdf = PDFDocumentService(base_dir=tmp_path / "uploads")
    monkeypatch.setattr(api_main, "CLASSROOM_STORE", temp_store)
    monkeypatch.setattr(api_main, "PDF_SERVICE", temp_pdf)
    monkeypatch.setattr(api_main, "AUTH_REQUIRED", False)

    client = TestClient(api_main.app)

    # 1. Class profiles CRUD
    r_list = client.get("/api/profiles")
    assert r_list.status_code == 200
    assert len(r_list.json()["items"]) == 3

    r_bad = client.post(
        "/api/profiles",
        json={"name": "Bad", "basic_ratio": 0.5, "standard_ratio": 0.5, "advanced_ratio": 0.5},
    )
    assert r_bad.status_code == 422

    r_new = client.post(
        "/api/profiles",
        json={"name": "10A5 Thực hành", "basic_ratio": 0.25, "standard_ratio": 0.5, "advanced_ratio": 0.25},
    )
    assert r_new.status_code == 201
    pid = r_new.json()["id"]
    assert client.delete(f"/api/profiles/{pid}").status_code == 200

    # 2. PDF upload via JSON base64 AND multipart
    pdf_bytes = _make_sample_pdf_bytes()
    r_up_json = client.post(
        "/api/materials/upload",
        json={
            "filename": "an_toan_mang.pdf",
            "title": "An toàn thông tin trên mạng",
            "lesson_mode": "general",
            "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        },
    )
    assert r_up_json.status_code == 201
    mid1 = r_up_json.json()["material_id"]

    r_up_mp = client.post(
        "/api/materials/upload",
        files={"file": ("tailieu.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Tài liệu Multipart", "lesson_mode": "general"},
    )
    assert r_up_mp.status_code == 201
    mid2 = r_up_mp.json()["material_id"]

    # 3. Run general lesson mode (bypass HITL) and verify Bloom + Personas + DOCX/MD export
    events: list[tuple[str, dict]] = []
    with client.stream(
        "POST",
        "/api/lesson/start",
        json={
            "target_bai": 0,
            "topic_name": "An toàn thông tin trên mạng",
            "scope_mode": "45m_theory",
            "target_minutes": 45,
            "basic_ratio": 0.3,
            "standard_ratio": 0.5,
            "advanced_ratio": 0.2,
            "bypass_hitl": True,
            "lesson_mode": "general",
            "enable_simulation": True,
            "custom_material_ids": [mid1],
            "class_profile_name": "10A1 — Đại trà",
        },
    ) as resp:
        assert resp.status_code == 200
        buf = ""
        for chunk in resp.iter_text():
            buf += chunk
            while "\n\n" in buf:
                blk, buf = buf.split("\n\n", 1)
                ev_map = dict(line.split(": ", 1) for line in blk.splitlines() if ": " in line)
                if "event" in ev_map and "data" in ev_map:
                    events.append((ev_map["event"], json.loads(ev_map["data"])))

    final_ev = next((d for name, d in events if name == "final"), None)
    assert final_ev is not None
    assert final_ev["critic_report"]["is_passed"] is True
    assert final_ev["critic_report"]["bloom_metrics"] is not None
    assert len(final_ev["critic_report"]["persona_feedback"]) == 3

    tid = final_ev["thread_id"]
    r_docx = client.get(f"/api/lesson/{tid}/export")
    assert r_docx.status_code == 200
    assert r_docx.content[:2] == b"PK"

    r_md = client.get(f"/api/lesson/{tid}/export?format=md")
    assert r_md.status_code == 200
    assert "Phân tích thang tư duy Bloom" in r_md.text

    r_pdf = client.get(f"/api/lesson/{tid}/export?format=pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.content[:4] == b"%PDF"

    r_json = client.get(f"/api/lesson/{tid}/export?format=json")
    assert r_json.status_code == 200
    assert r_json.json()["plan"]["activities"]

    # Cleanup
    assert client.delete(f"/api/materials/{mid1}").status_code == 200
    assert client.delete(f"/api/materials/{mid2}").status_code == 200

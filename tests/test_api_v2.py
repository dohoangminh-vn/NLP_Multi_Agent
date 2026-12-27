"""Integration tests for lean FastAPI v2 endpoints (offline mode, isolated temp SQLite & uploads)."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from src.api import main as api_main
from src.rag.pdf_service import PDFDocumentService
from src.storage.workspace_store import WorkspaceStore


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    ev_name = ""
    data_lines: list[str] = []
    for line in text.splitlines() + [""]:
        if line.startswith("event:"):
            ev_name = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].strip())
        elif not line and ev_name:
            events.append((ev_name, json.loads("\n".join(data_lines) or "{}")))
            ev_name, data_lines = "", []
    return events


def test_full_api_v2_offline_workflow(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(api_main, "STORE", WorkspaceStore(tmp_path / "test.sqlite"))
    monkeypatch.setattr(api_main, "PDF_SERVICE", PDFDocumentService(base_dir=tmp_path / "uploads"))
    client = TestClient(api_main.app)

    # 1. Health, meta, dashboard
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/meta").json()
    assert len(meta["lessons"]) == 14 and len(meta["bloom_levels"]) == 6
    assert client.get("/api/dashboard/summary").json()["total_lessons"] == 0

    # 2. Profiles CRUD
    p = client.post("/api/profiles", json={
        "name": "10A5 Demo", "basic_ratio": 0.5, "standard_ratio": 0.4, "advanced_ratio": 0.1,
    })
    assert p.status_code == 201
    pid = p.json()["id"]
    assert client.patch(f"/api/profiles/{pid}", json={"notes": "Cần trace kỹ"}).status_code == 200
    assert client.post("/api/profiles", json={
        "name": "Bad", "basic_ratio": 0.5, "standard_ratio": 0.5, "advanced_ratio": 0.5,
    }).status_code == 422

    # 3. Lesson start -> HITL pause -> resume -> persisted history
    start_resp = client.post("/api/lesson/start", json={
        "target_bai": 20, "scope_mode": "45m_theory", "basic_ratio": 0.5, "standard_ratio": 0.4,
        "advanced_ratio": 0.1, "class_profile_name": "10A5 Demo", "bypass_hitl": False,
    })
    assert start_resp.status_code == 200
    evs = _parse_sse(start_resp.text)
    hitl = dict(evs).get("hitl_required")
    assert hitl is not None
    tid = hitl["thread_id"]
    outline = hitl["outline"]

    res_resp = client.post("/api/lesson/resume", json={"thread_id": tid, "outline": outline})
    assert res_resp.status_code == 200
    evs2 = _parse_sse(res_resp.text)
    nodes_seen = [d.get("node") for e, d in evs2 if e == "node_end"]
    assert "classroom_simulator" in nodes_seen
    final = dict(evs2)["final"]
    assert final["version"] == 1
    assert final["critic_report"]["bloom_metrics"] is not None
    lesson_id = final["saved_lesson_id"]

    # 4. Duplicate check predicts v2
    chk = client.get("/api/lessons/check-existing?bai=20&profile=10A5%20Demo&mode=45m_theory").json()
    assert chk["exists"] is True and chk["next_version"] == 2

    # 5. Export DOCX / MD / JSON from saved history
    docx_resp = client.get(f"/api/lesson/{lesson_id}/export?format=docx")
    assert docx_resp.status_code == 200
    assert zipfile.is_zipfile(io.BytesIO(docx_resp.content))
    md_resp = client.get(f"/api/lesson/{lesson_id}/export?format=md")
    assert md_resp.status_code == 200 and "PHÂN TÍCH THANG TƯ DUY BLOOM" in md_resp.text
    assert client.get(f"/api/lesson/{lesson_id}/export?format=json").status_code == 200

    # 6. Upload PDF + corpus inspect
    w = PdfWriter()
    w.add_blank_page(width=300, height=400)
    buf = io.BytesIO()
    w.write(buf)
    up = client.post(
        "/api/materials/upload",
        files={"file": ("de_cuong.pdf", buf.getvalue(), "application/pdf")},
        data={"title": "Đề cương test", "category": "Đề cương", "lesson_mode": "general"},
    )
    assert up.status_code == 201
    mid = up.json()["material_id"]
    assert client.get("/api/materials/lesson/20").json()["text_chunks_count"] > 0
    assert client.delete(f"/api/materials/{mid}").status_code == 200

    # 7. Chat & Settings
    c_resp = client.post("/api/chat", json={"message": "/tracnghiem 2 câu", "target_bai": 20, "lesson_id": lesson_id})
    assert c_resp.status_code == 200 and c_resp.json()["generated_quiz"] is not None
    assert client.patch("/api/settings", json={"school_name": "THPT Demo", "teacher_name": "Cô Lan"}).json()["school_name"] == "THPT Demo"

    # 8. Cleanup
    assert client.delete(f"/api/lessons/{lesson_id}").status_code == 200
    assert client.delete(f"/api/profiles/{pid}").status_code == 200

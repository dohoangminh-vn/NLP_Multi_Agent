"""FastAPI backend: luồng soạn giáo án SSE, duyệt khung hoạt động, Trợ lý AI và xuất PDF/DOCX/MD/JSON.

Khởi chạy máy chủ:
    uvicorn src.api.main:app --reload --port 8000        # mở http://localhost:8000

Cấu hình biến môi trường:
    - LLM_PROVIDER + LLM_MODEL: gọi LLM thật (xem src/utils/llm.py). Để trống → chế độ OFFLINE.
    - CHECKPOINT_DB: đường dẫn SQLite lưu phiên (mặc định lưu trên RAM qua MemorySaver).
    - CORS_ORIGINS: danh sách origin phân tách dấu phẩy (mặc định "*").

Ghi cache 1 phiên chạy thật để demo offline (phòng mất mạng / rate-limit):
    LLM_PROVIDER=... LLM_MODEL=... python -m src.api.main record --bai 20 --mode 90m_full --name bai20_real
    → lưu vào tests/mocks/demo_cache/bai20_real.json
    → phát lại qua GET /api/demo/stream?scenario=bai20_real
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import importlib.util
import json
import os
import re
import sys
import time
import uuid
from email.parser import BytesParser
from email.policy import default as email_policy_default
from pathlib import Path
from typing import Any, AsyncIterator, Iterator, List, Literal, Optional, Sequence, Tuple
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, Field

from src.agents.chatbot import LessonChatbot, classify_intent_rules
from src.api.auth_routes import build_auth_router, get_current_teacher, require_teacher
from src.api.classroom_routes import build_classroom_router
from src.graph.workflow import NODE_LABELS, build_graph, sqlite_checkpointer, thread_config
from src.rag.pdf_service import PDFDocumentService
from src.schemas import CriticReport, LessonOutline, LessonPlan5512, LessonRequest
from src.tools.ast_guard import ROOT, SyllabusRules
from src.tools.code_sandbox import verify_plan

# ---------------------------------------------------------------------------
# Hằng số & Đường dẫn
# ---------------------------------------------------------------------------

MOCK_STREAM = ROOT / "tests" / "mocks" / "sse_stream_bai20.json"
MOCK_REQUEST = ROOT / "tests" / "mocks" / "request.json"
MOCK_THREAD = "mock-bai20"
DEMO_CACHE = ROOT / "tests" / "mocks" / "demo_cache"
FIGURES_DIR = ROOT / "data" / "processed" / "figures"
FRONTEND = ROOT / "frontend"

RATIO_TOLERANCE = 0.011
SAFE_SCENARIO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}

SCOPE_MODES = [
    {"value": "45m_theory", "label": "45p Lý thuyết", "minutes": 45},
    {"value": "45m_practice", "label": "45p Thực hành", "minutes": 45},
    {"value": "90m_full", "label": "90p Trọn bài", "minutes": 90},
]


# ---------------------------------------------------------------------------
# Khởi tạo LLM, Graph & FastAPI App
# ---------------------------------------------------------------------------


def _make_llm() -> Tuple[Any, str]:
    if not os.environ.get("LLM_MODEL"):
        return None, "offline"
    from src.utils.llm import llm_from_env

    llm = llm_from_env()
    return llm, llm.model_name


def _make_checkpointer() -> Any:
    db_path = os.environ.get("CHECKPOINT_DB", "").strip()
    if not db_path:
        return "memory"
    try:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        return sqlite_checkpointer(db_path)
    except Exception:
        return "memory"


def _parse_cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", "*").strip()
    return [o.strip() for o in raw.split(",") if o.strip()] or ["*"]


from src.utils.llm import load_local_env

load_local_env()
LLM, LLM_NAME = _make_llm()
GRAPH = build_graph(llm=LLM, checkpointer=_make_checkpointer())
CHATBOT = LessonChatbot(llm=LLM)
PDF_SERVICE = PDFDocumentService()
_HAS_MULTIPART = (
    importlib.util.find_spec("multipart") is not None
    or importlib.util.find_spec("python_multipart") is not None
)
AUTH_REQUIRED = os.environ.get("AUTH_REQUIRED", "1").strip().lower() not in ("0", "false", "no")
_THREAD_OWNERS: dict[str, int] = {}

app = FastAPI(title="Multi-Agent Giáo án Tin học 10", version="1.0")


def _auth_teacher(request: Request) -> Optional[dict]:
    if AUTH_REQUIRED:
        return require_teacher(request, CLASSROOM_STORE)
    return get_current_teacher(request, CLASSROOM_STORE)


def _check_thread_owner(thread_id: str, teacher_id: Optional[int]) -> bool:
    if teacher_id is None:
        return True
    owner = _THREAD_OWNERS.get(thread_id)
    return owner is None or owner == teacher_id
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_origins(),
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


class ResumeBody(BaseModel):
    thread_id: str
    outline: LessonOutline


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field("", max_length=4000)


class ChatBody(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    target_bai: Optional[int] = Field(None, ge=0, le=34)
    thread_id: Optional[str] = None
    chat_thread_id: Optional[str] = None
    assignment_id: Optional[int] = None
    scope_all: bool = False
    command: Optional[str] = None
    material_ids: List[str] = Field(default_factory=list, max_length=12)
    source_mode: Literal["pdf_only", "hybrid", "sgk_only"] = "hybrid"
    history: List[ChatTurn] = Field(default_factory=list, max_length=20)


class CreateChatThreadBody(BaseModel):
    title: str = Field("Hội thoại mới", max_length=120)
    target_bai: int = Field(20, ge=0, le=34)
    scope_all: bool = False
    lesson_thread_id: Optional[str] = None
    assignment_id: Optional[int] = None
    material_ids: List[str] = Field(default_factory=list, max_length=12)
    source_mode: Literal["pdf_only", "hybrid", "sgk_only"] = "hybrid"


class UpdateChatThreadBody(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=120)
    target_bai: Optional[int] = Field(None, ge=0, le=34)
    scope_all: Optional[bool] = None
    material_ids: Optional[List[str]] = Field(None, max_length=12)
    source_mode: Optional[Literal["pdf_only", "hybrid", "sgk_only"]] = None


class ClassProfileBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    grade: str = Field("10", max_length=20)
    basic_ratio: float = Field(0.3, ge=0.0, le=1.0)
    standard_ratio: float = Field(0.5, ge=0.0, le=1.0)
    advanced_ratio: float = Field(0.2, ge=0.0, le=1.0)
    lab_constraints: str = Field("", max_length=300)
    notes: str = Field("", max_length=500)
    is_default: bool = False


class ClassProfilePatchBody(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    grade: Optional[str] = Field(None, max_length=20)
    basic_ratio: Optional[float] = Field(None, ge=0.0, le=1.0)
    standard_ratio: Optional[float] = Field(None, ge=0.0, le=1.0)
    advanced_ratio: Optional[float] = Field(None, ge=0.0, le=1.0)
    lab_constraints: Optional[str] = Field(None, max_length=300)
    notes: Optional[str] = Field(None, max_length=500)
    is_default: Optional[bool] = None


# ---------------------------------------------------------------------------
# Tiện ích định dạng SSE & Tóm tắt trạng thái Node
# ---------------------------------------------------------------------------


def sse(event: str, data: Any) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


def _dump(value: Any) -> Any:
    return value.model_dump() if hasattr(value, "model_dump") else value


def _parse_json_dict(raw: Any) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        return {}


def _node_label(node: str, values: Optional[dict] = None) -> str:
    base = NODE_LABELS.get(node, node)
    if node == "detail_designer" and values and int(values.get("iteration", 0) or 0) > 0:
        return f"{base} (Revision Mode)"
    return base


def _node_summary(node: str, upd: dict, values: dict) -> dict:
    if node == "retriever":
        chunks = [_dump(c) for c in upd.get("retrieved_chunks", [])]
        meta = _parse_json_dict(upd.get("retrieval_meta"))
        return {"n_chunks": len(chunks), "chunks": chunks, "rewrites": meta.get("rewrites", 0)}
    if node == "profiler":
        return {"profile": _parse_json_dict(upd.get("bloom_matrix_json"))}
    if node in ("outline_planner", "human_review"):
        return {"outline": _dump(upd.get("outline"))}
    if node == "detail_designer":
        plan = upd.get("draft_plan")
        iteration = int(values.get("iteration", 0) or 0)
        return {
            "iteration": iteration + 1,
            "n_activities": len(plan.activities) if plan else 0,
            "n_worksheets": len(plan.worksheets) if plan else 0,
            "revision": iteration > 0,
        }
    if node == "classroom_simulator":
        personas = [_dump(p) for p in (upd.get("persona_feedback") or [])]
        return {"n_personas": len(personas), "personas": personas}
    if node == "critic":
        return (upd.get("trace") or [{}])[-1]
    if node == "export":
        return {"ready": True}
    return {}


def _final_payload(thread_id: str, values: dict) -> dict:
    plan: Optional[LessonPlan5512] = values.get("draft_plan")
    req: LessonRequest = values["request"]
    should_verify = plan is not None and req.lesson_mode == "programming" and 16 <= req.target_bai <= 29
    return {
        "thread_id": thread_id,
        "plan": _dump(plan),
        "critic_report": _dump(values.get("critic_report")),
        "verification": verify_plan(plan, req.target_bai) if should_verify else [],
        "iterations": values.get("iteration", 0),
    }


def _stream_response(gen: Iterator[str] | AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(gen, media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------------------
# Kiểm tra hợp lệ đầu vào (Validation)
# ---------------------------------------------------------------------------


def _validate_start_request(req: LessonRequest) -> LessonRequest:
    ratios = (req.basic_ratio, req.standard_ratio, req.advanced_ratio)
    if any(r < 0.0 or r > 1.0 for r in ratios):
        raise HTTPException(422, "Mỗi tỉ lệ phân hoá phải nằm trong khoảng 0%–100%.")
    total = sum(ratios)
    if abs(total - 1.0) > RATIO_TOLERANCE:
        raise HTTPException(422, f"Tổng tỉ lệ 3 nhóm phải = 100% (hiện {total:.0%})")

    if req.lesson_mode == "programming" and not req.custom_material_ids and not (16 <= req.target_bai <= 29):
        raise HTTPException(422, "Chế độ lập trình (Chủ đề F) yêu cầu chọn Bài 16–29.")
    if req.lesson_mode == "general" and not req.custom_material_ids and not req.topic_name.strip() and not req.target_bai:
        raise HTTPException(422, "Chế độ Tổng quát / PDF cần nhập tên chủ đề hoặc chọn ít nhất 1 tài liệu PDF.")

    target_minutes = 90 if req.scope_mode == "90m_full" else 45
    topic_name = req.topic_name.strip()
    if not topic_name:
        if 16 <= req.target_bai <= 29:
            lesson_info = SyllabusRules.load().lesson(req.target_bai)
            topic_name = lesson_info["title"] if lesson_info else ""
        elif req.custom_material_ids:
            detail = PDF_SERVICE.get_material_detail(req.custom_material_ids[0])
            if detail and detail.get("material"):
                topic_name = str(detail["material"].get("title") or "")
        if not topic_name and req.target_bai:
            topic_name = f"Bài {req.target_bai}"

    return req.model_copy(update={"target_minutes": target_minutes, "topic_name": topic_name})


def _validate_resume_outline(outline: LessonOutline, target_minutes: int) -> LessonOutline:
    titles = [t.strip() for t in outline.activity_titles]
    minutes = list(outline.activity_minutes)

    if not titles or len(titles) != len(minutes):
        raise HTTPException(422, "Danh sách tên hoạt động và thời lượng không khớp hoặc đang trống.")
    if any(not t for t in titles):
        raise HTTPException(422, "Tên hoạt động không được để trống.")
    if any(m <= 0 for m in minutes):
        raise HTTPException(422, "Thời lượng của mỗi hoạt động phải là số nguyên dương.")
    if sum(minutes) != target_minutes:
        raise HTTPException(422, f"Tổng phút {sum(minutes)} ≠ {target_minutes}")

    return outline.model_copy(
        update={
            "objective_summary": outline.objective_summary.strip(),
            "activity_titles": titles,
            "activity_minutes": minutes,
            "worksheet_goals": [g.strip() for g in outline.worksheet_goals if g.strip()],
            "is_approved": True,
        }
    )


# ---------------------------------------------------------------------------
# Luồng chạy đồ thị LangGraph → SSE
# ---------------------------------------------------------------------------


def _run_graph_stream(thread_id: str, inputs: Optional[dict], teacher_id: Optional[int] = None) -> Iterator[str]:
    cfg = thread_config(thread_id)
    running: set[str] = set()  # đảm bảo mỗi node luôn phát đúng 1 cặp node_start / node_end

    def emit_start(node_name: str, state_values: Optional[dict] = None) -> str:
        if node_name not in running and node_name != "__interrupt__":
            running.add(node_name)
            return sse("node_start", {"node": node_name, "label": _node_label(node_name, state_values)})
        return ""

    try:
        if inputs is not None:
            yield sse("session", {"thread_id": thread_id, "llm": LLM_NAME})
            for initial_node in ("retriever", "profiler"):
                yield emit_start(initial_node)
        else:
            snap0 = GRAPH.get_state(cfg)
            for next_node in snap0.next:
                yield emit_start(next_node, snap0.values)

        for chunk in GRAPH.stream(inputs, cfg, stream_mode="updates"):
            for node, upd in chunk.items():
                if node == "__interrupt__":
                    continue
                upd = upd or {}
                state = GRAPH.get_state(cfg)
                summary = _node_summary(node, upd, state.values)

                started = emit_start(node, state.values)
                if started:
                    yield started
                if node == "critic":
                    yield sse("critic", summary)

                running.discard(node)
                yield sse("node_end", {"node": node, "label": _node_label(node, state.values), "summary": summary})

                for next_node in state.next:
                    # Checkpoint có thể chưa chốt ngay nên `next` đôi khi còn chứa chính `node` vừa xong
                    if next_node not in ("human_review", node):
                        nxt = emit_start(next_node, state.values)
                        if nxt:
                            yield nxt

        snap = GRAPH.get_state(cfg)
        if "human_review" in snap.next:
            values = snap.values
            yield sse(
                "hitl_required",
                {
                    "thread_id": thread_id,
                    "outline": _dump(values.get("outline")),
                    "target_minutes": values["request"].target_minutes,
                    "profile": _parse_json_dict(values.get("bloom_matrix_json")),
                },
            )
        elif not snap.next:
            payload = _final_payload(thread_id, snap.values)
            if teacher_id is not None and payload.get("plan"):
                try:
                    CLASSROOM_STORE.save_teacher_lesson(
                        thread_id=thread_id,
                        teacher_id=teacher_id,
                        request_dict=_dump(snap.values["request"]),
                        plan_dict=payload["plan"],
                        critic_dict=payload.get("critic_report"),
                        verification_list=payload.get("verification") or [],
                        iterations=int(payload.get("iterations") or 1),
                    )
                except Exception:
                    pass
            yield sse("final", payload)
            yield sse("done", {})
    except (GeneratorExit, asyncio.CancelledError):
        raise
    except Exception as exc:  # luôn gửi sự kiện lỗi về UI thay vì ngắt ngang stream
        yield sse("error", {"message": f"{type(exc).__name__}: {exc}"})


# ---------------------------------------------------------------------------
# Quản lý Demo Cache & Tra cứu dữ liệu xuất DOCX
# ---------------------------------------------------------------------------


def _resolve_scenario_path(scenario: str) -> Path:
    clean = scenario.strip()
    if not SAFE_SCENARIO_RE.match(clean):
        raise HTTPException(404, f"Không có cache demo '{scenario}'")
    base = DEMO_CACHE.resolve()
    target = (DEMO_CACHE / f"{clean}.json").resolve()
    if target.parent != base or not target.is_file():
        raise HTTPException(404, f"Không có cache demo '{scenario}'")
    return target


def _extract_cached_meta(stem: str, payload: dict) -> dict:
    events = payload.get("events") or []
    req = payload.get("request") if isinstance(payload.get("request"), dict) else {}
    thread_id = payload.get("thread_id")

    if not thread_id:
        session_ev = next((e["data"] for e in events if e.get("event") == "session" and isinstance(e.get("data"), dict)), {})
        thread_id = session_ev.get("thread_id")

    if not req:
        prof_ev = next(
            (
                e["data"].get("summary", {}).get("profile", {})
                for e in events
                if e.get("event") == "node_end" and isinstance(e.get("data"), dict) and e["data"].get("node") == "profiler"
            ),
            {},
        )
        if isinstance(prof_ev, dict) and prof_ev.get("target_bai"):
            req = {
                "target_bai": prof_ev.get("target_bai"),
                "scope_mode": prof_ev.get("scope_mode", "45m_theory"),
                "target_minutes": prof_ev.get("target_minutes", 45),
            }

    bai = req.get("target_bai")
    mode = req.get("scope_mode", "")
    reds = sum(
        1
        for e in events
        if e.get("event") == "critic" and isinstance(e.get("data"), dict) and e["data"].get("status") == "red"
    )
    label_parts = [stem]
    if bai:
        label_parts.append(f"Bài {bai}")
    if mode:
        mode_label = next((m["label"] for m in SCOPE_MODES if m["value"] == mode), mode)
        label_parts.append(mode_label)
    if reds:
        label_parts.append(f"{reds} vòng tự sửa")

    return {
        "id": stem,
        "label": " · ".join(label_parts),
        "bai": bai,
        "scope_mode": mode or None,
        "thread_id": thread_id,
        "red_rounds": reds,
        "note": payload.get("_note", ""),
        "mock": False,
    }


def _reconstruct_request_from_events(payload: dict, plan: LessonPlan5512) -> LessonRequest:
    if isinstance(payload.get("request"), dict):
        return LessonRequest.model_validate(payload["request"])

    events = payload.get("events") or []
    profile: dict = {}
    for ev in events:
        data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        if ev.get("event") == "node_end" and data.get("node") == "profiler":
            profile = data.get("summary", {}).get("profile") or {}
            break
        if ev.get("event") == "hitl_required" and isinstance(data.get("profile"), dict):
            profile = data["profile"]
            break

    bai = int(profile.get("target_bai") or 0)
    if not (16 <= bai <= 29):
        for act in plan.activities:
            for cit in act.citations:
                if 16 <= cit.bai_so <= 29:
                    bai = cit.bai_so
                    break
            if 16 <= bai <= 29:
                break
    bai = bai if 16 <= bai <= 29 else 20

    total_min = sum(a.duration_minutes for a in plan.activities) or int(profile.get("target_minutes") or 45)
    scope_mode = profile.get("scope_mode")
    if scope_mode not in ("45m_theory", "45m_practice", "90m_full"):
        scope_mode = "90m_full" if total_min >= 90 else "45m_practice"

    lesson_info = SyllabusRules.load().lesson(bai)
    title = lesson_info["title"] if lesson_info else ""
    return LessonRequest(
        target_bai=bai,
        topic_name=title,
        scope_mode=scope_mode,
        target_minutes=90 if scope_mode == "90m_full" else 45,
    )


def _find_cached_export(thread_id: str) -> Optional[Tuple[LessonRequest, LessonPlan5512]]:
    if thread_id == MOCK_THREAD and MOCK_STREAM.exists() and MOCK_REQUEST.exists():
        stream_data = json.loads(MOCK_STREAM.read_text(encoding="utf-8"))
        final = next((e["data"] for e in stream_data.get("events", []) if e.get("event") == "final"), None)
        if final and final.get("plan"):
            req = LessonRequest.model_validate(json.loads(MOCK_REQUEST.read_text(encoding="utf-8")))
            plan = LessonPlan5512.model_validate(final["plan"])
            return req, plan

    if not DEMO_CACHE.exists():
        return None

    for path in sorted(DEMO_CACHE.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        events = payload.get("events") or []
        final = next((e.get("data") for e in events if e.get("event") == "final" and isinstance(e.get("data"), dict)), None)
        if not final or not final.get("plan"):
            continue
        session = next((e.get("data") for e in events if e.get("event") == "session" and isinstance(e.get("data"), dict)), {})
        known_ids = {path.stem, payload.get("thread_id"), final.get("thread_id"), session.get("thread_id")}
        if thread_id in known_ids:
            plan = LessonPlan5512.model_validate(final["plan"])
            req = _reconstruct_request_from_events(payload, plan)
            return req, plan
    return None


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "llm": LLM_NAME, "auth_required": AUTH_REQUIRED}


@app.get("/api/meta")
def meta() -> dict:
    rules = SyllabusRules.load()
    lessons = [{"bai": l["bai"], "title": l["title"], "sgk_pages": l["sgk_pages"]} for l in rules.lessons]
    return {"lessons": lessons, "scope_modes": SCOPE_MODES}


@app.get("/api/demo/list")
def demo_list() -> dict:
    scenarios: list[str] = []
    items: list[dict] = [
        {
            "id": "",
            "label": "Bài 20 · Câu lệnh lặp for (Mock chuẩn Đỏ → Xanh)",
            "bai": 20,
            "scope_mode": "45m_practice",
            "thread_id": MOCK_THREAD,
            "red_rounds": 1,
            "note": "Kịch bản mẫu kiểm định AST/Sandbox bắt lỗi ở vòng 1 và tự sửa ở vòng 2.",
            "mock": True,
        }
    ]
    if DEMO_CACHE.exists():
        for path in sorted(DEMO_CACHE.glob("*.json")):
            scenarios.append(path.stem)
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                items.append(_extract_cached_meta(path.stem, payload))
            except Exception:
                items.append({"id": path.stem, "label": path.stem, "mock": False})
    return {"scenarios": scenarios, "items": items}


@app.post("/api/lesson/start")
def start(req: LessonRequest, request: Request) -> StreamingResponse:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    clean_req = _validate_start_request(req)
    thread_id = uuid.uuid4().hex[:12]
    if tid_owner is not None:
        _THREAD_OWNERS[thread_id] = tid_owner
    return _stream_response(
        _run_graph_stream(
            thread_id,
            {"request": clean_req, "iteration": 0, "trace": []},
            teacher_id=tid_owner,
        )
    )


@app.post("/api/lesson/resume")
def resume(body: ResumeBody, request: Request) -> StreamingResponse:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    if not _check_thread_owner(body.thread_id, tid_owner):
        raise HTTPException(404, "Không tìm thấy thread_id")
    cfg = thread_config(body.thread_id)
    snap = GRAPH.get_state(cfg)
    if not snap.values:
        raise HTTPException(404, "Không tìm thấy thread_id")
    if "human_review" not in snap.next:
        raise HTTPException(409, "Phiên này không ở trạng thái chờ duyệt")

    target = snap.values["request"].target_minutes
    clean_outline = _validate_resume_outline(body.outline, target)
    GRAPH.update_state(cfg, {"outline": clean_outline})
    return _stream_response(_run_graph_stream(body.thread_id, None, teacher_id=tid_owner))


@app.get("/api/chat/threads")
def list_chat_threads(request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    return {"items": CLASSROOM_STORE.list_chat_threads(owner_teacher_id=tid_owner)}


@app.post("/api/chat/threads")
def create_chat_thread(body: CreateChatThreadBody, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    return CLASSROOM_STORE.create_chat_thread(
        title=body.title,
        target_bai=body.target_bai,
        scope_all=body.scope_all,
        lesson_thread_id=body.lesson_thread_id,
        assignment_id=body.assignment_id,
        owner_teacher_id=tid_owner,
        material_ids=body.material_ids,
        source_mode=body.source_mode,
    )


@app.get("/api/chat/threads/{chat_thread_id}")
def get_chat_thread(chat_thread_id: str, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    thread = CLASSROOM_STORE.get_chat_thread(chat_thread_id, include_messages=True, owner_teacher_id=tid_owner)
    if not thread:
        raise HTTPException(404, "Không tìm thấy đoạn hội thoại")
    return thread


@app.patch("/api/chat/threads/{chat_thread_id}")
def update_chat_thread(chat_thread_id: str, body: UpdateChatThreadBody, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    updated = CLASSROOM_STORE.update_chat_thread(
        chat_thread_id,
        title=body.title,
        target_bai=body.target_bai,
        scope_all=body.scope_all,
        material_ids=body.material_ids,
        source_mode=body.source_mode,
        owner_teacher_id=tid_owner,
    )
    if not updated:
        raise HTTPException(404, "Không tìm thấy đoạn hội thoại")
    return updated


@app.delete("/api/chat/threads/{chat_thread_id}")
def delete_chat_thread(chat_thread_id: str, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    if not CLASSROOM_STORE.delete_chat_thread(chat_thread_id, owner_teacher_id=tid_owner):
        raise HTTPException(404, "Không tìm thấy đoạn hội thoại")
    return {"deleted": True, "id": chat_thread_id}


def _prepare_chat_context(body: ChatBody, http_request: Request) -> dict:
    teacher = _auth_teacher(http_request)
    tid_owner = teacher["id"] if teacher else None
    bai, request_obj, plan, critic_report, chunks = body.target_bai, None, None, None, []
    cfg = thread_config(body.thread_id) if body.thread_id else None
    in_graph = False
    blocked_edit = ""

    if body.thread_id == MOCK_THREAD:
        bai = bai if bai is not None else 20
        blocked_edit = "Phiên demo (mock) không sửa được giáo án. Hãy chạy một phiên thật rồi yêu cầu sửa."
        cached = _find_cached_export(MOCK_THREAD)
        if cached:
            request_obj, plan = cached
    elif body.thread_id:
        snap = GRAPH.get_state(cfg) if _check_thread_owner(body.thread_id, tid_owner) else None
        if snap and snap.values:
            in_graph = True
            request_obj = snap.values["request"]
            bai = request_obj.target_bai
            if not snap.next and snap.values.get("draft_plan") is not None:
                plan = snap.values["draft_plan"]
                critic_report = snap.values.get("critic_report")
                chunks = list(snap.values.get("retrieved_chunks") or [])
            else:
                blocked_edit = "Giáo án chưa sinh xong (đang chạy hoặc chờ duyệt khung), nên chưa sửa được. Câu hỏi kiến thức vẫn trả lời được."
        else:
            saved = CLASSROOM_STORE.get_teacher_lesson(body.thread_id, teacher_id=tid_owner)
            if saved and saved.get("plan"):
                request_obj = LessonRequest.model_validate(saved["request"])
                plan = LessonPlan5512.model_validate(saved["plan"])
                if saved.get("critic_report"):
                    try:
                        critic_report = CriticReport.model_validate(saved["critic_report"])
                    except Exception:
                        critic_report = None
                bai = request_obj.target_bai
            else:
                cached = _find_cached_export(body.thread_id)
                if cached:
                    request_obj, plan = cached
                    bai = request_obj.target_bai
                    blocked_edit = "Phiên demo phát lại từ cache không sửa được trực tiếp. Hãy chạy một phiên thật để sửa."
                else:
                    raise HTTPException(404, "Không tìm thấy thread_id")

    analytics_snapshot = None
    if body.assignment_id is not None:
        owned_assign = CLASSROOM_STORE.get_assignment_by_id(body.assignment_id, owner_teacher_id=tid_owner)
        if not owned_assign:
            raise HTTPException(404, "Không tìm thấy đợt bài tập hoặc không thuộc tài khoản giảng viên hiện tại.")
        analytics_snapshot = CLASSROOM_STORE.build_analytics_snapshot(
            body.assignment_id,
            focus_student_query=body.message,
        )
        if analytics_snapshot and bai is None:
            bai = analytics_snapshot["assignment"]["target_bai"]

    material_ids = [str(m).strip() for m in (body.material_ids or []) if str(m).strip()]
    source_mode = body.source_mode or "hybrid"
    if not material_ids and request_obj is not None and getattr(request_obj, "custom_material_ids", None) and source_mode != "sgk_only":
        material_ids = list(request_obj.custom_material_ids)

    chat_tid = body.chat_thread_id
    history = [t.model_dump() for t in body.history]
    existing_thread = None
    if chat_tid:
        existing_thread = CLASSROOM_STORE.get_chat_thread(chat_tid, include_messages=True, owner_teacher_id=tid_owner)
        if existing_thread:
            if not material_ids and source_mode != "sgk_only" and "material_ids" not in body.model_fields_set:
                material_ids = list(existing_thread.get("material_ids") or [])
            if "source_mode" not in body.model_fields_set and existing_thread.get("source_mode"):
                source_mode = existing_thread["source_mode"]
            if not history:
                history = [
                    {"role": m["role"], "content": m["content"]}
                    for m in (existing_thread.get("messages") or [])[-12:]
                ]

    if bai is None:
        msg_lower = body.message.strip().lower()
        if material_ids or body.command in ("summarize_pdf", "schedule_event", "general") or msg_lower.startswith(("/tomtat", "/datlich")):
            bai = 0
        else:
            raise HTTPException(422, "Cần target_bai (0–34), material_ids, thread_id hoặc assignment_id")

    if chat_tid and not existing_thread:
        chat_tid = CLASSROOM_STORE.create_chat_thread(
            target_bai=bai,
            scope_all=body.scope_all,
            lesson_thread_id=body.thread_id,
            assignment_id=body.assignment_id,
            owner_teacher_id=tid_owner,
            material_ids=material_ids,
            source_mode=source_mode,
        )["id"]

    teacher_classes = CLASSROOM_STORE.list_classes(tid_owner) if tid_owner is not None else []
    has_pdf = bool(material_ids) and source_mode != "sgk_only"
    predicted_rule = body.command or classify_intent_rules(
        body.message,
        has_plan=plan is not None,
        has_assignment=analytics_snapshot is not None,
        has_pdf=has_pdf,
    )

    return {
        "tid_owner": tid_owner,
        "bai": bai,
        "request_obj": request_obj,
        "plan": plan,
        "critic_report": critic_report,
        "chunks": chunks,
        "cfg": cfg,
        "in_graph": in_graph,
        "blocked_edit": blocked_edit,
        "analytics_snapshot": analytics_snapshot,
        "material_ids": material_ids,
        "source_mode": source_mode,
        "chat_tid": chat_tid,
        "history": history,
        "teacher_classes": teacher_classes,
        "predicted_rule": predicted_rule,
    }


def _blocked_edit_payload(ctx: dict, body: ChatBody) -> dict:
    out = {
        "intent": "edit",
        "answer": ctx["blocked_edit"],
        "mode": CHATBOT.mode,
        "ok": False,
        "citations": [],
        "changes": [],
        "plan": None,
        "critic_report": None,
        "verification": [],
        "generated_worksheets": [],
        "generated_quiz": None,
        "analytics": None,
        "schedule_draft": None,
        "source_mode": ctx["source_mode"],
        "material_ids": ctx["material_ids"],
        "scope_bai": ctx["bai"],
        "thread_id": body.thread_id,
        "chat_thread_id": ctx["chat_tid"],
        "target_bai": ctx["bai"],
    }
    if ctx["chat_tid"]:
        CLASSROOM_STORE.append_chat_message(
            ctx["chat_tid"],
            role="user",
            content=body.message,
            intent="edit",
            update_title_if_default=True,
            material_ids=ctx["material_ids"],
            source_mode=ctx["source_mode"],
        )
        CLASSROOM_STORE.append_chat_message(
            ctx["chat_tid"],
            role="assistant",
            content=ctx["blocked_edit"],
            intent="edit",
            payload={"ok": False, "mode": CHATBOT.mode, "source_mode": ctx["source_mode"], "material_ids": ctx["material_ids"]},
        )
    return out


def _finalize_chat_reply(ctx: dict, body: ChatBody, reply) -> dict:
    request_obj = ctx["request_obj"]
    if reply.intent == "edit" and reply.plan is not None and not ctx["blocked_edit"]:
        if ctx["in_graph"] and ctx["cfg"] is not None:
            GRAPH.update_state(ctx["cfg"], {"draft_plan": reply.plan, "critic_report": reply.critic_report}, as_node="export")
        if ctx["tid_owner"] is not None and body.thread_id and request_obj is not None:
            try:
                can_verify = request_obj.lesson_mode == "programming" and 16 <= request_obj.target_bai <= 29
                CLASSROOM_STORE.save_teacher_lesson(
                    thread_id=body.thread_id,
                    teacher_id=ctx["tid_owner"],
                    request_dict=_dump(request_obj),
                    plan_dict=_dump(reply.plan),
                    critic_dict=_dump(reply.critic_report),
                    verification_list=verify_plan(reply.plan, request_obj.target_bai) if can_verify else [],
                    iterations=1,
                )
            except Exception:
                pass

    result_dict = {
        **reply.to_dict(),
        "thread_id": body.thread_id,
        "chat_thread_id": ctx["chat_tid"],
        "target_bai": ctx["bai"],
    }
    if ctx["chat_tid"]:
        CLASSROOM_STORE.append_chat_message(
            ctx["chat_tid"],
            role="user",
            content=body.message,
            intent=reply.intent,
            update_title_if_default=True,
            target_bai=ctx["bai"],
            scope_all=body.scope_all,
            lesson_thread_id=body.thread_id,
            assignment_id=body.assignment_id,
            material_ids=ctx["material_ids"],
            source_mode=ctx["source_mode"],
        )
        CLASSROOM_STORE.append_chat_message(
            ctx["chat_tid"],
            role="assistant",
            content=reply.answer,
            intent=reply.intent,
            payload={
                "ok": reply.ok,
                "mode": reply.mode,
                "citations": reply.citations,
                "changes": reply.changes,
                "plan_updated": reply.plan is not None,
                "generated_worksheets": reply.generated_worksheets,
                "generated_quiz": reply.generated_quiz,
                "analytics": reply.analytics,
                "schedule_draft": reply.schedule_draft,
                "source_mode": reply.source_mode,
                "material_ids": reply.material_ids,
                "scope_bai": reply.scope_bai,
            },
        )
    return result_dict


@app.post("/api/chat")
def chat(body: ChatBody, http_request: Request):
    """Trợ lý chat đa năng: hỏi đáp PDF + SGK, tóm tắt PDF, sinh bài tập/trắc nghiệm, giải thích/sửa giáo án, đặt lịch."""
    ctx = _prepare_chat_context(body, http_request)
    if ctx["blocked_edit"] and ctx["predicted_rule"] == "edit":
        return _blocked_edit_payload(ctx, body)

    effective_plan = None if ctx["blocked_edit"] and ctx["predicted_rule"] == "edit" else ctx["plan"]
    reply = CHATBOT.respond(
        body.message,
        ctx["bai"],
        ctx["history"],
        ctx["request_obj"] if effective_plan is not None else None,
        effective_plan,
        ctx["chunks"],
        critic_report=ctx["critic_report"],
        scope_all=body.scope_all,
        analytics_snapshot=ctx["analytics_snapshot"],
        command=body.command,
        material_ids=ctx["material_ids"],
        source_mode=ctx["source_mode"],
        pdf_service=PDF_SERVICE,
        teacher_id=ctx["tid_owner"],
        teacher_classes=ctx["teacher_classes"],
    )
    return _finalize_chat_reply(ctx, body, reply)


@app.post("/api/chat/stream")
def chat_stream(body: ChatBody, http_request: Request) -> StreamingResponse:
    """SSE streaming cho Trợ lý AI: phát lần lượt meta → delta* → final → done."""
    ctx = _prepare_chat_context(body, http_request)

    def _gen() -> Iterator[str]:
        if ctx["blocked_edit"] and ctx["predicted_rule"] == "edit":
            out = _blocked_edit_payload(ctx, body)
            yield sse("meta", {
                "intent": "edit",
                "mode": CHATBOT.mode,
                "citations": [],
                "source_mode": ctx["source_mode"],
                "material_ids": ctx["material_ids"],
                "thread_id": body.thread_id,
                "chat_thread_id": ctx["chat_tid"],
                "target_bai": ctx["bai"],
            })
            yield sse("delta", {"text": ctx["blocked_edit"]})
            yield sse("final", out)
            yield sse("done", {"ok": False})
            return

        effective_plan = None if ctx["blocked_edit"] and ctx["predicted_rule"] == "edit" else ctx["plan"]
        try:
            for ev_name, payload in CHATBOT.respond_stream(
                body.message,
                ctx["bai"],
                ctx["history"],
                ctx["request_obj"] if effective_plan is not None else None,
                effective_plan,
                ctx["chunks"],
                critic_report=ctx["critic_report"],
                scope_all=body.scope_all,
                analytics_snapshot=ctx["analytics_snapshot"],
                command=body.command,
                material_ids=ctx["material_ids"],
                source_mode=ctx["source_mode"],
                pdf_service=PDF_SERVICE,
                teacher_id=ctx["tid_owner"],
                teacher_classes=ctx["teacher_classes"],
                stream_tokens=True,
            ):
                if ev_name == "meta":
                    yield sse("meta", {
                        **(payload or {}),
                        "thread_id": body.thread_id,
                        "chat_thread_id": ctx["chat_tid"],
                        "target_bai": ctx["bai"],
                    })
                elif ev_name == "delta":
                    yield sse("delta", payload)
                elif ev_name == "final":
                    result_dict = _finalize_chat_reply(ctx, body, payload)
                    yield sse("final", result_dict)
                    yield sse("done", {"ok": bool(payload.ok)})
        except Exception as exc:
            yield sse("error", {"message": str(exc)})

    return _stream_response(_gen())


@app.get("/api/lesson/{thread_id}")
def get_lesson(thread_id: str, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    if _check_thread_owner(thread_id, tid_owner):
        snap = GRAPH.get_state(thread_config(thread_id))
        if snap.values:
            values = snap.values
            status = "waiting_hitl" if "human_review" in snap.next else ("running" if snap.next else "done")
            plan = values.get("draft_plan")
            req_obj = values["request"]
            can_verify = plan and status == "done" and req_obj.lesson_mode == "programming" and 16 <= req_obj.target_bai <= 29
            return {
                "status": status,
                "request": _dump(req_obj),
                "outline": _dump(values.get("outline")),
                "plan": _dump(plan),
                "critic_report": _dump(values.get("critic_report")),
                "iteration": values.get("iteration", 0),
                "verification": verify_plan(plan, req_obj.target_bai) if can_verify else [],
            }
    saved = CLASSROOM_STORE.get_teacher_lesson(thread_id, teacher_id=tid_owner)
    if saved:
        return {
            "status": "done",
            "request": saved["request"],
            "outline": None,
            "plan": saved["plan"],
            "critic_report": saved["critic_report"],
            "iteration": saved["iterations"],
            "verification": saved["verification"],
        }
    raise HTTPException(404, "Không tìm thấy thread_id")


def _format_lesson_markdown(
    req: LessonRequest,
    plan: LessonPlan5512,
    critic_report: Optional[CriticReport],
    verification: Sequence[dict] = (),
    *,
    school: str = "",
    teacher: str = "",
    department: str = "Tin học",
) -> str:
    """Xuất Markdown đầy đủ cấu trúc Công văn 5512 đồng bộ với bản Word (.docx)."""
    from src.utils.docx_exporter import SCOPE_LABELS

    lines: list[str] = []
    title = f"Bài {req.target_bai} – {req.topic_name}" if req.target_bai else (req.topic_name or "Kế hoạch bài dạy")
    scope_desc, _ = SCOPE_LABELS.get(req.scope_mode, (req.scope_mode, req.target_minutes))

    if school or department or teacher:
        header_parts = []
        if school:
            header_parts.append(f"**Trường:** {school}")
        if department:
            header_parts.append(f"**Tổ chuyên môn:** {department}")
        if teacher:
            header_parts.append(f"**Họ và tên giáo viên:** {teacher}")
        lines.append(" · ".join(header_parts))
        lines.append("")

    lines.append(f"# KẾ HOẠCH BÀI DẠY: {title}")
    lines.append(f"- **Môn học:** Tin học · **Lớp:** 10 · **Thời gian thực hiện:** {scope_desc} ({req.target_minutes} phút)")
    lines.append(
        f"- **Phân hoá lớp học:** Cơ bản {req.basic_ratio:.0%} / Đạt chuẩn {req.standard_ratio:.0%} / Nâng cao {req.advanced_ratio:.0%}"
        + (f" · **Hồ sơ lớp:** {req.class_profile_name}" if req.class_profile_name else "")
    )

    lines.append("\n## I. MỤC TIÊU")
    lines.append(f"1. **Kiến thức:**\n{plan.knowledge_goals}")
    lines.append(f"2. **Năng lực chung:**\n{plan.general_competencies}")
    lines.append(f"3. **Năng lực Tin học:**\n{plan.cs_competencies}")
    lines.append(f"4. **Phẩm chất:**\n{plan.qualities}")

    lines.append("\n## II. THIẾT BỊ DẠY HỌC VÀ HỌC LIỆU\n" + plan.teaching_materials)

    lines.append("\n## III. TIẾN TRÌNH DẠY HỌC")
    for idx, act in enumerate(plan.activities, start=1):
        bloom_txt = f" · Bloom: {', '.join(act.bloom_levels)}" if act.bloom_levels else ""
        lines.append(f"\n### Hoạt động {idx}: {act.activity_name} ({act.duration_minutes} phút{bloom_txt})")
        lines.append(f"- **a) Mục tiêu:** {act.goal}")
        lines.append(f"- **b) Nội dung:**\n{act.content}")
        lines.append(f"- **c) Sản phẩm:** {act.expected_product}")
        lines.append("- **d) Tổ chức thực hiện:**\n")
        steps = [
            ("Bước 1. Chuyển giao nhiệm vụ", act.step1_transfer),
            ("Bước 2. Thực hiện nhiệm vụ", act.step2_execute),
            ("Bước 3. Báo cáo, thảo luận", act.step3_report),
            ("Bước 4. Kết luận, nhận định", act.step4_conclude),
        ]
        if any(s[1].strip() for s in steps):
            lines.append("| Hoạt động của GV – HS | Dự kiến sản phẩm |")
            lines.append("| --- | --- |")
            prod_flat = " ".join((act.expected_product or "").split()).replace("|", "\\|")
            for s_idx, (s_lbl, s_body) in enumerate(steps):
                if not s_body.strip():
                    continue
                body_flat = " ".join(s_body.split()).replace("|", "\\|")
                lines.append(f"| **{s_lbl}:** {body_flat} | {prod_flat if s_idx == 0 else ''} |")
        if act.differentiation_notes:
            lines.append(f"\n- **Phân hoá tại lớp:** {act.differentiation_notes}")
        if act.citations:
            cits_str = "; ".join(
                (f"{c.doc_name}, tr.{c.page_number}" if not c.bai_so else f"{c.doc_name} (Bài {c.bai_so}, tr.{c.page_number})")
                for c in act.citations
            )
            lines.append(f"- **Nguồn trích dẫn:** {cits_str}")

    if critic_report and (critic_report.bloom_metrics or critic_report.persona_feedback):
        lines.append("\n## IV. Phân tích thang tư duy Bloom & Mô phỏng lớp học")
        if critic_report.bloom_metrics:
            bm = critic_report.bloom_metrics
            lines.append(
                f"- **Khớp mục tiêu (Alignment):** {bm.bloom_alignment:.0%} · **Bao phủ (Coverage):** {bm.bloom_coverage:.0%} · "
                f"**Tăng tiến (Progression):** {bm.bloom_progression:.0%} · **Động từ (Verb Consistency):** {bm.bloom_verb_consistency:.0%}"
            )
        if critic_report.persona_feedback:
            diff_map = {"too_easy": "Hơi dễ", "appropriate": "Vừa sức", "too_hard": "Hơi khó"}
            for pf in critic_report.persona_feedback:
                note = pf.suggested_scaffolding or pf.persona_summary
                lines.append(f"- **Nhóm {pf.tier}** ({diff_map.get(pf.perceived_difficulty, pf.perceived_difficulty)}): {note}")

    if plan.worksheets:
        lines.append("\n## PHỤ LỤC – PHIẾU HỌC TẬP PHÂN HOÁ (DÀNH CHO HỌC SINH)")
        for idx, ws in enumerate(plan.worksheets, start=1):
            lines.append(f"\n### Phiếu {idx} – Mức {ws.tier} ({ws.bloom_level})")
            lines.append(ws.prompt_text)
            if ws.starter_code.strip():
                lines.append(f"\n```python\n{ws.starter_code.strip()}\n```")

        lines.append("\n## ĐÁP ÁN VÀ HƯỚNG DẪN CHẤM (DÀNH CHO GIÁO VIÊN)")
        verif_by_idx = {i: v for i, v in enumerate(verification or ())}
        for idx, ws in enumerate(plan.worksheets, start=1):
            lines.append(f"\n### Đáp án Phiếu {idx} – {ws.tier}")
            if ws.solution_code.strip():
                lines.append(f"```python\n{ws.solution_code.strip()}\n```")
            if ws.test_cases:
                lines.append("\n| # | Đầu vào (stdin) | Kết quả mong đợi (stdout) | Ghi chú |")
                lines.append("| --- | --- | --- | --- |")
                for tc_i, tc in enumerate(ws.test_cases, start=1):
                    in_s = " ".join(tc.stdin_data.splitlines()).replace("|", "\\|")
                    out_s = " ".join(tc.expected_stdout.splitlines()).replace("|", "\\|")
                    kind = "Trường hợp biên" if tc.is_edge_case else "Chuẩn"
                    lines.append(f"| {tc_i} | `{in_s}` | `{out_s}` | {kind} |")
            v = verif_by_idx.get(idx - 1)
            if v:
                ast_lbl = "Đạt" if v.get("ast_pass") else "Lỗi"
                lines.append(f"- **Kiểm định tự động:** AST `{ast_lbl}` · Sandbox `{v.get('n_passed', 0)}/{v.get('total', 0)}` test.")

    return "\n".join(lines)


@app.get("/api/lesson/{thread_id}/export")
def export(
    thread_id: str,
    request: Request,
    format: Literal["docx", "pdf", "md", "json"] = Query("docx"),
) -> Response:
    from src.utils.docx_exporter import export_lesson_docx
    from src.utils.pdf_exporter import export_lesson_pdf

    teacher = _auth_teacher(request)
    tid_owner = teacher["id"] if teacher else None
    resolved = _resolve_plan_bundle(thread_id, teacher_id=tid_owner)
    if not resolved:
        raise HTTPException(404, "Chưa có giáo án để xuất")
    req, plan, critic_rep = resolved
    verif = verify_plan(plan, req.target_bai) if (req.lesson_mode == "programming" and 16 <= req.target_bai <= 29) else []
    stem = f"KHBD_Bai{req.target_bai}_{req.scope_mode}" if req.target_bai else f"KHBD_PDF_{req.scope_mode}"

    school = (teacher.get("organization") or "") if teacher else ""
    t_name = (teacher.get("full_name") or "") if teacher else ""
    dept = (teacher.get("department") or "Tin học") if teacher else "Tin học"

    if format == "json":
        raw = json.dumps(
            {
                "request": _dump(req),
                "plan": _dump(plan),
                "critic_report": _dump(critic_rep),
                "verification": verif,
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        return Response(
            raw,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{stem}.json"'},
        )
    if format == "md":
        md_bytes = _format_lesson_markdown(
            req,
            plan,
            critic_rep,
            verif,
            school=school,
            teacher=t_name,
            department=dept,
        ).encode("utf-8")
        return Response(
            md_bytes,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{stem}.md"'},
        )

    docx_bytes = export_lesson_docx(
        req,
        plan,
        verif,
        school=school,
        teacher=t_name,
        critic_report=critic_rep,
        department=dept,
    )
    if format == "pdf":
        pdf_bytes = export_lesson_pdf(
            req,
            plan,
            verif,
            school=school,
            teacher=t_name,
            critic_report=critic_rep,
            department=dept,
            docx_bytes=docx_bytes,
        )
        return Response(
            pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{stem}.pdf"'},
        )

    return Response(
        docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{stem}.docx"'},
    )


# ---------------------------------------------------------------------------
# Hồ sơ phân hoá lớp mẫu (Class Profiles), Kiểm tra trùng bài & Học liệu PDF
# ---------------------------------------------------------------------------


@app.get("/api/lessons/check-existing")
def check_existing_lessons(
    request: Request,
    bai: int = Query(..., ge=0, le=34),
    profile: str = "",
    mode: str = "",
) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    return CLASSROOM_STORE.check_existing_lessons(
        teacher_id=tid,
        bai_so=bai,
        class_profile_name=profile,
        scope_mode=mode,
    )


@app.get("/api/profiles")
def list_profiles(request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    return {"items": CLASSROOM_STORE.list_class_profiles(owner_teacher_id=tid)}


@app.post("/api/profiles", status_code=201)
def create_profile(body: ClassProfileBody, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    total = body.basic_ratio + body.standard_ratio + body.advanced_ratio
    if abs(total - 1.0) > RATIO_TOLERANCE:
        raise HTTPException(422, f"Tổng tỉ lệ 3 nhóm phải bằng 100% (hiện tại {total:.0%}).")
    try:
        return CLASSROOM_STORE.create_class_profile(body.model_dump(), owner_teacher_id=tid)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.patch("/api/profiles/{profile_id}")
def update_profile(profile_id: str, body: ClassProfilePatchBody, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    payload = body.model_dump(exclude_none=True)
    if any(k in payload for k in ("basic_ratio", "standard_ratio", "advanced_ratio")):
        cur = CLASSROOM_STORE.get_class_profile(profile_id, owner_teacher_id=tid)
        if not cur:
            raise HTTPException(404, "Không tìm thấy hồ sơ lớp học.")
        total = (
            payload.get("basic_ratio", cur["basic_ratio"])
            + payload.get("standard_ratio", cur["standard_ratio"])
            + payload.get("advanced_ratio", cur["advanced_ratio"])
        )
        if abs(total - 1.0) > RATIO_TOLERANCE:
            raise HTTPException(422, f"Tổng tỉ lệ 3 nhóm phải bằng 100% (hiện tại {total:.0%}).")
    try:
        updated = CLASSROOM_STORE.update_class_profile(profile_id, payload, owner_teacher_id=tid)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not updated:
        raise HTTPException(404, "Không tìm thấy hồ sơ lớp học.")
    return updated


@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: str, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    if not CLASSROOM_STORE.delete_class_profile(profile_id, owner_teacher_id=tid):
        raise HTTPException(404, "Không tìm thấy hồ sơ lớp học để xóa.")
    return {"deleted": True, "id": profile_id}


def _parse_multipart_stdlib(content_type: str, body: bytes) -> tuple[bytes, str, dict[str, str]]:
    """Fallback stdlib parser for multipart/form-data when python-multipart is unavailable."""
    raw_msg = b"Content-Type: " + content_type.encode("latin-1", "ignore") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
    msg = BytesParser(policy=email_policy_default).parsebytes(raw_msg)
    file_bytes = b""
    filename = "upload.pdf"
    fields: dict[str, str] = {}
    if msg.is_multipart():
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            fname = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if fname is not None or name == "file":
                file_bytes = payload
                if fname:
                    filename = fname
            elif name:
                fields[str(name)] = payload.decode("utf-8", "replace").strip()
    return file_bytes, filename, fields


@app.get("/api/materials")
def list_materials(request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    return {"items": PDF_SERVICE.list_materials(teacher_id=tid)}


@app.get("/api/materials/lesson/{bai}")
def inspect_lesson_material(bai: int, request: Request) -> dict:
    _auth_teacher(request)
    if not (16 <= bai <= 29):
        raise HTTPException(400, "Kho chuẩn hóa sẵn hỗ trợ Bài 16–29.")
    return PDF_SERVICE.inspect_lesson_corpus(bai)


@app.get("/api/materials/{material_id}")
def get_material_detail(material_id: str, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    detail = PDF_SERVICE.get_material_detail(material_id, teacher_id=tid)
    if not detail:
        raise HTTPException(404, "Không tìm thấy tài liệu PDF đã tải lên.")
    return detail


@app.post("/api/materials/upload", status_code=201)
async def upload_material_pdf(request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    ct = (request.headers.get("content-type") or "").lower()

    file_bytes = b""
    filename = "upload.pdf"
    title = ""
    category = "Tài liệu giáo viên"
    lesson_mode = "general"

    if "application/json" in ct:
        body = await request.json()
        filename = str(body.get("filename") or "upload.pdf")
        title = str(body.get("title") or "")
        category = str(body.get("category") or "Tài liệu giáo viên")
        lesson_mode = str(body.get("lesson_mode") or "general")
        b64 = str(body.get("content_base64") or "")
        if "," in b64 and b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        try:
            file_bytes = base64.b64decode(b64)
        except Exception as exc:
            raise HTTPException(400, f"Dữ liệu PDF base64 không hợp lệ: {exc}") from exc
    elif "multipart/form-data" in ct:
        if _HAS_MULTIPART:
            form = await request.form()
            up = form.get("file")
            if up is None or not hasattr(up, "read"):
                raise HTTPException(400, "Thiếu trường file PDF trong form.")
            file_bytes = await up.read()
            filename = getattr(up, "filename", None) or "upload.pdf"
            title = str(form.get("title") or "")
            category = str(form.get("category") or "Tài liệu giáo viên")
            lesson_mode = str(form.get("lesson_mode") or "general")
        else:
            raw_body = await request.body()
            file_bytes, filename, fields = _parse_multipart_stdlib(request.headers.get("content-type", ""), raw_body)
            title = fields.get("title", "")
            category = fields.get("category", "Tài liệu giáo viên")
            lesson_mode = fields.get("lesson_mode", "general")
    else:
        raise HTTPException(400, "Cần gửi file PDF dạng multipart/form-data hoặc JSON base64.")

    if len(file_bytes) > 25 * 1024 * 1024:
        raise HTTPException(413, "File PDF vượt quá giới hạn 25 MB.")

    try:
        summary = PDF_SERVICE.ingest_uploaded_pdf(
            file_bytes,
            filename=filename,
            title=title,
            category=category,
            lesson_mode=lesson_mode,
            owner_teacher_id=tid,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return summary.model_dump()


@app.delete("/api/materials/{material_id}")
def delete_material(material_id: str, request: Request) -> dict:
    teacher = _auth_teacher(request)
    tid = teacher["id"] if teacher else None
    if not PDF_SERVICE.delete_material(material_id, teacher_id=tid):
        raise HTTPException(404, "Không tìm thấy tài liệu tải lên để xóa.")
    return {"deleted": True, "id": material_id}


@app.get("/api/uploads/figures/{material_id}/{filename}")
def get_uploaded_figure(material_id: str, filename: str, request: Request) -> FileResponse:
    _auth_teacher(request)
    if not re.match(r"^mat_[a-f0-9]+$", material_id) or not re.match(r"^[A-Za-z0-9._-]+\.png$", filename):
        raise HTTPException(400, "Đường dẫn hình ảnh không hợp lệ.")
    target = (PDF_SERVICE.figures_dir / material_id / filename).resolve()
    base = PDF_SERVICE.figures_dir.resolve()
    if base not in target.parents or not target.is_file():
        raise HTTPException(404, "Không tìm thấy hình minh họa.")
    return FileResponse(str(target), media_type="image/png")


@app.get("/api/demo/stream")
async def demo_stream(speed: float = 1.0, scenario: str = "") -> StreamingResponse:
    """Phát lại cache demo: `scenario` = tên file trong tests/mocks/demo_cache/ (phiên chạy thật ghi bởi
    `python -m src.api.main record`); bỏ trống → luồng MOCK Bài 20 (đỏ → xanh)."""
    path = _resolve_scenario_path(scenario) if scenario.strip() else MOCK_STREAM
    if not path.exists():
        raise HTTPException(404, "Không tìm thấy dữ liệu demo")

    events = json.loads(path.read_text(encoding="utf-8")).get("events", [])
    safe_speed = max(0.05, min(float(speed or 1.0), 2000.0))

    async def gen() -> AsyncIterator[str]:
        for ev in events:
            name = ev.get("event", "")
            if not name or name.startswith("_"):
                continue
            delay_s = max(0.0, float(ev.get("delay_ms", 0) or 0) / 1000.0 / safe_speed)
            if delay_s > 0:
                await asyncio.sleep(delay_s)
            yield sse(name, ev.get("data"))

    return _stream_response(gen())


def _resolve_plan_bundle(
    thread_id: str,
    teacher_id: Optional[int] = None,
) -> Optional[Tuple[LessonRequest, LessonPlan5512, Optional[CriticReport]]]:
    if _check_thread_owner(thread_id, teacher_id):
        values = GRAPH.get_state(thread_config(thread_id)).values
        if values and values.get("draft_plan"):
            rep = values.get("critic_report")
            if isinstance(rep, dict):
                rep = CriticReport.model_validate(rep)
            return values["request"], values["draft_plan"], rep
    saved = CLASSROOM_STORE.get_teacher_lesson(thread_id, teacher_id=teacher_id)
    if saved and saved.get("plan"):
        rep_raw = saved.get("critic_report")
        rep = CriticReport.model_validate(rep_raw) if isinstance(rep_raw, dict) and rep_raw else None
        return (
            LessonRequest.model_validate(saved["request"]),
            LessonPlan5512.model_validate(saved["plan"]),
            rep,
        )
    cached = _find_cached_export(thread_id)
    if cached:
        return cached[0], cached[1], None
    return None


def _resolve_plan_for_thread(
    thread_id: str,
    teacher_id: Optional[int] = None,
) -> Optional[Tuple[LessonRequest, LessonPlan5512]]:
    bundle = _resolve_plan_bundle(thread_id, teacher_id=teacher_id)
    return (bundle[0], bundle[1]) if bundle else None


CLASSROOM_ROUTER, CLASSROOM_STORE, CLASSROOM_GRADER = build_classroom_router(
    plan_resolver=_resolve_plan_for_thread,
    chatbot=CHATBOT,
    require_auth=AUTH_REQUIRED,
)
app.include_router(build_auth_router(CLASSROOM_STORE))
app.include_router(CLASSROOM_ROUTER)

if FIGURES_DIR.exists():
    app.mount("/api/figures", StaticFiles(directory=str(FIGURES_DIR)), name="figures")

def _student_portal_host() -> str:
    raw = os.environ.get("STUDENT_PORTAL_URL", "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    return (parsed.hostname or "").lower()


if FRONTEND.exists():
    @app.get("/", include_in_schema=False)
    def serve_root(request: Request) -> FileResponse:
        student_host = _student_portal_host()
        req_host = (request.headers.get("host") or "").split(":")[0].strip().lower()
        if student_host and req_host == student_host:
            return FileResponse(str(FRONTEND / "student.html"))
        return FileResponse(str(FRONTEND / "index.html"))

    app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")


# ---------------------------------------------------------------------------
# CLI ghi cache demo offline
# ---------------------------------------------------------------------------


def record_demo(argv: Optional[list[str]] = None) -> int:
    """Ghi 1 phiên chạy thật qua API (start → tự duyệt khung → resume) thành cache demo offline."""
    ap = argparse.ArgumentParser(description="Ghi cache demo offline từ 1 phiên chạy API.")
    ap.add_argument("--bai", type=int, default=20, help="Số bài SGK (16–29)")
    ap.add_argument("--mode", default="90m_full", choices=[m["value"] for m in SCOPE_MODES])
    ap.add_argument("--ratios", default="0.25,0.5,0.25", help="Tỉ lệ Cơ bản,Đạt chuẩn,Nâng cao (tổng = 1)")
    ap.add_argument("--lab", default="Phòng máy 1 HS/1 máy", help="Ghi chú điều kiện phòng máy")
    ap.add_argument("--name", default=None, help="Tên file lưu trong tests/mocks/demo_cache/")
    args = ap.parse_args(argv)

    from fastapi.testclient import TestClient

    from src.classroom.auth import default_teacher_credentials

    client = TestClient(app)
    if AUTH_REQUIRED:
        def_u, def_p, _ = default_teacher_credentials()
        client.post("/api/auth/teacher/login", json={"username": def_u, "password": def_p})
    basic, standard, advanced = (float(x) for x in args.ratios.split(","))
    lesson_info = SyllabusRules.load().lesson(args.bai)
    if not lesson_info:
        raise SystemExit(f"Bài {args.bai} ngoài phạm vi 16–29.")

    body = {
        "target_bai": args.bai,
        "topic_name": lesson_info["title"],
        "scope_mode": args.mode,
        "basic_ratio": basic,
        "standard_ratio": standard,
        "advanced_ratio": advanced,
        "lab_constraints": args.lab,
    }
    events: list[dict] = []
    last = time.perf_counter()

    def consume(resp) -> None:
        nonlocal last
        buf = ""
        for text in resp.iter_text():
            buf += text
            while "\n\n" in buf:
                block, buf = buf.split("\n\n", 1)
                ev = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
                if "event" not in ev or "data" not in ev:
                    continue
                now = time.perf_counter()
                events.append(
                    {
                        "event": ev["event"],
                        "data": json.loads(ev["data"]),
                        "delay_ms": int(1000 * (now - last)),
                    }
                )
                last = now

    with client.stream("POST", "/api/lesson/start", json=body) as resp_start:
        if resp_start.status_code != 200:
            raise SystemExit(f"Lỗi /start ({resp_start.status_code}): {resp_start.read().decode('utf-8', 'replace')}")
        consume(resp_start)

    hitl = next((e for e in events if e["event"] == "hitl_required"), None)
    thread_id = next((e["data"].get("thread_id") for e in events if e["event"] == "session"), None)
    if hitl:
        thread_id = hitl["data"].get("thread_id") or thread_id
        outline = {**hitl["data"]["outline"], "is_approved": True}
        events.append({"event": "_resume_marker", "data": {"outline": outline}, "delay_ms": 0})
        with client.stream("POST", "/api/lesson/resume", json={"thread_id": thread_id, "outline": outline}) as resp_resume:
            if resp_resume.status_code != 200:
                raise SystemExit(f"Lỗi /resume ({resp_resume.status_code}): {resp_resume.read().decode('utf-8', 'replace')}")
            consume(resp_resume)

    name = args.name or f"bai{args.bai}_{args.mode}"
    if not SAFE_SCENARIO_RE.match(name):
        raise SystemExit(f"Tên kịch bản không hợp lệ: {name!r}")
    out = DEMO_CACHE / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    reds = sum(1 for e in events if e["event"] == "critic" and e["data"].get("status") == "red")
    payload = {
        "_note": f"Phiên chạy ghi lúc {time.strftime('%Y-%m-%d %H:%M')} với LLM={LLM_NAME}",
        "thread_id": thread_id,
        "request": {**body, "target_minutes": 90 if args.mode == "90m_full" else 45},
        "events": events,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(events)} sự kiện, {reds} thẻ đỏ → {out}")
    if reds == 0:
        print(
            "Lưu ý: phiên này không có vòng AST/Sandbox bắt lỗi; "
            "nếu cần minh hoạ đỏ→xanh hãy ghi thêm bài khác (vd Bài 20, 22)."
        )
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["record"]:
        raise SystemExit(record_demo(sys.argv[2:]))
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)

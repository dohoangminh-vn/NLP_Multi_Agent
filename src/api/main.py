"""FastAPI backend (Lean Teacher Workspace): SSE Live Trace, HITL, Bloom Analysis, PDF Ingestion & Export.

Start locally (offline deterministic mode when LLM_MODEL is empty):
    uvicorn src.api.main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Iterator, Literal, Optional, Tuple

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.agents.chatbot import LessonChatbot
from src.agents.profiler import load_lesson_yccd_meta
from src.graph.workflow import NODE_LABELS, build_graph, sqlite_checkpointer, thread_config
from src.rag.pdf_service import PDFDocumentService
from src.schemas import CriticReport, LessonOutline, LessonPlan5512, LessonRequest
from src.storage.workspace_store import DEFAULT_DB_PATH, WorkspaceStore
from src.tools.ast_guard import ROOT, SyllabusRules
from src.tools.bloom_metrics import BLOOM_LEVELS, BLOOM_TO_GDPT2018
from src.tools.code_sandbox import verify_plan
from src.utils.docx_exporter import export_lesson_docx
from src.utils.llm import load_local_env

DEMO_CACHE = ROOT / "tests" / "mocks" / "demo_cache"
FIGURES_DIR = ROOT / "data" / "processed" / "figures"
UPLOAD_FIGURES_DIR = ROOT / "data" / "uploads" / "figures"
FRONTEND_DIR = ROOT / "frontend"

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


def _make_llm() -> Tuple[Any, str]:
    if not os.environ.get("LLM_MODEL", "").strip():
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


load_local_env()
LLM, LLM_NAME = _make_llm()
GRAPH = build_graph(llm=LLM, checkpointer=_make_checkpointer())
CHATBOT = LessonChatbot(llm=LLM)
STORE = WorkspaceStore(os.environ.get("WORKSPACE_DB", "").strip() or DEFAULT_DB_PATH)
PDF_SERVICE = PDFDocumentService()

app = FastAPI(title="Multi-Agent Thiết Kế Hoạt Động Giảng Dạy Phân Hóa", version="2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_origins(),
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


# ---------------------------------------------------------------------------
# Request DTOs
# ---------------------------------------------------------------------------


class ResumeBody(BaseModel):
    thread_id: str
    outline: LessonOutline


class ProfileBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    grade: str = "10"
    basic_ratio: float = Field(..., ge=0.0, le=1.0)
    standard_ratio: float = Field(..., ge=0.0, le=1.0)
    advanced_ratio: float = Field(..., ge=0.0, le=1.0)
    lab_constraints: str = ""
    notes: str = ""
    is_default: bool = False


class ProfilePatchBody(BaseModel):
    name: Optional[str] = None
    grade: Optional[str] = None
    basic_ratio: Optional[float] = Field(None, ge=0.0, le=1.0)
    standard_ratio: Optional[float] = Field(None, ge=0.0, le=1.0)
    advanced_ratio: Optional[float] = Field(None, ge=0.0, le=1.0)
    lab_constraints: Optional[str] = None
    notes: Optional[str] = None
    is_default: Optional[bool] = None


class SettingsPatchBody(BaseModel):
    school_name: Optional[str] = None
    department_name: Optional[str] = None
    teacher_name: Optional[str] = None


class CreateChatThreadBody(BaseModel):
    title: str = "Hội thoại mới"
    target_bai: int = 20


class ChatBody(BaseModel):
    message: str = Field(..., min_length=1)
    chat_thread_id: Optional[str] = None
    target_bai: int = 20
    lesson_id: Optional[str] = None
    scope_all: bool = False
    command: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _dump(obj: Any) -> Any:
    if obj is None:
        return None
    return obj.model_dump() if hasattr(obj, "model_dump") else obj


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            obj = json.loads(raw)
            return obj if isinstance(obj, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _node_label(node: str, values: Optional[dict] = None) -> str:
    if node == "detail_designer" and values and int(values.get("iteration", 0) or 0) > 0:
        return f"Detail & Activity Designer (sửa lỗi vòng {int(values.get('iteration', 0))})"
    return NODE_LABELS.get(node, node)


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
        personas = [_dump(p) for p in upd.get("persona_feedback", [])]
        return {"personas": personas}
    if node == "critic":
        return (upd.get("trace") or [{}])[-1]
    if node == "export":
        return {"ready": True}
    return {}


def _final_payload(thread_id: str, values: dict) -> dict:
    plan: Optional[LessonPlan5512] = values.get("draft_plan")
    req: LessonRequest = values["request"]
    verif = (
        verify_plan(plan, req.target_bai)
        if (plan and req.lesson_mode == "programming" and 16 <= req.target_bai <= 29)
        else []
    )
    return {
        "thread_id": thread_id,
        "request": _dump(req),
        "plan": _dump(plan),
        "critic_report": _dump(values.get("critic_report")),
        "persona_feedback": [_dump(p) for p in values.get("persona_feedback", [])],
        "verification": verif,
        "iterations": values.get("iteration", 0),
    }


def _validate_start_request(req: LessonRequest) -> LessonRequest:
    ratios = (req.basic_ratio, req.standard_ratio, req.advanced_ratio)
    if any(r < 0.0 or r > 1.0 for r in ratios):
        raise HTTPException(422, "Mỗi tỉ lệ phân hóa phải nằm trong khoảng 0%–100%.")
    total = sum(ratios)
    if abs(total - 1.0) > RATIO_TOLERANCE:
        raise HTTPException(422, f"Tổng tỉ lệ 3 nhóm phải bằng 100% (hiện tại {total:.0%}).")

    target_minutes = 90 if req.scope_mode == "90m_full" else 45
    topic_name = req.topic_name.strip()
    if not topic_name:
        if req.lesson_mode == "programming" and 16 <= req.target_bai <= 29:
            lesson_info = SyllabusRules.load().lesson(req.target_bai)
            topic_name = lesson_info["title"] if lesson_info else f"Bài {req.target_bai}"
        elif req.custom_material_ids:
            mats = {m["material_id"]: m for m in PDF_SERVICE.list_materials()}
            first = mats.get(req.custom_material_ids[0])
            topic_name = first["title"] if first else "Kế hoạch bài dạy từ tài liệu PDF"
        else:
            topic_name = f"Bài {req.target_bai}" if req.target_bai else "Kế hoạch bài dạy"
    return req.model_copy(update={"target_minutes": target_minutes, "topic_name": topic_name})


def _validate_resume_outline(outline: LessonOutline, target_minutes: int) -> LessonOutline:
    titles = [t.strip() for t in outline.activity_titles]
    minutes = list(outline.activity_minutes)
    if not titles or len(titles) != len(minutes):
        raise HTTPException(422, "Danh sách tên hoạt động và thời lượng không khớp.")
    if any(not t for t in titles):
        raise HTTPException(422, "Tên hoạt động không được để trống.")
    if any(m <= 0 for m in minutes):
        raise HTTPException(422, "Thời lượng mỗi hoạt động phải là số nguyên dương.")
    if sum(minutes) != target_minutes:
        raise HTTPException(422, f"Tổng số phút ({sum(minutes)}) phải bằng {target_minutes} phút.")
    return outline.model_copy(
        update={
            "objective_summary": outline.objective_summary.strip(),
            "activity_titles": titles,
            "activity_minutes": minutes,
            "worksheet_goals": [g.strip() for g in outline.worksheet_goals if g.strip()],
            "activity_bloom_levels": [list(b) for b in outline.activity_bloom_levels],
            "activity_yccd_ids": [list(y) for y in outline.activity_yccd_ids],
            "is_approved": True,
        }
    )


def _format_markdown(request: dict, plan: dict, critic: dict | None) -> str:
    rep = critic or {}
    bm = rep.get("bloom_metrics") or {}
    bai = request.get("target_bai", 0)
    title = request.get("topic_name") or (f"Bài {bai}" if bai else "Kế hoạch bài dạy")
    lines = [
        f"# KẾ HOẠCH BÀI DẠY — {f'BÀI {bai}: ' if bai else ''}{title}",
        f"- **Chế độ:** `{request.get('scope_mode', '')}` ({rep.get('total_minutes_checked', request.get('target_minutes', 45))}/{request.get('target_minutes', 45)} phút)",
        f"- **Phân hóa lớp:** {request.get('class_profile_name') or 'Tùy chỉnh'} (Cơ bản {request.get('basic_ratio', 0.3):.0%} / Đạt chuẩn {request.get('standard_ratio', 0.5):.0%} / Nâng cao {request.get('advanced_ratio', 0.2):.0%})",
        f"- **Kiểm định:** {'ĐẠT' if rep.get('is_passed') else 'CẢNH BÁO'} | Bloom Alignment: {bm.get('bloom_alignment', 0):.0%} | Bloom Coverage: {bm.get('bloom_coverage', 0):.0%}",
        "",
        "## I. MỤC TIÊU",
        f"- **Kiến thức:** {plan.get('knowledge_goals', '')}",
        f"- **Năng lực chung:** {plan.get('general_competencies', '')}",
        f"- **Năng lực Tin học:** {plan.get('cs_competencies', '')}",
        f"- **Phẩm chất:** {plan.get('qualities', '')}",
        "",
        "## II. THIẾT BỊ DẠY HỌC VÀ HỌC LIỆU",
        plan.get("teaching_materials", ""),
        "",
        "## III. TIẾN TRÌNH DẠY HỌC",
    ]
    for i, act in enumerate(plan.get("activities") or [], start=1):
        bl = ", ".join(act.get("bloom_levels") or [])
        lines += [
            f"### Hoạt động {i}: {act.get('activity_name', '')} ({act.get('duration_minutes', 0)} phút)" + (f" — [{bl}]" if bl else ""),
            f"- **Mục tiêu:** {act.get('goal', '')}",
            f"- **Nội dung:** {act.get('content', '')}",
            f"- **Sản phẩm dự kiến:** {act.get('expected_product', '')}",
            f"- **Bước 1 (Chuyển giao):** {act.get('step1_transfer', '')}",
            f"- **Bước 2 (Thực hiện):** {act.get('step2_execute', '')}",
            f"- **Bước 3 (Báo cáo):** {act.get('step3_report', '')}",
            f"- **Bước 4 (Kết luận):** {act.get('step4_conclude', '')}",
        ]
        if act.get("differentiation_notes"):
            lines.append(f"- **Phân hóa tại lớp:** {act['differentiation_notes']}")
        for c in act.get("citations") or []:
            lines.append(f"  - *Nguồn:* {c.get('doc_name', '')} (tr.{c.get('page_number', '')}): \"{str(c.get('quoted_text', ''))[:160]}...\"")
            if c.get("image_path"):
                lines.append(f"  - ![{c.get('figure_caption') or 'Hình minh họa'}]({c['image_path']})")
        lines.append("")

    if bm.get("target_distribution"):
        lines.append("## IV. PHÂN TÍCH THANG TƯ DUY BLOOM")
        lines.append("| Bậc Bloom | Mục tiêu lớp | Thực tế |")
        lines.append("|---|---|---|")
        for lvl in BLOOM_LEVELS:
            t = float((bm.get("target_distribution") or {}).get(lvl, 0))
            a = float((bm.get("actual_distribution") or {}).get(lvl, 0))
            lines.append(f"| {lvl} | {t:.1%} | {a:.1%} |")
        lines.append("")

    lines.append("## V. PHIẾU HỌC TẬP PHÂN HÓA")
    for ws in plan.get("worksheets") or []:
        pts = f" · {ws.get('points'):g} điểm" if ws.get("points") else ""
        lines += [
            f"### [{ws.get('tier', '')}] ({ws.get('bloom_level', '')}{pts})",
            ws.get("prompt_text", ""),
        ]
        if ws.get("hints"):
            lines.append("**Gợi ý:** " + "; ".join(ws["hints"]))
        if ws.get("starter_code"):
            lines += ["```python", ws["starter_code"].strip(), "```"]
        if ws.get("rubric"):
            lines.append("**Tiêu chí chấm điểm (Rubric):**")
            lines.extend(f"- {r}" for r in ws["rubric"])
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _resolve_lesson_bundle(id_or_thread: str) -> dict[str, Any]:
    # 1. Try active LangGraph thread first
    try:
        snap = GRAPH.get_state(thread_config(id_or_thread))
        if snap and snap.values and snap.values.get("draft_plan"):
            vals = snap.values
            req = vals["request"]
            return {
                "thread_id": id_or_thread,
                "request": _dump(req),
                "plan": _dump(vals["draft_plan"]),
                "critic_report": _dump(vals.get("critic_report")),
                "verification": (
                    verify_plan(vals["draft_plan"], req.target_bai)
                    if req.lesson_mode == "programming" and 16 <= req.target_bai <= 29
                    else []
                ),
                "iterations": vals.get("iteration", 0),
            }
    except Exception:
        pass
    # 2. Fallback to persisted SQLite lesson history
    saved = STORE.get_lesson(id_or_thread)
    if saved:
        return saved
    raise HTTPException(404, f"Không tìm thấy kế hoạch bài dạy '{id_or_thread}'.")


def _run_graph_stream(thread_id: str, inputs: Optional[dict]) -> Iterator[str]:
    cfg = thread_config(thread_id)
    running: set[str] = set()
    t0 = time.perf_counter()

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
            if payload.get("plan"):
                saved = STORE.save_lesson(
                    thread_id=thread_id,
                    request_dict=payload["request"],
                    plan_dict=payload["plan"],
                    critic_dict=payload.get("critic_report"),
                    verification_list=payload.get("verification") or [],
                    iterations=int(payload.get("iterations") or 1),
                )
                payload["saved_lesson_id"] = saved["id"]
                payload["version"] = saved["version"]
                latency_ms = int((time.perf_counter() - t0) * 1000)
                req_d = payload["request"]
                label = f"Bài {req_d['target_bai']} – {req_d['topic_name']}" if req_d.get("target_bai") else req_d.get("topic_name", "PDF")
                STORE.log_ai_task(
                    "lesson_plan",
                    f"Thiết kế KHBD: {label} (v{saved['version']}, {saved['status']})",
                    status="ok" if saved["status"] == "PASS" else "warn",
                    latency_ms=latency_ms,
                )
            yield sse("final", payload)
            yield sse("done", {})
    except (GeneratorExit, asyncio.CancelledError):
        raise
    except Exception as exc:
        STORE.log_ai_task("lesson_plan", f"Lỗi thiết kế KHBD: {type(exc).__name__}", status="error")
        yield sse("error", {"message": f"{type(exc).__name__}: {exc}"})


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mode": "llm" if LLM else "offline", "llm_model": LLM_NAME}


@app.get("/api/meta")
def meta() -> dict:
    rules = SyllabusRules.load()
    lessons = []
    for bai in range(16, 30):
        info = rules.lesson(bai) or {}
        ym = load_lesson_yccd_meta(bai)
        lessons.append({
            "bai_so": bai,
            "title": info.get("title", f"Bài {bai}"),
            "sgk_pages": info.get("sgk_pages", ""),
            "yccd_count": len(ym["items"]),
            "bloom_levels": ym["bloom_levels"],
            "competencies": ym["competency_codes"],
        })
    return {
        "lessons": lessons,
        "scope_modes": SCOPE_MODES,
        "bloom_levels": [{"name": b, "gdpt2018": BLOOM_TO_GDPT2018[b]} for b in BLOOM_LEVELS],
        "profiles": STORE.list_profiles(),
        "llm_mode": "llm" if LLM else "offline",
        "llm_model": LLM_NAME,
        "settings": STORE.get_settings(),
    }


@app.get("/api/dashboard/summary")
def dashboard_summary() -> dict:
    data = STORE.dashboard_summary()
    data["materials_count"] = len(PDF_SERVICE.list_materials())
    data["llm_mode"] = "llm" if LLM else "offline"
    data["llm_model"] = LLM_NAME
    return data


@app.get("/api/demo/list")
def demo_list() -> dict:
    items = []
    if DEMO_CACHE.is_dir():
        for f in sorted(DEMO_CACHE.glob("*.json")):
            try:
                raw = json.loads(f.read_text(encoding="utf-8"))
                req = raw.get("request") or {}
                items.append({
                    "scenario": f.stem,
                    "label": f"{f.stem} · Bài {req.get('target_bai', '?')} ({req.get('scope_mode', '')})",
                })
            except Exception:
                continue
    return {"scenarios": items}


@app.get("/api/demo/stream")
async def demo_stream(speed: float = 1.0, scenario: str = "") -> StreamingResponse:
    if not scenario:
        target = DEMO_CACHE / "bai20_real.json"
    else:
        if not SAFE_SCENARIO_RE.match(scenario.strip()):
            raise HTTPException(404, "Kịch bản demo không hợp lệ.")
        target = (DEMO_CACHE / f"{scenario.strip()}.json").resolve()
        if target.parent != DEMO_CACHE.resolve():
            raise HTTPException(404, "Kịch bản demo không hợp lệ.")
    if not target.is_file():
        raise HTTPException(404, f"Không tìm thấy demo cache '{scenario}'.")
    payload = json.loads(target.read_text(encoding="utf-8"))
    events = payload.get("events") or []
    delay = max(0.02, min(0.6, 0.18 / max(0.2, speed)))

    async def gen() -> AsyncIterator[str]:
        for ev in events:
            yield sse(ev.get("event", "message"), ev.get("data") or {})
            await asyncio.sleep(delay)

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)


@app.post("/api/lesson/start")
def start_lesson(req: LessonRequest) -> StreamingResponse:
    validated = _validate_start_request(req)
    tid = f"run_{uuid.uuid4().hex[:10]}"
    return StreamingResponse(
        _run_graph_stream(tid, {"request": validated, "iteration": 0, "trace": []}),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@app.post("/api/lesson/resume")
def resume_lesson(body: ResumeBody) -> StreamingResponse:
    cfg = thread_config(body.thread_id)
    snap = GRAPH.get_state(cfg)
    if not snap or not snap.values or "request" not in snap.values:
        raise HTTPException(404, "Không tìm thấy phiên thiết kế đang tạm dừng.")
    target_minutes = snap.values["request"].target_minutes
    outline = _validate_resume_outline(body.outline, target_minutes)
    GRAPH.update_state(cfg, {"outline": outline})
    return StreamingResponse(
        _run_graph_stream(body.thread_id, None),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@app.get("/api/lesson/{id_or_thread}")
def get_lesson(id_or_thread: str) -> dict:
    return _resolve_lesson_bundle(id_or_thread)


@app.get("/api/lesson/{id_or_thread}/export")
def export_lesson(id_or_thread: str, format: Literal["docx", "md", "json"] = Query("docx")) -> Response:
    bundle = _resolve_lesson_bundle(id_or_thread)
    req_d = bundle["request"]
    plan_d = bundle["plan"]
    critic_d = bundle.get("critic_report")
    verif = bundle.get("verification") or []
    bai = req_d.get("target_bai") or 0
    stem = f"KHBD_Bai{bai}_{req_d.get('scope_mode', '45m')}" if bai else f"KHBD_PDF_{req_d.get('scope_mode', '45m')}"

    if format == "json":
        raw = json.dumps(bundle, ensure_ascii=False, indent=2).encode("utf-8")
        return Response(raw, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{stem}.json"'})
    if format == "md":
        md = _format_markdown(req_d, plan_d, critic_d).encode("utf-8")
        return Response(md, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{stem}.md"'})

    settings = STORE.get_settings()
    docx_bytes = export_lesson_docx(
        req_d,
        plan_d,
        verification=verif,
        school=settings.get("school_name", ""),
        teacher=settings.get("teacher_name", ""),
        critic_report=critic_d,
        department=settings.get("department_name", "Tin học"),
    )
    return Response(
        docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{stem}.docx"'},
    )


# ---------------- Lesson History & Versioning ----------------


@app.get("/api/lessons")
def list_lessons(
    search: str = "",
    bai: Optional[int] = None,
    status: str = "",
    date_from: str = "",
    limit: int = 100,
) -> dict:
    return {"items": STORE.list_lessons(search=search, bai_so=bai, status=status, date_from=date_from, limit=limit)}


@app.get("/api/lessons/check-existing")
def check_existing_lessons(bai: int = Query(...), profile: str = "", mode: str = "") -> dict:
    return STORE.check_existing_lessons(bai_so=bai, class_profile_name=profile, scope_mode=mode)


@app.get("/api/lessons/{lesson_id}")
def get_saved_lesson(lesson_id: str) -> dict:
    item = STORE.get_lesson(lesson_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy kế hoạch bài dạy.")
    return item


@app.delete("/api/lessons/{lesson_id}")
def delete_saved_lesson(lesson_id: str) -> dict:
    if not STORE.delete_lesson(lesson_id):
        raise HTTPException(404, "Không tìm thấy kế hoạch bài dạy để xóa.")
    return {"deleted": True, "id": lesson_id}


# ---------------- Class Differentiation Profiles ----------------


@app.get("/api/profiles")
def list_profiles() -> dict:
    return {"items": STORE.list_profiles()}


@app.post("/api/profiles", status_code=201)
def create_profile(body: ProfileBody) -> dict:
    total = body.basic_ratio + body.standard_ratio + body.advanced_ratio
    if abs(total - 1.0) > RATIO_TOLERANCE:
        raise HTTPException(422, f"Tổng tỉ lệ 3 nhóm phải bằng 100% (hiện tại {total:.0%}).")
    return STORE.create_profile(body.model_dump())


@app.patch("/api/profiles/{profile_id}")
def update_profile(profile_id: str, body: ProfilePatchBody) -> dict:
    payload = body.model_dump(exclude_none=True)
    if any(k in payload for k in ("basic_ratio", "standard_ratio", "advanced_ratio")):
        cur = next((p for p in STORE.list_profiles() if p["id"] == profile_id), None)
        if not cur:
            raise HTTPException(404, "Không tìm thấy hồ sơ lớp học.")
        total = (
            payload.get("basic_ratio", cur["basic_ratio"])
            + payload.get("standard_ratio", cur["standard_ratio"])
            + payload.get("advanced_ratio", cur["advanced_ratio"])
        )
        if abs(total - 1.0) > RATIO_TOLERANCE:
            raise HTTPException(422, f"Tổng tỉ lệ 3 nhóm phải bằng 100% (hiện tại {total:.0%}).")
    updated = STORE.update_profile(profile_id, payload)
    if not updated:
        raise HTTPException(404, "Không tìm thấy hồ sơ lớp học.")
    return updated


@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: str) -> dict:
    if not STORE.delete_profile(profile_id):
        raise HTTPException(404, "Không tìm thấy hồ sơ lớp học để xóa.")
    return {"deleted": True, "id": profile_id}


# ---------------- Multimodal PDF Materials ----------------


@app.get("/api/materials")
def list_materials() -> dict:
    return {"items": PDF_SERVICE.list_materials()}


@app.get("/api/materials/lesson/{bai}")
def inspect_lesson_material(bai: int) -> dict:
    if not (16 <= bai <= 29):
        raise HTTPException(400, "Kho chuẩn hóa sẵn hỗ trợ Bài 16–29.")
    return PDF_SERVICE.inspect_lesson_corpus(bai)


@app.get("/api/materials/{material_id}")
def get_material_detail(material_id: str) -> dict:
    detail = PDF_SERVICE.get_material_detail(material_id)
    if not detail:
        raise HTTPException(404, "Không tìm thấy tài liệu PDF đã tải lên.")
    return detail


@app.post("/api/materials/upload", status_code=201)
async def upload_material_pdf(
    file: UploadFile = File(...),
    title: str = Form(""),
    category: str = Form("Tài liệu giáo viên"),
    lesson_mode: str = Form("general"),
) -> dict:
    t0 = time.perf_counter()
    raw = await file.read()
    try:
        summary = PDF_SERVICE.ingest_uploaded_pdf(
            raw,
            filename=file.filename or "upload.pdf",
            title=title,
            category=category,
            lesson_mode=lesson_mode,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    STORE.log_ai_task(
        "pdf_ingest",
        f"Xử lý PDF: {summary.title} ({summary.text_chunks_count} đoạn, {summary.figures_count} hình)",
        status="warn" if summary.encoding_warning else "ok",
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )
    return summary.model_dump()


@app.delete("/api/materials/{material_id}")
def delete_material(material_id: str) -> dict:
    if not PDF_SERVICE.delete_material(material_id):
        raise HTTPException(404, "Không tìm thấy tài liệu tải lên để xóa.")
    return {"deleted": True, "id": material_id}


# ---------------- Settings ----------------


@app.get("/api/settings")
def get_settings() -> dict:
    return STORE.get_settings()


@app.patch("/api/settings")
def update_settings(body: SettingsPatchBody) -> dict:
    return STORE.update_settings(body.model_dump(exclude_none=True))


# ---------------- Pedagogical Copilot Chat ----------------


@app.get("/api/chat/threads")
def list_chat_threads() -> dict:
    return {"items": STORE.list_chat_threads()}


@app.post("/api/chat/threads", status_code=201)
def create_chat_thread(body: CreateChatThreadBody) -> dict:
    return STORE.create_chat_thread(title=body.title, target_bai=body.target_bai)


@app.get("/api/chat/threads/{chat_thread_id}")
def get_chat_thread(chat_thread_id: str) -> dict:
    thread = STORE.get_chat_thread(chat_thread_id)
    if not thread:
        raise HTTPException(404, "Không tìm thấy đoạn hội thoại.")
    return thread


@app.delete("/api/chat/threads/{chat_thread_id}")
def delete_chat_thread(chat_thread_id: str) -> dict:
    if not STORE.delete_chat_thread(chat_thread_id):
        raise HTTPException(404, "Không tìm thấy đoạn hội thoại.")
    return {"deleted": True, "id": chat_thread_id}


@app.post("/api/chat")
def chat_endpoint(body: ChatBody) -> dict:
    t0 = time.perf_counter()
    tid = body.chat_thread_id
    thread = STORE.get_chat_thread(tid) if tid else None
    if thread is None:
        thread = STORE.create_chat_thread(title=body.message[:48], target_bai=body.target_bai)
        tid = thread["id"]

    plan = req = critic = None
    chunks = []
    if body.lesson_id:
        try:
            bundle = _resolve_lesson_bundle(body.lesson_id)
            req = LessonRequest.model_validate(bundle["request"])
            plan = LessonPlan5512.model_validate(bundle["plan"])
            if bundle.get("critic_report"):
                critic = CriticReport.model_validate(bundle["critic_report"])
            for act in plan.activities:
                chunks.extend(act.citations)
        except HTTPException:
            pass

    reply = CHATBOT.respond(
        body.message,
        target_bai=body.target_bai,
        history=thread.get("messages", []),
        request=req,
        plan=plan,
        chunks=chunks,
        critic_report=critic,
        scope_all=body.scope_all,
        command=body.command,
    )
    if reply.intent == "edit" and reply.ok and reply.plan is not None and body.lesson_id and req is not None:
        resolved_tid = body.lesson_id if body.lesson_id.startswith("run_") else (
            (STORE.get_lesson(body.lesson_id) or {}).get("thread_id", body.lesson_id)
        )
        STORE.save_lesson(
            thread_id=resolved_tid,
            request_dict=req.model_dump(),
            plan_dict=reply.plan.model_dump(),
            critic_dict=reply.critic_report.model_dump() if reply.critic_report else None,
            verification_list=reply.verification,
        )
        try:
            cfg = thread_config(resolved_tid)
            if GRAPH.get_state(cfg).values:
                GRAPH.update_state(cfg, {"draft_plan": reply.plan, "critic_report": reply.critic_report})
        except Exception:
            pass
    out = reply.to_dict()
    out["chat_thread_id"] = tid

    new_title = body.message[:48] if not thread.get("messages") else None
    STORE.append_chat_messages(
        tid,
        [
            {"role": "user", "content": body.message},
            {"role": "assistant", "content": reply.answer, "intent": reply.intent, "mode": reply.mode, "citations": reply.citations, "generated_quiz": reply.generated_quiz, "generated_worksheets": reply.generated_worksheets},
        ],
        title=new_title,
    )
    STORE.log_ai_task(
        "ai_chat",
        f"Trợ lý AI ({reply.intent}): {body.message[:60]}",
        status="ok" if reply.ok else "warn",
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )
    return out


# ---------------------------------------------------------------------------
# Static mounts (Figures + Frontend SPA)
# ---------------------------------------------------------------------------

FIGURES_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_FIGURES_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/figures", StaticFiles(directory=str(FIGURES_DIR)), name="figures")
app.mount("/upload-figures", StaticFiles(directory=str(UPLOAD_FIGURES_DIR)), name="upload-figures")

if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

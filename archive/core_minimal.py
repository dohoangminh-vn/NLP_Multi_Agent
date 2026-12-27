"""Ultra-compact Multi-Agent Lesson Plan Core (Tin hoc 10 KNTT, Bai 16-29)."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any, Callable, Literal, TypedDict
import operator

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

CHUNKS_PATH = Path("data/processed/chunks_grouped.jsonl")
FIGURES_CHUNKS_PATH = Path("data/processed/figure_chunks.jsonl")
MAX_ITERATIONS = 3
FORBIDDEN_IMPORTS = {"os", "sys", "subprocess", "shutil", "socket", "pathlib", "ctypes"}
FORBIDDEN_CALLS = {"eval", "exec", "open", "__import__", "compile"}
TOKEN_RE = re.compile(r"\w+", re.UNICODE)

# --- Schemas ---
ScopeMode = Literal["45m_theory", "45m_practice", "90m_full"]


class LessonRequest(BaseModel):
    target_bai: int = Field(..., ge=16, le=29)
    topic_name: str = ""
    scope_mode: ScopeMode = "45m_theory"
    target_minutes: int = 45
    basic_ratio: float = 0.3
    standard_ratio: float = 0.5
    advanced_ratio: float = 0.2


class SourceCitation(BaseModel):
    doc_name: str
    bai_so: int
    section_title: str = ""
    page_number: int
    quoted_text: str = ""
    image_path: str | None = None
    figure_caption: str | None = None


class LessonOutline(BaseModel):
    objective_summary: str = ""
    activity_titles: list[str] = Field(default_factory=list)
    activity_minutes: list[int] = Field(default_factory=list)
    worksheet_goals: list[str] = Field(default_factory=list)


class Activity5512(BaseModel):
    activity_name: str
    duration_minutes: int
    goal: str = ""
    content: str = ""
    expected_product: str = ""
    step1_transfer: str = ""
    step2_execute: str = ""
    step3_report: str = ""
    step4_conclude: str = ""
    citations: list[SourceCitation] = Field(default_factory=list)


class TestCase(BaseModel):
    stdin_data: str = ""
    expected_stdout: str = ""
    is_edge_case: bool = False


class WorksheetItem(BaseModel):
    tier: str
    bloom_level: str = ""
    prompt_text: str = ""
    starter_code: str = ""
    solution_code: str = ""
    test_cases: list[TestCase] = Field(default_factory=list)


class LessonPlan5512(BaseModel):
    knowledge_goals: str = ""
    general_competencies: str = ""
    cs_competencies: str = ""
    qualities: str = ""
    teaching_materials: str = ""
    activities: list[Activity5512] = Field(default_factory=list)
    worksheets: list[WorksheetItem] = Field(default_factory=list)


class CriticReport(BaseModel):
    is_passed: bool = False
    ast_violations: list[str] = Field(default_factory=list)
    sandbox_failures: list[str] = Field(default_factory=list)
    total_minutes_checked: int = 0
    revision_instructions: str = ""


class GraphState(TypedDict, total=False):
    request: LessonRequest
    retrieved_chunks: list[SourceCitation]
    profile: dict[str, Any]
    outline: LessonOutline
    draft_plan: LessonPlan5512
    critic_report: CriticReport
    iteration: int
    trace: Annotated[list[dict[str, Any]], operator.add]


# --- LLM Helper ---
class LLMWrapper:
    def __init__(self, model: Any, name: str):
        self._model = model
        self.name = name

    def complete(self, system: str, user: str) -> str:
        resp = self._model.invoke([("system", system), ("human", user)])
        content = getattr(resp, "content", resp)
        if isinstance(content, list):
            return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
        return str(content)


def load_llm(offline: bool = False) -> LLMWrapper | None:
    load_dotenv()
    model_name = os.getenv("LLM_MODEL", "").strip()
    if offline or not model_name:
        return None
    provider = os.getenv("LLM_PROVIDER", "google_genai").strip().lower()
    if provider in {"google_genai", "gemini"}:
        from langchain_google_genai import ChatGoogleGenerativeAI
        return LLMWrapper(ChatGoogleGenerativeAI(model=model_name, temperature=0), model_name)
    if provider == "groq":
        from langchain_groq import ChatGroq
        return LLMWrapper(ChatGroq(model=model_name, temperature=0), model_name)
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return LLMWrapper(ChatOpenAI(model=model_name, temperature=0), model_name)
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")


def extract_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    fenced = re.findall(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.S | re.I)
    for cand in fenced + [text]:
        cand = cand.strip()
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            start, end = cand.find("{"), cand.rfind("}")
            if start != -1 and end > start:
                try:
                    obj = json.loads(cand[start : end + 1])
                    if isinstance(obj, dict):
                        return obj
                except json.JSONDecodeError:
                    pass
    return None


# --- Safety & Sandbox ---
def check_ast(code: str, target_bai: int) -> list[str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"SyntaxError: {exc.msg} (line {exc.lineno})"]
    issues: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    issues.append(f"Forbidden import: {root}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in FORBIDDEN_IMPORTS:
                issues.append(f"Forbidden import from: {root}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                issues.append(f"Forbidden call: {node.func.id}()")
        elif isinstance(node, (ast.ClassDef, ast.AsyncFunctionDef, ast.Yield, ast.YieldFrom)):
            issues.append(f"Out-of-curriculum construct: {type(node).__name__}")
        elif target_bai < 20 and isinstance(node, (ast.For, ast.While)):
            issues.append(f"Loop {type(node).__name__} used before Bai 20")
        elif target_bai < 26 and isinstance(node, ast.FunctionDef):
            issues.append("FunctionDef (def) used before Bai 26")
    return sorted(set(issues))


def run_sandbox(code: str, test_cases: list[TestCase], timeout_s: float = 2.0) -> list[str]:
    failures: list[str] = []
    for idx, tc in enumerate(test_cases, 1):
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", code],
                input=tc.stdin_data,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            failures.append(f"Test {idx}: timeout>{timeout_s}s")
            continue
        if proc.returncode != 0:
            err = (proc.stderr or "").strip().splitlines()
            failures.append(f"Test {idx}: runtime error ({err[-1] if err else proc.returncode})")
            continue
        actual = proc.stdout.strip().replace("\r\n", "\n")
        expected = tc.expected_stdout.strip().replace("\r\n", "\n")
        if actual != expected:
            failures.append(f"Test {idx}: expected {expected!r}, got {actual!r}")
    return failures


# --- Deterministic Fallbacks ---
def _offline_worksheets(bai: int) -> list[WorksheetItem]:
    if bai < 20:
        return [
            WorksheetItem(
                tier="Cơ bản", bloom_level="Nhận biết",
                prompt_text="Nhập hai số nguyên a, b (mỗi số trên một dòng) và in tổng a + b.",
                starter_code="a = int(input())\nb = int(input())\n# In tổng\n",
                solution_code="a = int(input())\nb = int(input())\nprint(a + b)\n",
                test_cases=[TestCase(stdin_data="3\n5\n", expected_stdout="8"), TestCase(stdin_data="-2\n2\n", expected_stdout="0", is_edge_case=True)],
            ),
            WorksheetItem(
                tier="Đạt chuẩn", bloom_level="Thông hiểu",
                prompt_text="Nhập số nguyên n, in 'Chan' nếu n chẵn, ngược lại in 'Le'.",
                starter_code="n = int(input())\n",
                solution_code="n = int(input())\nprint('Chan' if n % 2 == 0 else 'Le')\n",
                test_cases=[TestCase(stdin_data="4\n", expected_stdout="Chan"), TestCase(stdin_data="7\n", expected_stdout="Le")],
            ),
            WorksheetItem(
                tier="Nâng cao", bloom_level="Vận dụng",
                prompt_text="Nhập 3 số nguyên a, b, c (mỗi số một dòng), in số lớn nhất.",
                starter_code="a = int(input())\nb = int(input())\nc = int(input())\n",
                solution_code="a = int(input())\nb = int(input())\nc = int(input())\nm = a\nif b > m:\n    m = b\nif c > m:\n    m = c\nprint(m)\n",
                test_cases=[TestCase(stdin_data="2\n9\n5\n", expected_stdout="9"), TestCase(stdin_data="-1\n-5\n-3\n", expected_stdout="-1", is_edge_case=True)],
            ),
        ]
    if bai < 26:
        return [
            WorksheetItem(
                tier="Cơ bản", bloom_level="Nhận biết",
                prompt_text="Nhập số nguyên dương n, tính và in tổng S = 1 + 2 + ... + n.",
                starter_code="n = int(input())\ns = 0\n",
                solution_code="n = int(input())\ns = 0\nfor i in range(1, n + 1):\n    s += i\nprint(s)\n",
                test_cases=[TestCase(stdin_data="5\n", expected_stdout="15"), TestCase(stdin_data="0\n", expected_stdout="0", is_edge_case=True)],
            ),
            WorksheetItem(
                tier="Đạt chuẩn", bloom_level="Thông hiểu",
                prompt_text="Nhập số nguyên dương n, đếm số lượng số chẵn trong đoạn [1, n].",
                starter_code="n = int(input())\ncnt = 0\n",
                solution_code="n = int(input())\ncnt = 0\nfor i in range(1, n + 1):\n    if i % 2 == 0:\n        cnt += 1\nprint(cnt)\n",
                test_cases=[TestCase(stdin_data="10\n", expected_stdout="5"), TestCase(stdin_data="1\n", expected_stdout="0", is_edge_case=True)],
            ),
            WorksheetItem(
                tier="Nâng cao", bloom_level="Vận dụng",
                prompt_text="Nhập số nguyên dương n, tính tổng bình phương 1^2 + 2^2 + ... + n^2.",
                starter_code="n = int(input())\n",
                solution_code="n = int(input())\ntotal = 0\nfor i in range(1, n + 1):\n    total += i * i\nprint(total)\n",
                test_cases=[TestCase(stdin_data="3\n", expected_stdout="14"), TestCase(stdin_data="4\n", expected_stdout="30")],
            ),
        ]
    return [
        WorksheetItem(
            tier="Cơ bản", bloom_level="Nhận biết",
            prompt_text="Viết hàm binh_phuong(x) trả về x*x. Nhập x và in kết quả.",
            starter_code="def binh_phuong(x):\n    pass\n",
            solution_code="def binh_phuong(x):\n    return x * x\n\nx = int(input())\nprint(binh_phuong(x))\n",
            test_cases=[TestCase(stdin_data="4\n", expected_stdout="16"), TestCase(stdin_data="-3\n", expected_stdout="9", is_edge_case=True)],
        ),
        WorksheetItem(
            tier="Đạt chuẩn", bloom_level="Thông hiểu",
            prompt_text="Viết hàm ucln(a, b) tìm ước chung lớn nhất. Nhập a, b (2 dòng) và in UCLN.",
            starter_code="def ucln(a, b):\n    pass\n",
            solution_code="def ucln(a, b):\n    while b != 0:\n        a, b = b, a % b\n    return abs(a)\n\na = int(input())\nb = int(input())\nprint(ucln(a, b))\n",
            test_cases=[TestCase(stdin_data="12\n18\n", expected_stdout="6"), TestCase(stdin_data="7\n5\n", expected_stdout="1", is_edge_case=True)],
        ),
        WorksheetItem(
            tier="Nâng cao", bloom_level="Vận dụng",
            prompt_text="Viết hàm la_nguyen_to(n) trả về 'YES'/'NO' kiểm tra số nguyên tố.",
            starter_code="def la_nguyen_to(n):\n    pass\n",
            solution_code="def la_nguyen_to(n):\n    if n < 2:\n        return False\n    d = 2\n    while d * d <= n:\n        if n % d == 0:\n            return False\n        d += 1\n    return True\n\nn = int(input())\nprint('YES' if la_nguyen_to(n) else 'NO')\n",
            test_cases=[TestCase(stdin_data="11\n", expected_stdout="YES"), TestCase(stdin_data="1\n", expected_stdout="NO", is_edge_case=True)],
        ),
    ]


# --- 5 Core Agents ---
def retriever_node(state: GraphState) -> dict[str, Any]:
    req = state["request"]
    query_tokens = set(TOKEN_RE.findall(req.topic_name.lower()))
    candidates: list[tuple[int, int, SourceCitation]] = []
    if CHUNKS_PATH.is_file():
        with CHUNKS_PATH.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                md = row.get("metadata", {})
                if md.get("bai_so") != req.target_bai:
                    continue
                content = (row.get("content") or "").strip()
                if not content:
                    continue
                text_tokens = set(TOKEN_RE.findall(f"{md.get('ten_bai', '')} {md.get('muc', '')} {content}".lower()))
                overlap = len(query_tokens & text_tokens)
                cit = SourceCitation(
                    doc_name=str(md.get("doc_name", "SGK Tin học 10 KNTT")),
                    bai_so=req.target_bai,
                    section_title=str(md.get("muc") or md.get("ten_bai") or ""),
                    page_number=int(md.get("page_number") or 0),
                    quoted_text=content[:320],
                )
                candidates.append((overlap, len(content), cit))
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    text_chunks = [c[2] for c in candidates[:5]]

    fig_chunks: list[SourceCitation] = []
    if FIGURES_CHUNKS_PATH.is_file():
        with FIGURES_CHUNKS_PATH.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                md = row.get("metadata", {})
                if md.get("bai_so") != req.target_bai:
                    continue
                img_path = md.get("image_path")
                if not img_path or not Path(img_path).is_file():
                    continue
                fig_chunks.append(
                    SourceCitation(
                        doc_name=str(md.get("doc_name", "SGK Tin học 10 KNTT")),
                        bai_so=req.target_bai,
                        section_title=str(md.get("muc") or md.get("ten_bai") or ""),
                        page_number=int(md.get("page_number") or 0),
                        quoted_text=(row.get("content") or "").strip()[:320],
                        image_path=str(img_path),
                        figure_caption=str(md.get("figure_caption") or "Hình minh họa SGK"),
                    )
                )
                if len(fig_chunks) >= 3:
                    break
    return {"retrieved_chunks": text_chunks + fig_chunks}


def profiler_node(state: GraphState) -> dict[str, Any]:
    req = state["request"]
    total = req.target_minutes
    d1 = max(3, round(total * 0.11))
    d2 = max(10, round(total * 0.40))
    d3 = max(10, round(total * 0.33))
    d4 = total - (d1 + d2 + d3)
    return {
        "profile": {
            "durations": [d1, d2, d3, d4],
            "tiers": {
                "Cơ bản": req.basic_ratio,
                "Đạt chuẩn": req.standard_ratio,
                "Nâng cao": req.advanced_ratio,
            },
        }
    }


def make_outline_node(llm: LLMWrapper | None) -> Callable[[GraphState], dict[str, Any]]:
    def outline_node(state: GraphState) -> dict[str, Any]:
        req, chunks, profile = state["request"], state.get("retrieved_chunks", []), state["profile"]
        d = profile["durations"]
        titles = [
            "Hoạt động 1: Khởi động",
            "Hoạt động 2: Hình thành kiến thức mới",
            "Hoạt động 3: Luyện tập",
            "Hoạt động 4: Vận dụng",
        ]
        fallback = LessonOutline(
            objective_summary=f"Giúp HS nắm vững kiến thức trọng tâm Bài {req.target_bai} ({req.topic_name or 'Tin học 10 KNTT'}).",
            activity_titles=titles,
            activity_minutes=d,
            worksheet_goals=[f"Cơ bản ({req.basic_ratio:.0%})", f"Đạt chuẩn ({req.standard_ratio:.0%})", f"Nâng cao ({req.advanced_ratio:.0%})"],
        )
        if llm is None:
            return {"outline": fallback}
        ctx = "\n".join(f"- [tr.{c.page_number}] {c.quoted_text[:180]}" for c in chunks)
        prompt = (
            f"Lập khung giáo án CV 5512 Bài {req.target_bai} ({req.topic_name}), {req.target_minutes} phút.\n"
            f"Nguồn:\n{ctx}\nTrả JSON đúng schema: objective_summary, activity_titles (4 mục), "
            f"activity_minutes (4 số nguyên tổng = {req.target_minutes}), worksheet_goals (3 mục)."
        )
        data = extract_json(llm.complete("Bạn là chuyên gia sư phạm Tin học 10.", prompt))
        if not data:
            return {"outline": fallback}
        try:
            out = LessonOutline.model_validate(data)
            if len(out.activity_minutes) != 4 or sum(out.activity_minutes) != req.target_minutes:
                out.activity_minutes = d
            return {"outline": out}
        except Exception:
            return {"outline": fallback}

    return outline_node


def make_designer_node(llm: LLMWrapper | None) -> Callable[[GraphState], dict[str, Any]]:
    def designer_node(state: GraphState) -> dict[str, Any]:
        req = state["request"]
        chunks = state.get("retrieved_chunks", [])
        outline = state["outline"]
        prev_report = state.get("critic_report")
        topic = req.topic_name or f"Bài {req.target_bai} - Tin học 10 KNTT"

        text_chunks = [c for c in chunks if not c.image_path]
        fig_chunks = [c for c in chunks if c.image_path]
        activities = [
            Activity5512(
                activity_name=title,
                duration_minutes=mins,
                goal=f"Đạt mục tiêu phần {title.split(':')[-1].strip()} cho {topic}.",
                content=f"Tổ chức học tập theo ngữ liệu SGK Bài {req.target_bai} (trọng tâm: {text_chunks[0].section_title if text_chunks else topic}).",
                expected_product="Câu trả lời thảo luận hoặc đoạn mã Python chạy đúng test case.",
                step1_transfer="GV giao nhiệm vụ và tiêu chí đánh giá rõ ràng.",
                step2_execute="HS thực hiện cá nhân/nhóm trên phiếu học tập phân hóa.",
                step3_report="Đại diện HS trình bày lời giải và giải thích thuật toán.",
                step4_conclude="GV nhận xét, chốt kiến thức chuẩn và lưu ý lỗi thường gặp.",
                citations=(text_chunks[:2] + fig_chunks) if idx == 1 else text_chunks[:1],
            )
            for idx, (title, mins) in enumerate(zip(outline.activity_titles, outline.activity_minutes))
        ]
        fallback = LessonPlan5512(
            knowledge_goals=outline.objective_summary,
            general_competencies="Tự chủ và tự học, giải quyết vấn đề và sáng tạo.",
            cs_competencies="NLc: Giải quyết vấn đề với sự trợ giúp của máy tính (lập trình Python).",
            qualities="Chăm chỉ, trung thực, trách nhiệm khi thực hành.",
            teaching_materials=f"SGK/SBT Tin học 10 KNTT (Bài {req.target_bai}), máy tính có Python 3.",
            activities=activities,
            worksheets=_offline_worksheets(req.target_bai),
        )
        if llm is None:
            return {"draft_plan": fallback}
        ctx = "\n".join(
            f"- [{c.doc_name} tr.{c.page_number}"
            + (f" | HÌNH: {c.figure_caption} ({c.image_path})" if c.image_path else "")
            + f"] {c.quoted_text}"
            for c in chunks
        )
        rev = f"\nLƯU Ý SỬA LỖI VÒNG TRƯỚC:\n{prev_report.revision_instructions}" if prev_report else ""
        prompt = (
            f"Soạn giáo án CV 5512 JSON cho Bài {req.target_bai} ({topic}), tổng {req.target_minutes} phút.\n"
            f"Khung: {outline.model_dump_json()}\nNguồn:\n{ctx}{rev}\n"
            "Trả JSON đúng schema LessonPlan5512 (knowledge_goals, general_competencies, cs_competencies, qualities, "
            "teaching_materials, activities [4 mục có đủ 4 bước], worksheets [3 mục Cơ bản/Đạt chuẩn/Nâng cao với solution_code & test_cases])."
        )
        data = extract_json(llm.complete("Bạn là giáo viên Tin học 10 giỏi, luôn xuất JSON hợp lệ.", prompt))
        if not data:
            return {"draft_plan": fallback}
        try:
            plan = LessonPlan5512.model_validate(data)
            if not plan.activities or not plan.worksheets:
                return {"draft_plan": fallback}
            return {"draft_plan": plan}
        except Exception:
            return {"draft_plan": fallback}

    return designer_node


def critic_node(state: GraphState) -> dict[str, Any]:
    req, plan = state["request"], state["draft_plan"]
    iteration = int(state.get("iteration", 0)) + 1
    ast_violations: list[str] = []
    sandbox_failures: list[str] = []

    total_mins = sum(a.duration_minutes for a in plan.activities)
    for ws in plan.worksheets:
        v = check_ast(ws.solution_code, req.target_bai)
        ast_violations.extend(f"[{ws.tier}] {msg}" for msg in v)
        if not v and ws.test_cases:
            f = run_sandbox(ws.solution_code, ws.test_cases)
            sandbox_failures.extend(f"[{ws.tier}] {msg}" for msg in f)

    rev_parts: list[str] = []
    if total_mins != req.target_minutes:
        rev_parts.append(f"Tổng thời lượng là {total_mins} phút, phải đúng {req.target_minutes} phút.")
    if ast_violations:
        rev_parts.append("Vi phạm AST: " + "; ".join(ast_violations))
    if sandbox_failures:
        rev_parts.append("Lỗi test sandbox: " + "; ".join(sandbox_failures))

    report = CriticReport(
        is_passed=(total_mins == req.target_minutes and not ast_violations and not sandbox_failures),
        ast_violations=ast_violations,
        sandbox_failures=sandbox_failures,
        total_minutes_checked=total_mins,
        revision_instructions="\n".join(rev_parts),
    )
    return {
        "critic_report": report,
        "iteration": iteration,
        "trace": [{"iteration": iteration, "is_passed": report.is_passed, "minutes": total_mins}],
    }


def _route_after_critic(state: GraphState) -> str:
    rep = state["critic_report"]
    if rep.is_passed or int(state.get("iteration", 0)) >= MAX_ITERATIONS:
        return END
    return "detail_designer"


def build_graph(llm: LLMWrapper | None = None):
    g = StateGraph(GraphState)
    g.add_node("retriever", retriever_node)
    g.add_node("profiler", profiler_node)
    g.add_node("outline_planner", make_outline_node(llm))
    g.add_node("detail_designer", make_designer_node(llm))
    g.add_node("critic", critic_node)
    g.add_edge(START, "retriever")
    g.add_edge(START, "profiler")
    g.add_edge(["retriever", "profiler"], "outline_planner")
    g.add_edge("outline_planner", "detail_designer")
    g.add_edge("detail_designer", "critic")
    g.add_conditional_edges("critic", _route_after_critic, {END: END, "detail_designer": "detail_designer"})
    return g.compile()


def format_markdown(state: GraphState) -> str:
    req, plan, rep = state["request"], state["draft_plan"], state["critic_report"]
    lines = [
        f"# GIÁO ÁN TIN HỌC 10 (CV 5512) — BÀI {req.target_bai}",
        f"- **Chủ đề:** {req.topic_name or 'Tin học 10 KNTT'} | **Thời lượng:** {rep.total_minutes_checked}/{req.target_minutes} phút | **Chế độ:** `{req.scope_mode}`",
        f"- **Critic:** {'PASS' if rep.is_passed else 'WARN'} (vòng {state.get('iteration', 1)}, AST lỗi: {len(rep.ast_violations)}, Sandbox lỗi: {len(rep.sandbox_failures)})",
        "",
        "## I. MỤC TIÊU",
        f"- **Kiến thức:** {plan.knowledge_goals}",
        f"- **Năng lực chung:** {plan.general_competencies}",
        f"- **Năng lực Tin học:** {plan.cs_competencies}",
        f"- **Phẩm chất:** {plan.qualities}",
        "",
        "## II. THIẾT BỊ DẠY HỌC VÀ HỌC LIỆU",
        plan.teaching_materials,
        "",
        "## III. TIẾN TRÌNH DẠY HỌC",
    ]
    for act in plan.activities:
        lines += [
            f"### {act.activity_name} ({act.duration_minutes} phút)",
            f"- **Mục tiêu:** {act.goal}",
            f"- **Nội dung:** {act.content}",
            f"- **Sản phẩm:** {act.expected_product}",
            f"- **Tổ chức thực hiện:** B1: {act.step1_transfer} | B2: {act.step2_execute} | B3: {act.step3_report} | B4: {act.step4_conclude}",
        ]
        for c in act.citations:
            lines.append(f"  - *Nguồn:* {c.doc_name} (tr.{c.page_number}): \"{c.quoted_text[:120]}...\"")
            if c.image_path:
                lines.append(f"  - ![{c.figure_caption or 'Hình minh họa SGK'}]({c.image_path})")
        lines.append("")
    lines.append("## IV. PHIẾU HỌC TẬP PHÂN HÓA")
    for ws in plan.worksheets:
        lines += [
            f"### [{ws.tier}] ({ws.bloom_level})",
            ws.prompt_text,
            "```python",
            ws.solution_code.strip(),
            "```",
            "",
        ]
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-Agent Lesson Plan Core (Tin hoc 10 KNTT)")
    parser.add_argument("--bai", type=int, default=20, choices=range(16, 30), help="Bài học (16-29)")
    parser.add_argument("--topic", type=str, default="", help="Tên chủ đề/từ khóa truy xuất")
    parser.add_argument("--minutes", type=int, default=45, help="Thời lượng tiết học (45 hoặc 90)")
    parser.add_argument("--mode", type=str, default="45m_theory", choices=["45m_theory", "45m_practice", "90m_full"])
    parser.add_argument("--offline", action="store_true", help="Chạy chế độ offline không gọi LLM")
    parser.add_argument("--out", type=str, default="", help="Đường dẫn lưu file Markdown")
    args = parser.parse_args()

    llm = load_llm(offline=args.offline)
    app = build_graph(llm=llm)
    req = LessonRequest(target_bai=args.bai, topic_name=args.topic, scope_mode=args.mode, target_minutes=args.minutes)
    final_state = app.invoke({"request": req, "iteration": 0, "trace": []})
    md = format_markdown(final_state)

    rep = final_state["critic_report"]
    print(
        f"[Summary] mode={'online:' + llm.name if llm else 'offline'} | "
        f"citations={len(final_state.get('retrieved_chunks', []))} | "
        f"iterations={final_state['iteration']} | "
        f"minutes={rep.total_minutes_checked}/{req.target_minutes} | "
        f"critic={'PASS' if rep.is_passed else 'WARN'}"
    )
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"[Saved] {args.out}")
    else:
        print("\n" + md)


if __name__ == "__main__":
    main()

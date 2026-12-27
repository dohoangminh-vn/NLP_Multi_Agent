"""Trợ lý chat Tin học 10 dành cho giáo viên thiết kế hoạt động giảng dạy.

5 năng lực cốt lõi:
1. `qa` (`/hoidap`): Hỏi đáp học liệu SGK/SBT/CT 2018 bằng Hybrid Search (mặc định lọc cứng
   `bai_so <= bài đang chọn`; hỗ trợ bật `scope_all=True` để so sánh toàn bộ Bài 16–29).
2. `plan_qa` (`/giaithich`): Đọc & giải thích trực tiếp kế hoạch bài dạy đang mở (`draft_plan` + `critic_report`).
3. `edit` (`/suagiaoan`): Sửa kế hoạch bài dạy (đổi phút tất định hoặc sửa nội dung LLM + kiểm định AST + Sandbox + Bloom Critic).
4. `generate_coding` (`/sinhbaitap`): Sinh bài tập lập trình Python mới + kiểm định AST Guard & Sandbox
   (tự sửa 1 vòng nếu lỗi).
5. `generate_quiz` (`/tracnghiem`): Sinh câu hỏi trắc nghiệm / điền khuyết gắn bậc tư duy Bloom & rubric.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.agents.critic import CriticAgent, CriticConfig
from src.agents.detail_designer import DetailDesigner
from src.agents.profiler import build_profile
from src.prompts import load_prompt
from src.schemas import CriticReport, LessonPlan5512, LessonRequest, SourceCitation, WorksheetItem
from src.tools.ast_guard import SyllabusGuard, SyllabusRules, scope_summary, strip_accents, worksheet_label
from src.tools.code_sandbox import verify_plan, verify_worksheets
from src.utils.llm import LLMClient, extract_json

MIN_ACTIVITY_MINUTES = 3
MAX_HISTORY = 8
MINUTE_VERBS = ("tang", "giam", "dat", "doi", "chinh", "them", "bot", "cho")
EDIT_FIRST_WORDS = {"sua", "doi", "tang", "giam", "them", "bot", "thay", "viet", "chinh", "rut", "keo", "xoa", "lam", "bo sung"}
QUESTION_MARKS = ("?", "la gi", "the nao", "tai sao", "vi sao", "khac gi", "giai thich", "cho vi du",
                  "co the", "lam sao", "nhu nao", "o dau")
_ACT_KEYS = {"khoi dong": 0, "hinh thanh": 1, "luyen tap": 2, "van dung": 3}
_ACTIVITY_RE = re.compile("|".join(_ACT_KEYS))

SLASH_COMMANDS: Dict[str, str] = {
    "/hoidap": "qa",
    "/qa": "qa",
    "/giaithich": "plan_qa",
    "/giaoan": "plan_qa",
    "/suagiaoan": "edit",
    "/sua": "edit",
    "/sinhbaitap": "generate_coding",
    "/baitap": "generate_coding",
    "/tracnghiem": "generate_quiz",
    "/quiz": "generate_quiz",
}

VALID_INTENTS = {"general", "qa", "plan_qa", "edit", "generate_coding", "generate_quiz"}
WORKSHEET_BANK_PATH = Path(__file__).resolve().parents[1] / "prompts" / "worksheet_bank.json"

_CS_KEYWORDS = (
    "range", "for ", "while", "list", "def ", "ham ", "bien ", "xau", "ki tu", "ky tu",
    "if ", "else", "elif", "print", "input", "int(", "float(", "str(", "len(", "append",
    "sgk", "sbt", "ct 2018", "tt32", "python", "code", "vong lap", "re nhanh", "danh sach",
    "phieu", "test", "giao an", "hoat dong", "phut", "bloom", "bai 1", "bai 2",
)
_GREETING_EXACT = {
    "hi", "hello", "hey", "alo", "chao", "xin chao", "chao ban", "chao em", "chao tro ly",
    "chao bot", "chao ai", "chao m", "chao may", "chao cau", "yo", "good morning", "good afternoon",
    "good evening", "cam on", "cam on ban", "cam on nhe", "cam on nha", "thanks", "thank you", "tks",
    "ok", "oke", "okay", "uk", "uh", "duoc roi", "hay qua", "tuyet voi", "tam biet", "bye",
}
_CAPABILITY_PATTERNS = (
    r"\b(lam duoc|co the lam|giup duoc|ho tro duoc)\s+(nhung\s+)?(gi|dieu gi|viec gi)\b",
    r"\b(ban|m|may|cau|bot|tro ly|chatbot|ai)\s+(la ai|co nhung chuc nang|co chuc nang|biet lam|lam duoc|co the lam)\b",
    r"\b(chuc nang|tinh nang|kha nang)\s+(cua\s+)?(ban|m|may|bot|tro ly|chatbot|app|ung dung)?\b",
    r"\b(huong dan|cach)\s+(su dung|dung)\s+(ban|bot|tro ly|chatbot|lenh)\b",
    r"\b(co nhung lenh nao|lenh nao|slash command)\b",
    r"^(ban|m|may|cau)\s+(co khoe khong|ten gi|ten la gi)\b",
)


def _is_general_chat(m: str) -> bool:
    """Nhận diện các câu chào hỏi, cảm ơn hoặc hỏi về bản thân/chức năng của trợ lý."""
    clean = re.sub(r"[?!.,~]+", " ", m).strip()
    clean = " ".join(clean.split())
    if not clean:
        return True
    if clean in _GREETING_EXACT:
        return True
    if re.match(r"^(xin\s+chao|chao\s+(ban|tro ly|bot|ai|m|may|cau)|hello|hi|hey|cam\s+on)\b", clean) and len(clean.split()) <= 6:
        if not any(kw in f"{clean} " for kw in _CS_KEYWORDS):
            return True
    for pat in _CAPABILITY_PATTERNS:
        if re.search(pat, clean):
            # Tránh bắt nhầm câu hỏi chuyên môn như "hàm range có thể làm gì?"
            if not any(kw in f"{clean} " for kw in ("range", "for ", "while", "list", "def ", "ham ", "python", "xau", "danh sach")):
                return True
    return False


def _norm(text: str) -> str:
    return " ".join(strip_accents(text or "").lower().split())


def parse_slash_command(message: str) -> Tuple[Optional[str], str]:
    """Tách lệnh `/` ở đầu tin nhắn. VD: `'/sinhbaitap 2 bài mức nâng cao'` → `('generate_coding', '2 bài mức nâng cao')`."""
    raw = (message or "").strip()
    if not raw.startswith("/"):
        return None, raw
    parts = raw.split(None, 1)
    cmd = parts[0].lower()
    if cmd in SLASH_COMMANDS:
        rest = parts[1].strip() if len(parts) > 1 else ""
        return SLASH_COMMANDS[cmd], rest
    return None, raw


@dataclass
class ChatReply:
    intent: str  # "general" | "qa" | "plan_qa" | "edit" | "generate_coding" | "generate_quiz"
    answer: str
    mode: str  # "llm" | "offline"
    citations: List[dict] = field(default_factory=list)
    ok: bool = True
    changes: List[str] = field(default_factory=list)
    plan: Optional[LessonPlan5512] = None
    critic_report: Optional[CriticReport] = None
    verification: List[dict] = field(default_factory=list)
    generated_worksheets: List[dict] = field(default_factory=list)
    generated_quiz: Optional[dict] = None
    scope_bai: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "intent": self.intent,
            "answer": self.answer,
            "mode": self.mode,
            "ok": self.ok,
            "citations": self.citations,
            "changes": self.changes,
            "plan": self.plan.model_dump() if self.plan else None,
            "critic_report": self.critic_report.model_dump() if self.critic_report else None,
            "verification": self.verification,
            "generated_worksheets": self.generated_worksheets,
            "generated_quiz": self.generated_quiz,
            "scope_bai": self.scope_bai,
        }


# ----------------------------------------------------------------------------
# Nhận ý định
# ----------------------------------------------------------------------------


def classify_intent_rules(
    message: str,
    *,
    has_plan: bool = False,
    has_assignment: bool = False,
) -> str:
    """Luật phân loại ý định (tất định, dùng khi offline hoặc làm lớp ưu tiên cho lệnh `/`)."""
    cmd_intent, clean = parse_slash_command(message)
    if cmd_intent is not None:
        return cmd_intent

    m = _norm(clean)
    if not m:
        return "general"

    # 0. Giao tiếp tự nhiên / chào hỏi / hỏi khả năng của trợ lý
    if _is_general_chat(m):
        return "general"

    # 1. Sinh trắc nghiệm / điền khuyết
    if any(p in m for p in ("trac nghiem", "dien khuyet", "dung sai", "dung/sai", "cau hoi nhanh", "bo cau hoi")):
        return "generate_quiz"

    # 2. Sinh bài tập lập trình mới (không nhầm với "Sửa phiếu..." / "Làm phiếu ... khó hơn")
    if re.search(r"\b(sinh|tao|cho|viet|goi y|them)\s+(?:\d+\s+|them\s+)?(bai tap|de bai|phieu bai tap|bai lap trinh)\b", m):
        return "generate_coding"

    # 3. Hỏi đáp / nhận xét trực tiếp về giáo án đang mở (KHÔNG sửa)
    if has_plan and any(
        p in m
        for p in (
            "giao an nay",
            "giao an dang mo",
            "tai sao phieu",
            "vi sao phieu",
            "diem yeu",
            "nhan xet giao an",
            "danh gia giao an",
            "tom tat giao an",
            "giai thich giao an",
            "critic",
        )
    ):
        return "plan_qa"

    # 5. Quy tắc gốc phân biệt câu hỏi vs yêu cầu sửa giáo án
    if m.endswith("?") or any(q in m for q in QUESTION_MARKS):
        return "qa"
    words = m.split()
    if re.search(r"\d+\s*phut", m) and _ACTIVITY_RE.search(m) and any(v in words for v in MINUTE_VERBS):
        return "edit"
    if words[0] in EDIT_FIRST_WORDS:
        return "edit"
    if any(p in m for p in ("kho hon", "de hon", "ngan hon", "dai hon", "nhieu hon", "it hon")):
        return "edit"
    return "qa"


# ----------------------------------------------------------------------------
# Sửa số phút (tất định)
# ----------------------------------------------------------------------------


def _find_activity(plan: LessonPlan5512, m: str) -> Optional[int]:
    for key, idx in _ACT_KEYS.items():
        if key in m:
            for i, a in enumerate(plan.activities):
                if key in _norm(a.activity_name):
                    return i
            return idx if idx < len(plan.activities) else None
    return None


def parse_minute_edit(message: str, plan: LessonPlan5512) -> Optional[Tuple[int, int]]:
    """→ (chỉ số hoạt động, số phút MỚI) nếu tin nhắn là yêu cầu đổi phút; ngược lại None."""
    _, clean = parse_slash_command(message)
    m = _norm(clean)
    num = re.search(r"(\d+)\s*phut", m)
    if not num:
        return None
    idx = _find_activity(plan, m)
    if idx is None:
        return None
    n = int(num.group(1))
    cur = int(plan.activities[idx].duration_minutes)
    before = m[: num.start()]
    if re.search(r"(len|xuong|thanh|con|bang|=)\s*$", before.strip()) or "dat " in m or "doi " in m:
        return idx, n
    if re.search(r"(them|tang)\s*$", before.strip()) or ("tang" in m and "len" not in m):
        return idx, cur + n
    if re.search(r"(bot|giam|di)\s*$", before.strip()) or ("giam" in m and "xuong" not in m):
        return idx, cur - n
    return idx, n


def rebalance_minutes(
    minutes: Sequence[int],
    idx: int,
    new_value: int,
    target: int,
    floor: int = MIN_ACTIVITY_MINUTES,
) -> Optional[List[int]]:
    """Đặt minutes[idx] = new_value; các hoạt động còn lại chia phần còn lại THEO TỈ LỆ cũ, mỗi hoạt động
    ≥ floor phút, tổng giữ đúng target. Không làm được → None."""
    out = [int(x) for x in minutes]
    others = [i for i in range(len(out)) if i != idx]
    rest = target - new_value
    if new_value < floor or not others or rest < floor * len(others):
        return None
    base = sum(out[i] for i in others)
    for i in others:
        share = out[i] * rest / base if base > 0 else rest / len(others)
        out[i] = max(floor, int(round(share)))
    out[idx] = new_value
    drift = target - sum(out)
    order = sorted(others, key=lambda j: out[j], reverse=True)
    guard = 0
    while drift != 0 and guard < 1000:
        guard += 1
        for i in order:
            if drift == 0:
                break
            step = 1 if drift > 0 else -1
            if out[i] + step >= floor:
                out[i] += step
                drift -= step
    return out if drift == 0 else None


# ----------------------------------------------------------------------------
# Tiện ích nguồn & tóm tắt ngữ cảnh
# ----------------------------------------------------------------------------


def _citation_dict(c) -> dict:
    return c.model_dump() if hasattr(c, "model_dump") else dict(c)


def _source_label(doc_name: str) -> str:
    d = _norm(doc_name)
    if "sbt" in d or "bai tap" in d:
        return "SBT"
    if "chuong trinh" in d or "thong tu" in d:
        return "CT 2018"
    return "SGK"


def _format_history(history: Sequence[dict]) -> str:
    return (
        "\n".join(
            f"{'Giáo viên' if h.get('role') == 'user' else 'Trợ lý'}: {str(h.get('content', ''))[:400]}"
            for h in list(history)[-MAX_HISTORY:]
        )
        or "(chưa có)"
    )


def _summarize_plan(plan: LessonPlan5512) -> str:
    lines = [
        f"- Kiến thức: {plan.knowledge_goals[:350]}",
        f"- Năng lực Tin học: {plan.cs_competencies[:280]}",
        "Các hoạt động:",
    ]
    for i, a in enumerate(plan.activities, start=1):
        lines.append(
            f"  {i}. {a.activity_name} ({a.duration_minutes} phút) — Mục tiêu: {a.goal[:180]} | Nội dung: {a.content[:200]}"
        )
    lines.append("Các phiếu học tập phân hoá:")
    for i, w in enumerate(plan.worksheets, start=1):
        lines.append(
            f"  {i}. Phiếu {w.tier} ({w.bloom_level}, {len(w.test_cases)} test): {w.prompt_text[:240]}"
        )
    return "\n".join(lines)


def _summarize_critic(report: Optional[CriticReport]) -> str:
    if report is None:
        return "(Chưa có báo cáo Critic)"
    status = "ĐẠT" if report.is_passed else "CHƯA ĐẠT"
    lines = [
        f"- Trạng thái: {status} | Tổng phút: {report.total_minutes_checked}",
        f"- Điểm: faithfulness={report.faithfulness_score:.2f}, citation={report.citation_precision:.2f}, "
        f"yccd={report.yccd_coverage:.2f}, differentiation={report.differentiation_score:.2f}",
    ]
    if report.ast_violations:
        lines.append("- Vi phạm AST: " + "; ".join(report.ast_violations[:4]))
    if report.sandbox_failures:
        lines.append("- Lỗi Sandbox: " + "; ".join(report.sandbox_failures[:4]))
    return "\n".join(lines)


def _load_bank_worksheets(target_bai: int) -> List[WorksheetItem]:
    if not WORKSHEET_BANK_PATH.exists():
        return []
    try:
        raw = json.loads(WORKSHEET_BANK_PATH.read_text(encoding="utf-8"))
        items = (raw.get("lessons") or {}).get(str(target_bai), {}).get("worksheets") or []
        return [WorksheetItem.model_validate(w) for w in items]
    except Exception:
        return []


def _verify_generated_worksheet(ws: WorksheetItem, target_bai: int) -> Dict[str, Any]:
    """Kiểm định 1 bài tập vừa sinh bằng AST Guard + Sandbox."""
    guard_res = SyllabusGuard.from_file().check_code(ws.solution_code, target_bai, worksheet_label(ws.tier))
    ast_pass = guard_res.passed
    ast_messages = guard_res.messages(include_warnings=False)
    ast_warnings = [v.message for v in guard_res.warnings]
    sbx_list = verify_worksheets([ws])
    sbx = sbx_list[0] if sbx_list else None
    cases_out: List[Dict[str, Any]] = []
    n_passed = 0
    total = len(ws.test_cases)
    if sbx is not None:
        n_passed = sbx.n_passed
        total = sbx.total
        for i, cr in enumerate(sbx.cases):
            cases_out.append({
                "index": i,
                "status": cr.status,
                "passed": cr.status == "PASS",
                "expected": cr.expected,
                "actual": cr.actual,
                "error": cr.error,
            })
    sandbox_pass = total > 0 and n_passed == total
    return {
        "worksheet": ws.model_dump(),
        "ast_pass": bool(ast_pass),
        "ast_messages": ast_messages,
        "ast_warnings": ast_warnings,
        "sandbox_pass": sandbox_pass,
        "n_passed": n_passed,
        "total": total,
        "cases": cases_out,
    }


# ----------------------------------------------------------------------------
# Trợ lý Chatbot chính
# ----------------------------------------------------------------------------


class LessonChatbot:
    def __init__(self, llm: Optional[LLMClient] = None, searcher=None, rules: Optional[SyllabusRules] = None):
        self.llm = llm
        self._searcher = searcher
        self.rules = rules or SyllabusRules.load()

    @property
    def searcher(self):
        if self._searcher is None:
            from src.agents.retriever import build_benchmark_retriever

            self._searcher = build_benchmark_retriever().searcher
        return self._searcher

    @property
    def mode(self) -> str:
        return "llm" if self.llm is not None else "offline"

    # ---------------- điều phối ----------------

    def classify(
        self,
        message: str,
        has_plan: bool,
        has_assignment: bool = False,
        command: Optional[str] = None,
    ) -> str:
        if command and command in VALID_INTENTS:
            return command
        cmd_intent, _ = parse_slash_command(message)
        if cmd_intent is not None:
            return cmd_intent

        rule_intent = classify_intent_rules(message, has_plan=has_plan, has_assignment=has_assignment)
        if rule_intent in ("general", "generate_coding", "generate_quiz"):
            return rule_intent

        if not has_plan:
            return "qa"

        if self.llm is not None:
            try:
                prompt = load_prompt("chat_intent").format(
                    message=message,
                    has_plan="Có" if has_plan else "Không",
                    has_assignment="Không",
                )
                data = extract_json(self.llm.complete("Bạn phân loại ý định tin nhắn.", prompt).text) or {}
                candidate = data.get("intent")
                if candidate in VALID_INTENTS:
                    if candidate in ("edit", "plan_qa") and not has_plan:
                        return "qa"
                    return candidate
            except Exception:
                pass

        if rule_intent in ("edit", "plan_qa") and not has_plan:
            return "qa"
        return rule_intent

    def respond(
        self,
        message: str,
        target_bai: int,
        history: Sequence[dict] = (),
        request: Optional[LessonRequest] = None,
        plan: Optional[LessonPlan5512] = None,
        chunks: Sequence[SourceCitation] = (),
        *,
        critic_report: Optional[CriticReport] = None,
        scope_all: bool = False,
        analytics_snapshot: Optional[Dict[str, Any]] = None,
        command: Optional[str] = None,
    ) -> ChatReply:
        has_plan = plan is not None and request is not None
        has_assignment = analytics_snapshot is not None
        intent = self.classify(message, has_plan=has_plan, has_assignment=has_assignment, command=command)
        _, clean_msg = parse_slash_command(message)
        effective_msg = clean_msg or message

        if intent == "general":
            return self.answer_general(
                effective_msg,
                target_bai,
                history,
                has_plan=has_plan,
                analytics_snapshot=analytics_snapshot,
            )

        if intent == "edit":
            if not has_plan:
                return ChatReply(
                    "edit",
                    "Chưa có giáo án hoàn chỉnh đang mở để sửa. Hãy soạn xong giáo án (hoặc chạy xong bước duyệt khung HITL) rồi yêu cầu sửa nhé.",
                    self.mode,
                    ok=False,
                )
            return self.edit_plan(effective_msg, request, plan, chunks)

        if intent == "plan_qa":
            if not has_plan:
                return ChatReply(
                    "plan_qa",
                    "Hiện chưa có giáo án nào đang mở để giải thích. Hãy soạn giáo án (hoặc chạy Demo offline) rồi dùng `/giaithich` nhé.",
                    self.mode,
                    ok=False,
                )
            return self.explain_plan(effective_msg, request.target_bai, plan, critic_report, history)

        if intent == "generate_coding":
            return self.generate_coding_exercises(effective_msg, target_bai)

        if intent == "generate_quiz":
            return self.generate_quiz(effective_msg, target_bai)

        return self.answer_question(effective_msg, target_bai, history, scope_all=scope_all)

    # ---------------- 0. Trò chuyện tự nhiên / Giới thiệu năng lực ----------------

    def answer_general(
        self,
        message: str,
        target_bai: int,
        history: Sequence[dict] = (),
        *,
        has_plan: bool = False,
        analytics_snapshot: Optional[Dict[str, Any]] = None,
    ) -> ChatReply:
        bai = self.rules.clamp_bai(target_bai)
        lesson = self.rules.lesson(bai) or {}
        title = lesson.get("title", "")
        plan_status = "Đang mở (có thể giải thích hoặc sửa trực tiếp)" if has_plan else "Chưa mở giáo án nào"
        if analytics_snapshot:
            a = analytics_snapshot["assignment"]
            assignment_status = f"Đang chọn đợt {a['code']} – {a['title']} (Lớp {a['class_name'] or 'chưa ghi'})"
        else:
            assignment_status = "Chưa chọn đợt bài tập nào"

        if self.llm is None:
            m = _norm(message)
            if any(w in m for w in ("cam on", "thank", "tks")):
                reply = "Không có gì ạ! Thầy/cô cần hỏi kiến thức SGK, tinh chỉnh hoạt động hay sinh câu hỏi theo thang Bloom cứ nhắn mình bất cứ lúc nào nhé."
            elif any(w in m for w in ("tam biet", "bye")):
                reply = "Chào thầy/cô nhé! Hẹn gặp lại ở tiết dạy tiếp theo."
            else:
                lines = [
                    f"Chào thầy/cô! Mình là **Trợ lý AI Tin học 10**, hiện đang đồng hành cùng **Bài {bai} – {title}**. Mình có thể hỗ trợ 5 việc chính:",
                    "1. **Hỏi đáp học liệu (`/hoidap`)**: tra cứu SGK/SBT/Chương trình GDPT 2018 có trích dẫn trang sách (có công tắc mở rộng toàn bộ Bài 16–29).",
                    "2. **Giải thích & nhận xét kế hoạch bài dạy (`/giaithich`)**: phân tích cấu trúc 4 hoạt động, phân hóa lớp và chỉ số Bloom của bản đang mở.",
                    "3. **Sửa kế hoạch bài dạy (`/suagiaoan`)**: đổi số phút hoặc chỉnh sửa phiếu học tập kèm kiểm định AST + Sandbox + Bloom.",
                    "4. **Sinh bài tập lập trình (`/sinhbaitap`)**: tạo đề + code + test + rubric đã kiểm định đúng phạm vi bài học.",
                    "5. **Sinh câu hỏi trắc nghiệm theo Bloom (`/tracnghiem`)**: tạo bộ câu hỏi kiểm tra nhanh kèm đáp án và rubric.",
                    "\nThầy/cô cứ gõ tự nhiên hoặc gõ dấu `/` để chọn lệnh muốn dùng ngay nhé!",
                ]
                reply = "\n".join(lines)
            return ChatReply("general", reply, "offline", citations=[], ok=True, scope_bai=bai)

        prompt = load_prompt("chat_general").format(
            bai=bai,
            title=title,
            plan_status=plan_status,
            assignment_status=assignment_status,
            history=_format_history(history),
            message=message,
        )
        try:
            text = self.llm.complete(load_prompt("chat_system"), prompt).text.strip()
        except Exception as exc:
            return ChatReply("general", f"Xin lỗi, mình đang gặp trục trặc khi kết nối LLM ({exc}). Bạn thử lại sau chút nhé.", "llm", ok=False, scope_bai=bai)
        return ChatReply("general", text, "llm", citations=[], ok=True, scope_bai=bai)

    # ---------------- 1. Hỏi đáp SGK/SBT/CT 2018 ----------------

    def retrieve(self, question: str, target_bai: int, k: int = 5, scope_all: bool = False) -> List[SourceCitation]:
        max_bai = 29 if scope_all else self.rules.clamp_bai(target_bai)
        hits = self.searcher.search(question, max_bai, k=k)
        cits = [SourceCitation.model_validate(h.to_citation()) for h in hits]
        assert all(c.bai_so <= max_bai for c in cits), "Lọt nội dung ngoài phạm vi cho phép"
        return cits

    def answer_question(
        self,
        question: str,
        target_bai: int,
        history: Sequence[dict] = (),
        *,
        scope_all: bool = False,
    ) -> ChatReply:
        bai = self.rules.clamp_bai(target_bai)
        scope_bai = 29 if scope_all else bai
        cits = self.retrieve(question, bai, scope_all=scope_all)
        if not cits:
            return ChatReply(
                "qa",
                f"Không tìm thấy nội dung liên quan trong học liệu đến Bài {scope_bai}.",
                self.mode,
                scope_bai=scope_bai,
            )
        if self.llm is None:
            scope_note = "toàn bộ Bài 16–29" if scope_all else f"đến Bài {bai}"
            lines = [f"Chế độ offline (chưa cấu hình LLM): các đoạn liên quan nhất trong học liệu ({scope_note}):"]
            for i, c in enumerate(cits[:3], start=1):
                excerpt = " ".join(c.quoted_text.split())
                excerpt = excerpt if len(excerpt) <= 260 else excerpt[:259] + "…"
                lines.append(f"[{i}] {_source_label(c.doc_name)} Bài {c.bai_so}, tr.{c.page_number} – {c.section_title}: {excerpt}")
            return ChatReply("qa", "\n".join(lines), "offline", [_citation_dict(c) for c in cits[:3]], scope_bai=scope_bai)

        lesson = self.rules.lesson(bai) or {}
        context = "\n\n".join(
            f"[{i}] {_source_label(c.doc_name)} – Bài {c.bai_so} – {c.section_title} – tr.{c.page_number}\n{c.quoted_text[:900]}"
            for i, c in enumerate(cits, start=1)
        )
        scope_text = (
            "Chế độ mở rộng: được phép đối chiếu kiến thức trong toàn bộ Chủ đề F (Bài 16–29)."
            if scope_all
            else scope_summary(bai)
        )
        prompt = load_prompt("chat_qa_user").format(
            bai=bai,
            title=lesson.get("title", ""),
            scope=scope_text,
            context=context,
            history=_format_history(history),
            question=question,
        )
        try:
            text = self.llm.complete(load_prompt("chat_system"), prompt).text.strip()
        except Exception as exc:
            return ChatReply(
                "qa",
                f"Không gọi được LLM ({exc}). Hãy thử lại sau.",
                "llm",
                [_citation_dict(c) for c in cits[:3]],
                ok=False,
                scope_bai=scope_bai,
            )
        used = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text) if 1 <= int(n) <= len(cits)})
        chosen = [cits[i - 1] for i in used] or cits[:3]
        return ChatReply("qa", text, "llm", [_citation_dict(c) for c in chosen], scope_bai=scope_bai)

    # ---------------- 2. Hiểu & giải thích giáo án đang mở ----------------

    def explain_plan(
        self,
        question: str,
        target_bai: int,
        plan: LessonPlan5512,
        critic_report: Optional[CriticReport] = None,
        history: Sequence[dict] = (),
    ) -> ChatReply:
        bai = self.rules.clamp_bai(target_bai)
        plan_summary = _summarize_plan(plan)
        critic_summary = _summarize_critic(critic_report)
        cits = self.retrieve(question or f"Bài {bai}", bai, k=3)

        if self.llm is None:
            answer = (
                f"**Tóm tắt giáo án đang mở (Bài {bai}) — chế độ Offline:**\n"
                f"{plan_summary}\n\n"
                f"**Kiểm định:**\n{critic_summary}\n\n"
                "*(Cấu hình LLM để nhận phân tích sư phạm chuyên sâu theo câu hỏi cụ thể của bạn.)*"
            )
            return ChatReply("plan_qa", answer, "offline", [_citation_dict(c) for c in cits], scope_bai=bai)

        lesson = self.rules.lesson(bai) or {}
        context = "\n\n".join(
            f"[{i}] {_source_label(c.doc_name)} – Bài {c.bai_so} – tr.{c.page_number}: {c.quoted_text[:450]}"
            for i, c in enumerate(cits, start=1)
        )
        prompt = load_prompt("chat_plan_qa").format(
            bai=bai,
            title=lesson.get("title", ""),
            scope=scope_summary(bai),
            plan_summary=plan_summary,
            critic_summary=critic_summary,
            context=context or "(không có)",
            history=_format_history(history),
            question=question or "Phân tích cấu trúc, điểm mạnh và điểm cần lưu ý của giáo án này.",
        )
        try:
            text = self.llm.complete(load_prompt("chat_system"), prompt).text.strip()
        except Exception as exc:
            return ChatReply("plan_qa", f"Không gọi được LLM ({exc}).", "llm", ok=False, scope_bai=bai)
        return ChatReply("plan_qa", text, "llm", [_citation_dict(c) for c in cits], scope_bai=bai)

    # ---------------- 3. Sinh bài tập lập trình (kiểm định AST + Sandbox) ----------------

    def generate_coding_exercises(self, request_text: str, target_bai: int) -> ChatReply:
        bai = self.rules.clamp_bai(target_bai)
        lesson = self.rules.lesson(bai) or {}
        req_clean = request_text.strip() or f"Tạo 2 bài tập lập trình (Đạt chuẩn và Nâng cao) cho Bài {bai}."

        if self.llm is None:
            bank_items = _load_bank_worksheets(bai)
            if not bank_items:
                return ChatReply("generate_coding", f"Chế độ offline chưa có bài tập mẫu cho Bài {bai}.", "offline", ok=False, scope_bai=bai)
            chosen = bank_items[:2]
            verified = [_verify_generated_worksheet(w, bai) for w in chosen]
            answer = (
                f"Chế độ offline: đã chọn **{len(verified)} bài tập chuẩn** từ ngân hàng bài tập Bài {bai} – {lesson.get('title', '')} "
                "(đã kiểm định AST Guard & Sandbox). Bạn có thể bấm **Giao cho lớp** ngay bên dưới."
            )
            return ChatReply(
                "generate_coding",
                answer,
                "offline",
                ok=True,
                generated_worksheets=verified,
                scope_bai=bai,
            )

        cits = self.retrieve(f"bài tập lập trình Bài {bai} {lesson.get('title', '')} {req_clean}", bai, k=4)
        context = "\n\n".join(
            f"[{i}] {_source_label(c.doc_name)} – Bài {c.bai_so} – tr.{c.page_number}\n{c.quoted_text[:600]}"
            for i, c in enumerate(cits, start=1)
        )

        def _call_gen(revision_note: str = "") -> Tuple[str, List[WorksheetItem]]:
            rev_block = f"\nLỖI CẦN SỬA TỪ LƯỢT KIỂM ĐỊNH TRƯỚC:\n{revision_note}\n" if revision_note else ""
            prompt = load_prompt("chat_gen_coding").format(
                bai=bai,
                title=lesson.get("title", ""),
                request_text=req_clean,
                scope=scope_summary(bai),
                context=context or "(không có)",
                revision_block=rev_block,
            )
            raw = self.llm.complete(load_prompt("designer_system"), prompt).text
            data = extract_json(raw) or {}
            intro = str(data.get("intro") or "").strip()
            ws_list: List[WorksheetItem] = []
            for item in (data.get("worksheets") or [])[:3]:
                try:
                    ws_list.append(WorksheetItem.model_validate(item))
                except Exception:
                    continue
            return intro, ws_list

        try:
            intro, ws_items = _call_gen()
        except Exception as exc:
            return ChatReply("generate_coding", f"Không gọi được LLM để sinh bài tập ({exc}).", "llm", ok=False, scope_bai=bai)

        if not ws_items:
            return ChatReply(
                "generate_coding",
                "LLM chưa trả về đúng định dạng bài tập JSON. Hãy thử mô tả cụ thể hơn (ví dụ: `/sinhbaitap 2 bài mức Đạt chuẩn và Nâng cao`).",
                "llm",
                ok=False,
                scope_bai=bai,
            )

        verified = [_verify_generated_worksheet(w, bai) for w in ws_items]
        failed_notes = []
        for idx, v in enumerate(verified, start=1):
            if not v["ast_pass"]:
                failed_notes.append(f"Bài #{idx} vi phạm AST: {'; '.join(v['ast_messages'])}")
            if not v["sandbox_pass"]:
                failed_notes.append(f"Bài #{idx} chỉ qua {v['n_passed']}/{v['total']} test case trong Sandbox.")

        repaired = False
        if failed_notes:
            try:
                intro2, ws_items2 = _call_gen("\n".join(failed_notes))
                if ws_items2:
                    verified2 = [_verify_generated_worksheet(w, bai) for w in ws_items2]
                    # Chỉ nhận bản sửa nếu tốt hơn hoặc bằng
                    score1 = sum((1 if v["ast_pass"] else 0) + (1 if v["sandbox_pass"] else 0) for v in verified)
                    score2 = sum((1 if v["ast_pass"] else 0) + (1 if v["sandbox_pass"] else 0) for v in verified2)
                    if score2 >= score1:
                        verified, intro, repaired = verified2, (intro2 or intro), True
            except Exception:
                pass

        n_pass_all = sum(1 for v in verified if v["ast_pass"] and v["sandbox_pass"])
        summary_lines = [intro or f"Đã sinh **{len(verified)} bài tập lập trình** cho Bài {bai} – {lesson.get('title', '')}."]
        summary_lines.append(
            f"- Kiểm định tự động: **{n_pass_all}/{len(verified)} bài** đạt trọn vẹn AST Guard + Sandbox"
            + (" (đã tự sửa lỗi 1 vòng)." if repaired else ".")
        )
        summary_lines.append("- Bấm **Giao cho lớp** ở thẻ bên dưới để tạo mã bài tập & link làm bài trực tuyến ngay.")
        return ChatReply(
            "generate_coding",
            "\n".join(summary_lines),
            "llm",
            citations=[_citation_dict(c) for c in cits[:3]],
            ok=n_pass_all > 0,
            generated_worksheets=verified,
            scope_bai=bai,
        )

    # ---------------- 4. Sinh câu hỏi trắc nghiệm / điền khuyết ----------------

    def generate_quiz(self, request_text: str, target_bai: int) -> ChatReply:
        bai = self.rules.clamp_bai(target_bai)
        lesson = self.rules.lesson(bai) or {}
        req_clean = request_text.strip() or f"Tạo 4 câu hỏi trắc nghiệm kiểm tra nhanh cho Bài {bai}."
        cits = self.retrieve(f"kiến thức trọng tâm câu hỏi Bài {bai} {lesson.get('title', '')} {req_clean}", bai, k=4)

        if self.llm is None:
            fallback_quiz = {
                "title": f"Câu hỏi kiểm tra nhanh Bài {bai} – {lesson.get('title', '')} (Mẫu Offline)",
                "questions": [
                    {
                        "kind": "fill",
                        "bloom_level": "Nhớ",
                        "points": 1.0,
                        "rubric": "Nêu đúng tên khái niệm hoặc cú pháp cốt lõi trong SGK.",
                        "question": f"Nêu khái niệm hoặc cú pháp cốt lõi được giới thiệu trong Bài {bai} ({lesson.get('title', '')}).",
                        "options": [],
                        "answer": f"Xem tóm tắt SGK Bài {bai} (cấu hình LLM để sinh bộ trắc nghiệm A/B/C/D chi tiết).",
                        "explanation": "Chế độ offline chưa gọi mô hình ngôn ngữ.",
                    },
                    {
                        "kind": "short_answer",
                        "bloom_level": "Phân tích",
                        "points": 2.0,
                        "rubric": "Giải thích đúng nguyên nhân/tình huống biên và đề xuất cách khắc phục hợp lý.",
                        "question": f"Chỉ ra 1 lỗi thường gặp khi áp dụng kiến thức Bài {bai} ({lesson.get('title', '')}) và giải thích cách tránh lỗi đó.",
                        "options": [],
                        "answer": "Đối chiếu ví dụ minh họa và lưu ý lỗi thường gặp trong Kế hoạch bài dạy.",
                        "explanation": "Gợi ý mẫu theo thang tư duy Bloom bậc Phân tích (offline).",
                    },
                ],
            }
            return ChatReply(
                "generate_quiz",
                f"Chế độ offline: đã tạo khung **2 câu hỏi mẫu theo thang Bloom** (`Nhớ`, `Phân tích`) kèm rubric cho Bài {bai}. Cấu hình LLM để sinh bộ trắc nghiệm A/B/C/D đầy đủ.",
                "offline",
                citations=[_citation_dict(c) for c in cits[:2]],
                ok=True,
                generated_quiz=fallback_quiz,
                scope_bai=bai,
            )

        context = "\n\n".join(
            f"[{i}] {_source_label(c.doc_name)} – Bài {c.bai_so} – tr.{c.page_number}\n{c.quoted_text[:650]}"
            for i, c in enumerate(cits, start=1)
        )
        prompt = load_prompt("chat_gen_quiz").format(
            bai=bai,
            title=lesson.get("title", ""),
            request_text=req_clean,
            scope=scope_summary(bai),
            context=context or "(không có)",
        )
        try:
            raw = self.llm.complete(load_prompt("chat_system"), prompt).text
            data = extract_json(raw) or {}
        except Exception as exc:
            return ChatReply("generate_quiz", f"Không gọi được LLM ({exc}).", "llm", ok=False, scope_bai=bai)

        qs = [q for q in (data.get("questions") or []) if isinstance(q, dict) and q.get("question")]
        if not qs:
            return ChatReply(
                "generate_quiz",
                "LLM chưa trả về bộ câu hỏi hợp lệ. Hãy thử lại với lệnh `/tracnghiem 4 câu về Bài " + str(bai) + "`.",
                "llm",
                ok=False,
                scope_bai=bai,
            )
        quiz_obj = {
            "title": str(data.get("title") or f"Câu hỏi kiểm tra nhanh Bài {bai}"),
            "questions": qs[:10],
        }
        intro = str(data.get("intro") or f"Đã sinh **{len(quiz_obj['questions'])} câu hỏi** đúng phạm vi Bài {bai}.")
        return ChatReply(
            "generate_quiz",
            intro + "\nBạn có thể sao chép bản **ẩn đáp án** để chiếu lên lớp hoặc bản **kèm đáp án** ngay bên dưới.",
            "llm",
            citations=[_citation_dict(c) for c in cits[:3]],
            ok=True,
            generated_quiz=quiz_obj,
            scope_bai=bai,
        )

    # ---------------- sửa giáo án ----------------

    def edit_plan(
        self,
        message: str,
        request: LessonRequest,
        plan: LessonPlan5512,
        chunks: Sequence[SourceCitation] = (),
    ) -> ChatReply:
        parsed = parse_minute_edit(message, plan)
        if parsed is not None:
            return self._edit_minutes(parsed, request, plan, chunks)
        if self.llm is None:
            return ChatReply(
                "edit",
                "Chế độ offline chỉ sửa được số phút của một hoạt động, ví dụ: "
                "“tăng Luyện tập lên 25 phút” hoặc “giảm Khởi động 2 phút”. "
                "Các yêu cầu sửa nội dung cần cấu hình LLM.",
                "offline",
                ok=False,
            )
        return self._edit_with_llm(message, request, plan, chunks)

    def _verify(self, request: LessonRequest, plan: LessonPlan5512, chunks) -> CriticReport:
        critic = CriticAgent(self.llm, CriticConfig(use_llm=self.llm is not None))
        return critic.review(request, plan, chunks).report

    def _finish(self, request, plan, report, changes, mode) -> ChatReply:
        """Chỉ áp dụng bản sửa khi QUA kiểm định; ngược lại giữ nguyên giáo án cũ và báo lỗi."""
        if report.is_passed:
            answer = "Đã sửa giáo án:\n" + "\n".join(f"- {c}" for c in changes) + "\nKiểm định đạt (AST + Sandbox + Critic)."
            return ChatReply(
                "edit",
                answer,
                mode,
                ok=True,
                changes=changes,
                plan=plan,
                critic_report=report,
                verification=verify_plan(plan, request.target_bai),
            )
        issues = (report.ast_violations + report.sandbox_failures)[:5] or [
            ln.strip("- ").strip() for ln in report.revision_instructions.splitlines() if ln.strip().startswith("-")
        ][:5]
        answer = (
            "Bản sửa KHÔNG qua kiểm định nên giáo án hiện tại được giữ nguyên. Lỗi chính:\n"
            + "\n".join(f"- {i}" for i in issues)
            + "\nHãy diễn đạt lại yêu cầu cụ thể hơn."
        )
        return ChatReply("edit", answer, mode, ok=False, changes=[], plan=None, critic_report=report)

    def _edit_minutes(self, parsed: Tuple[int, int], request: LessonRequest, plan: LessonPlan5512, chunks) -> ChatReply:
        idx, new_value = parsed
        old = [int(a.duration_minutes) for a in plan.activities]
        new = rebalance_minutes(old, idx, new_value, request.target_minutes)
        name = plan.activities[idx].activity_name
        if new is None:
            return ChatReply(
                "edit",
                f"Không thể đặt “{name}” = {new_value} phút: tổng phải giữ đúng {request.target_minutes} phút "
                f"và mỗi hoạt động còn ít nhất {MIN_ACTIVITY_MINUTES} phút.",
                self.mode,
                ok=False,
            )
        edited = plan.model_copy(deep=True)
        for a, m in zip(edited.activities, new):
            a.duration_minutes = m
        changes = [f"{a.activity_name}: {o} → {n} phút" for a, o, n in zip(edited.activities, old, new) if o != n]
        if not changes:
            return ChatReply("edit", f"“{name}” đã là {new_value} phút, không có gì thay đổi.", self.mode)
        return self._finish(request, edited, self._verify(request, edited, chunks), changes, self.mode)

    def _edit_with_llm(self, message: str, request: LessonRequest, plan: LessonPlan5512, chunks) -> ChatReply:
        lesson = self.rules.lesson(request.target_bai) or {}
        context = (
            "\n\n".join(
                f"[{i}] doc_name=\"{c.doc_name}\" bai_so={c.bai_so} section_title=\"{c.section_title}\" "
                f"page_number={c.page_number}\n{c.quoted_text[:600]}"
                for i, c in enumerate(chunks, start=1)
            )
            or "(không có)"
        )
        prompt = load_prompt("chat_edit_user").format(
            bai=request.target_bai,
            title=lesson.get("title", ""),
            minutes=request.target_minutes,
            message=message,
            scope=scope_summary(request.target_bai),
            context=context,
            plan=plan.model_dump_json(),
        )
        try:
            data = extract_json(self.llm.complete(load_prompt("designer_system"), prompt).text)
            edited = LessonPlan5512.model_validate(data) if data else None
        except Exception:
            edited = None
        if edited is None:
            return ChatReply(
                "edit",
                "LLM không trả về giáo án hợp lệ; giáo án hiện tại được giữ nguyên. Hãy diễn đạt lại yêu cầu.",
                "llm",
                ok=False,
            )
        report = self._verify(request, edited, chunks)
        revised = False
        if not report.is_passed and (report.ast_violations or report.sandbox_failures):
            profile = build_profile(request)
            fixed = DetailDesigner(self.llm).design(
                request,
                None,
                profile,
                list(chunks),
                previous=edited,
                revision=report.revision_instructions,
                iteration=1,
            )
            if fixed is not None:
                edited, report, revised = fixed, self._verify(request, fixed, chunks), True
        changes = describe_changes(plan, edited) or ["Đã cập nhật nội dung theo yêu cầu."]
        if revised:
            changes.append("Bản sửa đầu vi phạm kiểm định nên Designer đã tự sửa thêm 1 vòng.")
        return self._finish(request, edited, report, changes, "llm")


def describe_changes(old: LessonPlan5512, new: LessonPlan5512) -> List[str]:
    out: List[str] = []
    for a, b in zip(old.activities, new.activities):
        if a.duration_minutes != b.duration_minutes:
            out.append(f"{b.activity_name}: {a.duration_minutes} → {b.duration_minutes} phút")
        fields = [
            f
            for f in (
                "activity_name",
                "goal",
                "content",
                "expected_product",
                "step1_transfer",
                "step2_execute",
                "step3_report",
                "step4_conclude",
            )
            if getattr(a, f) != getattr(b, f)
        ]
        if fields and a.duration_minutes == b.duration_minutes:
            out.append(f"Hoạt động “{b.activity_name}”: sửa {len(fields)} mục")
    if len(old.activities) != len(new.activities):
        out.append(f"Số hoạt động: {len(old.activities)} → {len(new.activities)}")
    by_tier = {w.tier: w for w in old.worksheets}
    for w in new.worksheets:
        o = by_tier.get(w.tier)
        if o is None:
            out.append(f"Thêm phiếu {w.tier}")
        elif (o.prompt_text, o.starter_code, o.solution_code) != (w.prompt_text, w.starter_code, w.solution_code):
            out.append(f"Phiếu {w.tier}: sửa đề/lời giải ({len(w.test_cases)} test)")
    for k in ("knowledge_goals", "general_competencies", "cs_competencies", "qualities", "teaching_materials"):
        if getattr(old, k) != getattr(new, k):
            out.append(f"Sửa mục {k}")
    return out


__all__ = [
    "LessonChatbot",
    "ChatReply",
    "SLASH_COMMANDS",
    "classify_intent_rules",
    "parse_slash_command",
    "parse_minute_edit",
    "rebalance_minutes",
    "describe_changes",
]

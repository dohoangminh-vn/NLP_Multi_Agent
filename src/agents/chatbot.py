"""Trợ lý chat cho giáo viên: HỎI ĐÁP SGK + SỬA GIÁO ÁN trong cùng một khung.

* Nhận ý định: LLM (nếu có) hoặc luật từ khoá tiếng Việt. Chưa có giáo án hoàn chỉnh → luôn là hỏi đáp.
* Hỏi đáp: Hybrid Search với lọc CỨNG bai_so <= bài đang dạy, trả lời kèm trích dẫn SGK/SBT/CT 2018.
  Không có LLM: trả về các đoạn trích liên quan nhất (chế độ offline).
* Sửa giáo án:
  - Đổi số phút một hoạt động ("tăng Luyện tập lên 25 phút", "giảm Khởi động 2 phút"): tất định, chạy cả
    khi offline; các hoạt động còn lại tự cân lại để tổng vẫn đúng 45/90.
  - Mọi yêu cầu khác: LLM sửa giáo án; nếu kiểm định chưa đạt thì Designer sửa thêm 1 vòng (Revision Mode).
  - Sau mỗi lần sửa luôn chạy lại AST Guard + Sandbox + Critic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from src.agents.critic import CriticAgent, CriticConfig
from src.agents.detail_designer import DetailDesigner
from src.agents.profiler import build_profile
from src.prompts import load_prompt
from src.schemas import CriticReport, LessonPlan5512, LessonRequest, SourceCitation
from src.tools.ast_guard import SyllabusRules, scope_summary, strip_accents
from src.tools.code_sandbox import verify_plan
from src.utils.llm import LLMClient, extract_json

MIN_ACTIVITY_MINUTES = 3
MAX_HISTORY = 8
MINUTE_VERBS = ("tang", "giam", "dat", "doi", "chinh", "them", "bot", "cho")
EDIT_FIRST_WORDS = {"sua", "doi", "tang", "giam", "them", "bot", "thay", "viet", "chinh", "rut", "keo", "xoa", "lam", "bo sung"}
QUESTION_MARKS = ("?", "la gi", "the nao", "tai sao", "vi sao", "khac gi", "giai thich", "cho vi du",
                  "co the", "lam sao", "nhu nao", "o dau")
_ACT_KEYS = {"khoi dong": 0, "hinh thanh": 1, "luyen tap": 2, "van dung": 3}
_ACTIVITY_RE = re.compile("|".join(_ACT_KEYS))


def _norm(text: str) -> str:
    return " ".join(strip_accents(text or "").lower().split())


@dataclass
class ChatReply:
    intent: str  # "qa" | "edit"
    answer: str
    mode: str  # "llm" | "offline"
    citations: List[dict] = field(default_factory=list)
    ok: bool = True
    changes: List[str] = field(default_factory=list)
    plan: Optional[LessonPlan5512] = None
    critic_report: Optional[CriticReport] = None
    verification: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "intent": self.intent, "answer": self.answer, "mode": self.mode, "ok": self.ok,
            "citations": self.citations, "changes": self.changes,
            "plan": self.plan.model_dump() if self.plan else None,
            "critic_report": self.critic_report.model_dump() if self.critic_report else None,
            "verification": self.verification,
        }


# ----------------------------------------------------------------------------
# Nhận ý định
# ----------------------------------------------------------------------------


def classify_intent_rules(message: str) -> str:
    """Luật dự phòng khi không có LLM. So theo TỪ nguyên (đã bỏ dấu) để tránh nhầm "Đạt chuẩn" với "đặt",
    "Bộ test" với "bỏ". Câu hỏi luôn là hỏi đáp."""
    m = _norm(message)
    if not m or m.endswith("?") or any(q in m for q in QUESTION_MARKS):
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
    m = _norm(message)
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


def rebalance_minutes(minutes: Sequence[int], idx: int, new_value: int, target: int,
                      floor: int = MIN_ACTIVITY_MINUTES) -> Optional[List[int]]:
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
    order = sorted(others, key=lambda j: out[j], reverse=True)  # vá sai số làm tròn vào hoạt động dài nhất trước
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
# Trợ lý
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

    def classify(self, message: str, has_plan: bool) -> str:
        if not has_plan:
            return "qa"
        if self.llm is not None:
            try:
                data = extract_json(self.llm.complete("Bạn phân loại ý định tin nhắn.", load_prompt("chat_intent").format(message=message)).text) or {}
                if data.get("intent") in ("qa", "edit"):
                    return data["intent"]
            except Exception:
                pass
        return classify_intent_rules(message)

    def respond(self, message: str, target_bai: int, history: Sequence[dict] = (), request: Optional[LessonRequest] = None,
                plan: Optional[LessonPlan5512] = None, chunks: Sequence[SourceCitation] = ()) -> ChatReply:
        intent = self.classify(message, has_plan=plan is not None and request is not None)
        if intent == "edit":
            return self.edit_plan(message, request, plan, chunks)
        return self.answer_question(message, target_bai, history)

    # ---------------- hỏi đáp ----------------

    def retrieve(self, question: str, target_bai: int, k: int = 5) -> List[SourceCitation]:
        hits = self.searcher.search(question, target_bai, k=k)
        cits = [SourceCitation.model_validate(h.to_citation()) for h in hits]
        assert all(c.bai_so <= target_bai for c in cits), "Lọt nội dung bài chưa học"
        return cits

    def answer_question(self, question: str, target_bai: int, history: Sequence[dict] = ()) -> ChatReply:
        bai = self.rules.clamp_bai(target_bai)
        cits = self.retrieve(question, bai)
        if not cits:
            return ChatReply("qa", f"Không tìm thấy nội dung liên quan trong học liệu đến Bài {bai}.", self.mode)
        if self.llm is None:
            lines = [f"Chế độ offline (chưa cấu hình LLM): các đoạn liên quan nhất trong học liệu đến Bài {bai}:"]
            for i, c in enumerate(cits[:3], start=1):
                excerpt = " ".join(c.quoted_text.split())
                excerpt = excerpt if len(excerpt) <= 260 else excerpt[:259] + "…"
                lines.append(f"[{i}] {_source_label(c.doc_name)} Bài {c.bai_so}, tr.{c.page_number} – {c.section_title}: {excerpt}")
            return ChatReply("qa", "\n".join(lines), "offline", [_citation_dict(c) for c in cits[:3]])
        lesson = self.rules.lesson(bai) or {}
        context = "\n\n".join(f"[{i}] {_source_label(c.doc_name)} – Bài {c.bai_so} – {c.section_title} – tr.{c.page_number}\n{c.quoted_text[:900]}"
                              for i, c in enumerate(cits, start=1))
        hist = "\n".join(f"{'Giáo viên' if h.get('role') == 'user' else 'Trợ lý'}: {str(h.get('content', ''))[:400]}"
                         for h in list(history)[-MAX_HISTORY:]) or "(chưa có)"
        prompt = load_prompt("chat_qa_user").format(bai=bai, title=lesson.get("title", ""), scope=scope_summary(bai),
                                                    context=context, history=hist, question=question)
        try:
            text = self.llm.complete(load_prompt("chat_system"), prompt).text.strip()
        except Exception as exc:
            return ChatReply("qa", f"Không gọi được LLM ({exc}). Hãy thử lại sau.", "llm", [_citation_dict(c) for c in cits[:3]], ok=False)
        used = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text) if 1 <= int(n) <= len(cits)})
        chosen = [cits[i - 1] for i in used] or cits[:3]
        return ChatReply("qa", text, "llm", [_citation_dict(c) for c in chosen])

    # ---------------- sửa giáo án ----------------

    def edit_plan(self, message: str, request: LessonRequest, plan: LessonPlan5512, chunks: Sequence[SourceCitation] = ()) -> ChatReply:
        parsed = parse_minute_edit(message, plan)
        if parsed is not None:
            return self._edit_minutes(parsed, request, plan, chunks)
        if self.llm is None:
            return ChatReply("edit", "Chế độ offline chỉ sửa được số phút của một hoạt động, ví dụ: "
                                     "“tăng Luyện tập lên 25 phút” hoặc “giảm Khởi động 2 phút”. "
                                     "Các yêu cầu sửa nội dung cần cấu hình LLM.", "offline", ok=False)
        return self._edit_with_llm(message, request, plan, chunks)

    def _verify(self, request: LessonRequest, plan: LessonPlan5512, chunks) -> CriticReport:
        critic = CriticAgent(self.llm, CriticConfig(use_llm=self.llm is not None))
        return critic.review(request, plan, chunks).report

    def _finish(self, request, plan, report, changes, mode) -> ChatReply:
        """Chỉ áp dụng bản sửa khi QUA kiểm định; ngược lại giữ nguyên giáo án cũ và báo lỗi."""
        if report.is_passed:
            answer = "Đã sửa giáo án:\n" + "\n".join(f"- {c}" for c in changes) + "\nKiểm định đạt (AST + Sandbox + Critic)."
            return ChatReply("edit", answer, mode, ok=True, changes=changes, plan=plan,
                             critic_report=report, verification=verify_plan(plan, request.target_bai))
        issues = (report.ast_violations + report.sandbox_failures)[:5] or \
            [ln.strip("- ").strip() for ln in report.revision_instructions.splitlines() if ln.strip().startswith("-")][:5]
        answer = ("Bản sửa KHÔNG qua kiểm định nên giáo án hiện tại được giữ nguyên. Lỗi chính:\n"
                  + "\n".join(f"- {i}" for i in issues) + "\nHãy diễn đạt lại yêu cầu cụ thể hơn.")
        return ChatReply("edit", answer, mode, ok=False, changes=[], plan=None, critic_report=report)

    def _edit_minutes(self, parsed: Tuple[int, int], request: LessonRequest, plan: LessonPlan5512, chunks) -> ChatReply:
        idx, new_value = parsed
        old = [int(a.duration_minutes) for a in plan.activities]
        new = rebalance_minutes(old, idx, new_value, request.target_minutes)
        name = plan.activities[idx].activity_name
        if new is None:
            return ChatReply("edit", f"Không thể đặt “{name}” = {new_value} phút: tổng phải giữ đúng {request.target_minutes} phút "
                                     f"và mỗi hoạt động còn ít nhất {MIN_ACTIVITY_MINUTES} phút.", self.mode, ok=False)
        edited = plan.model_copy(deep=True)
        for a, m in zip(edited.activities, new):
            a.duration_minutes = m
        changes = [f"{a.activity_name}: {o} → {n} phút" for a, o, n in zip(edited.activities, old, new) if o != n]
        if not changes:
            return ChatReply("edit", f"“{name}” đã là {new_value} phút, không có gì thay đổi.", self.mode)
        return self._finish(request, edited, self._verify(request, edited, chunks), changes, self.mode)

    def _edit_with_llm(self, message: str, request: LessonRequest, plan: LessonPlan5512, chunks) -> ChatReply:
        lesson = self.rules.lesson(request.target_bai) or {}
        context = "\n\n".join(f"[{i}] doc_name=\"{c.doc_name}\" bai_so={c.bai_so} section_title=\"{c.section_title}\" "
                              f"page_number={c.page_number}\n{c.quoted_text[:600]}" for i, c in enumerate(chunks, start=1)) or "(không có)"
        prompt = load_prompt("chat_edit_user").format(bai=request.target_bai, title=lesson.get("title", ""), minutes=request.target_minutes,
                                                      message=message, scope=scope_summary(request.target_bai), context=context,
                                                      plan=plan.model_dump_json())
        try:
            data = extract_json(self.llm.complete(load_prompt("designer_system"), prompt).text)
            edited = LessonPlan5512.model_validate(data) if data else None
        except Exception:
            edited = None
        if edited is None:
            return ChatReply("edit", "LLM không trả về giáo án hợp lệ; giáo án hiện tại được giữ nguyên. Hãy diễn đạt lại yêu cầu.",
                             "llm", ok=False)
        report = self._verify(request, edited, chunks)
        revised = False
        if not report.is_passed and (report.ast_violations or report.sandbox_failures):
            profile = build_profile(request)
            fixed = DetailDesigner(self.llm).design(request, None, profile, list(chunks), previous=edited,
                                                    revision=report.revision_instructions, iteration=1)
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
        fields = [f for f in ("activity_name", "goal", "content", "expected_product", "step1_transfer",
                              "step2_execute", "step3_report", "step4_conclude") if getattr(a, f) != getattr(b, f)]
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


__all__ = ["LessonChatbot", "ChatReply", "classify_intent_rules", "parse_minute_edit", "rebalance_minutes", "describe_changes"]

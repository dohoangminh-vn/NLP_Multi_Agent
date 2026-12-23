"""Detail & Worksheet Designer (TV3) – sinh chi tiết CV 5512 + 3 phiếu + Revision Mode.

* Có LLM: prompt `src/prompts/designer_*.md` + few-shot từ `src/prompts/worksheet_bank.json`.
  Revision Mode: gửi bản nháp trước + `critic_report.revision_instructions`, chỉ sửa phần lỗi.
* Không có LLM (chế độ offline/demo): dựng giáo án tất định từ khung đã duyệt, chunk SGK đã truy hồi
  và ngân hàng phiếu đã kiểm định. KHÔNG dùng chế độ này để báo cáo số liệu benchmark.

Bất biến sau mọi lần sinh: số phút từng hoạt động = khung GV đã duyệt (HITL là quyết định của GV).
"""

from __future__ import annotations

import json
from functools import lru_cache

from src.agents.activity_enricher import ActivityEnrichmentBuilder
from src.agents.pedagogy_enrichment import JsonPedagogicalEnrichmentRepository
from src.agents.profiler import ACTIVITIES, build_profile
from src.prompts import load_prompt
from src.rag.ingest import load_yccd
from src.rag.interfaces import PedagogicalEnrichmentProvider
from src.schemas import (
    Activity5512,
    LessonOutline,
    LessonPlan5512,
    LessonRequest,
    SourceCitation,
    WorksheetItem,
)
from src.tools.ast_guard import ROOT, _get, scope_summary
from src.utils.llm import LLMClient, extract_json

BANK_PATH = ROOT / "src" / "prompts" / "worksheet_bank.json"  # few-shot đã kiểm định AST + Sandbox

PLAN_SKELETON = {
    "knowledge_goals": "...", "general_competencies": "...", "cs_competencies": "NLa/NLc: ...", "qualities": "...",
    "teaching_materials": "...",
    "activities": [{
        "activity_name": "Khởi động", "duration_minutes": 0, "goal": "...", "content": "...", "expected_product": "...",
        "step1_transfer": "...", "step2_execute": "...", "step3_report": "...", "step4_conclude": "...",
        "citations": [{"doc_name": "...", "bai_so": 0, "section_title": "...", "page_number": 0, "quoted_text": "..."}],
    }],
    "worksheets": [{
        "tier": "Cơ bản | Đạt chuẩn | Nâng cao", "bloom_level": "Nhớ/Hiểu | Vận dụng | Phân tích/Sáng tạo",
        "prompt_text": "...", "starter_code": "...", "solution_code": "...",
        "test_cases": [{"stdin_data": "...", "expected_stdout": "...", "is_edge_case": False}],
    }],
}


@lru_cache(maxsize=1)
def load_bank() -> dict[str, dict]:
    if not BANK_PATH.exists():
        return {}
    return json.loads(BANK_PATH.read_text(encoding="utf-8")).get("lessons", {})


def bank_worksheets(bai: int) -> list[WorksheetItem]:
    return [WorksheetItem.model_validate(w) for w in load_bank().get(str(bai), {}).get("worksheets", [])]


def _activity_name(title: str) -> str:
    for a in ACTIVITIES:
        if title.strip().lower().startswith(a.lower()):
            return a
    return title.split(":")[0].strip() or title


def enforce_outline(plan: LessonPlan5512, outline: LessonOutline | None) -> LessonPlan5512:
    """Ép số phút (và thứ tự) theo khung đã duyệt khi số hoạt động khớp."""
    if outline and len(outline.activity_minutes) == len(plan.activities):
        for act, m in zip(plan.activities, outline.activity_minutes, strict=False):
            act.duration_minutes = int(m)
    return plan


def _format_chunks(chunks: list[SourceCitation], limit: int = 9000) -> str:
    out, used = [], 0
    for i, c in enumerate(chunks, start=1):
        img_line = (
            f"\n[IMAGE: {c.image_path} | {c.figure_caption or c.quoted_text}]"
            if c.image_path
            else ""
        )
        s = (
            f"[{i}] doc_name=\"{c.doc_name}\" bai_so={c.bai_so} "
            f"section_title=\"{c.section_title}\" page_number={c.page_number}"
            f"{img_line}\n{c.quoted_text}"
        )
        if used + len(s) > limit:
            break
        out.append(s)
        used += len(s)
    return "\n\n".join(out) or "(không có)"


def _clean_excerpt(text: str, max_chars: int = 800) -> str:
    """Trim long chunk excerpts at a clean line/word boundary without breaking code fences."""
    raw = (text or "").strip()
    if len(raw) <= max_chars:
        return raw
    cut = raw[:max_chars]
    # If truncation landed inside an unclosed ``` fence, cut before that fence
    if cut.count("```") % 2 == 1:
        fence_pos = cut.rfind("```")
        if fence_pos > 0:
            cut = cut[:fence_pos].rstrip()
    nl_pos = cut.rfind("\n")
    if nl_pos >= max_chars // 2:
        return cut[:nl_pos].rstrip()
    sp_pos = cut.rfind(" ")
    if sp_pos >= max_chars // 2:
        return cut[:sp_pos].rstrip() + "…"
    return cut.rstrip() + "…"


def _is_sbt_answer_chunk(c: SourceCitation) -> bool:
    sec = (c.section_title or "").strip().upper()
    body = (c.quoted_text or "").strip()
    if sec.startswith(("ĐÁP ÁN", "HƯỚNG DẪN", "LỜI GIẢI")):
        return True
    return "SBT" in (c.doc_name or "") and "Chương trình có thể viết như sau" in body


def assign_citations(chunks: list[SourceCitation]) -> dict[str, list[SourceCitation]]:
    """Chia chunk truy hồi cho 4 hoạt động theo tên mục (SGK: "SAU BÀI NÀY EM SẼ", "1. LỆNH FOR",
    "Hoạt động 1…", "Ví dụ…", "THỰC HÀNH", "LUYỆN TẬP", "VẬN DỤNG"; SBT: "Bài tập 20.1"...).
    Hoạt động nào chưa có nguồn thì lấy chunk còn lại để luôn có trích dẫn."""
    def title(c):
        return (c.section_title or "").strip().upper()

    groups: dict[str, list[SourceCitation]] = {a: [] for a in ACTIVITIES}
    used = set()

    def take(name, pred, n):
        for c in chunks:
            if len(groups[name]) >= n:
                break
            if id(c) not in used and pred(c):
                groups[name].append(c)
                used.add(id(c))

    take("Vận dụng", lambda c: title(c).startswith("VẬN DỤNG") and not _is_sbt_answer_chunk(c), 1)
    take(
        "Luyện tập",
        lambda c: (
            title(c).startswith(("THỰC HÀNH", "LUYỆN TẬP", "BÀI TẬP")) or "SBT" in c.doc_name
        )
        and not _is_sbt_answer_chunk(c),
        2,
    )
    take("Khởi động", lambda c: title(c).startswith(("SAU BÀI", "MỞ ĐẦU")), 1)
    take("Hình thành kiến thức", lambda c: c.image_path is not None, 2)
    take(
        "Hình thành kiến thức",
        lambda c: "SGK" in c.doc_name
        and not title(c).startswith(("VẬN DỤNG", "LUYỆN TẬP"))
        and not _is_sbt_answer_chunk(c),
        4,
    )
    for name in ACTIVITIES:  # bảo đảm mỗi hoạt động có ít nhất 1 nguồn
        if not groups[name]:
            take(name, lambda c: not _is_sbt_answer_chunk(c), 1)
        if not groups[name]:
            take(name, lambda c: True, 1)
    return groups


class DetailDesigner:
    def __init__(
        self,
        llm: LLMClient | None = None,
        yccd_loader=load_yccd,
        max_json_retries: int = 1,
        enrichment_provider: PedagogicalEnrichmentProvider | None = None,
    ):
        self.llm = llm
        self.yccd_loader = yccd_loader
        self.max_json_retries = max_json_retries
        self.enrichment_provider = enrichment_provider or JsonPedagogicalEnrichmentRepository()
        self._enricher = ActivityEnrichmentBuilder()

    # ---------------- LLM ----------------

    def build_prompt(self, req: LessonRequest, outline: LessonOutline | None, profile: dict, chunks: list[SourceCitation]) -> str:
        yccd = self.yccd_loader(req.target_bai)
        bank = bank_worksheets(req.target_bai)
        fewshot = json.dumps([{"tier": w.tier, "bloom_level": w.bloom_level, "prompt_text": w.prompt_text} for w in bank],
                             ensure_ascii=False, indent=1) if bank else "(không có)"
        ol = outline or LessonOutline()
        outline_txt = "\n".join(
            f"- {t} – {m} phút"
            for t, m in zip(ol.activity_titles, ol.activity_minutes, strict=False)
        )
        outline_txt += "\nMục tiêu 3 phiếu: " + "; ".join(ol.worksheet_goals)
        enrichment = self.enrichment_provider.get_enrichment(req.target_bai)
        return load_prompt("designer_user").format(
            bai=req.target_bai, topic=req.topic_name, scope_mode=req.scope_mode, minutes=req.target_minutes,
            ratios=f"{req.basic_ratio:.0%}/{req.standard_ratio:.0%}/{req.advanced_ratio:.0%}",
            emphasis=profile.get("emphasis", ""), lab_notes=" ".join(profile.get("lab_notes", [])),
            outline=outline_txt, yccd="\n".join(f"- {y['code']}: {y['text']}" for y in yccd) or "(chưa có)",
            scope=scope_summary(req.target_bai), context=_format_chunks(chunks),
            enrichment=self._enricher.format_for_prompt(enrichment),
            fewshot=fewshot,
            skeleton=json.dumps(PLAN_SKELETON, ensure_ascii=False),
        )

    def _ask(self, user: str) -> LessonPlan5512 | None:
        note = ""
        for _ in range(1 + self.max_json_retries):
            text = self.llm.complete(load_prompt("designer_system"), user + note).text
            data = extract_json(text)
            if data is not None:
                try:
                    return LessonPlan5512.model_validate(data)
                except Exception as exc:
                    note = f"\n\nLƯU Ý: lần trước JSON sai cấu trúc ({str(exc)[:200]}). Trả lại đúng khung."
                    continue
            note = "\n\nLƯU Ý: lần trước không trả về JSON hợp lệ. Chỉ trả về JSON."
        return None

    def design(self, req: LessonRequest, outline: LessonOutline | None, profile: dict, chunks: list[SourceCitation],
               previous: LessonPlan5512 | None = None, revision: str = "", iteration: int = 0) -> LessonPlan5512 | None:
        if self.llm is None:
            if previous is not None and revision:
                return self.offline_revise(req, previous)
            return self.offline_plan(req, outline, profile, chunks)
        user = self.build_prompt(req, outline, profile, chunks)
        if previous is not None and revision:
            user += "\n\n" + load_prompt("designer_revision").format(previous=previous.model_dump_json(), iteration=iteration, instructions=revision)
        plan = self._ask(user)
        if plan is None:
            return previous  # giữ bản hợp lệ gần nhất
        plan = enforce_outline(plan, outline)
        enrichment = self.enrichment_provider.get_enrichment(req.target_bai)
        return self._enricher.merge_missing_components(
            plan,
            enrichment,
            retrieved_chunks=chunks,
            emphasis=profile.get("emphasis", ""),
        )

    # ---------------- offline ----------------

    def offline_plan(self, req: LessonRequest, outline: LessonOutline | None, profile: dict, chunks: list[SourceCitation]) -> LessonPlan5512:
        own = [c for c in chunks if c.bai_so == req.target_bai] or list(chunks)
        groups = assign_citations(own)
        ol = outline or LessonOutline(activity_titles=ACTIVITIES, activity_minutes=[a["minutes"] for a in profile["activities"]])
        yccd = self.yccd_loader(req.target_bai)
        emphasis = profile.get("emphasis", "")
        worksheets = bank_worksheets(req.target_bai)
        acts = []
        for title, minutes in zip(ol.activity_titles, ol.activity_minutes, strict=False):
            name = _activity_name(title)
            cits = [
                c.model_copy(update={"quoted_text": _clean_excerpt(c.quoted_text, 600)})
                for c in groups.get(name, [])
            ]
            text_cits = [c for c in cits if not c.image_path]
            content = "\n\n".join(_clean_excerpt(c.quoted_text, 800) for c in (text_cits or cits)) or title
            acts.append(Activity5512(
                activity_name=name, duration_minutes=int(minutes), goal=title.split(":", 1)[-1].strip(),
                content=content,
                expected_product={"Khởi động": "Câu trả lời của HS cho tình huống mở đầu",
                                  "Hình thành kiến thức": "HS nêu được cú pháp, chạy được ví dụ SGK",
                                  "Luyện tập": "Bài làm hoàn chỉnh của HS trên 3 Phiếu học tập phân hóa (Cơ bản – Đạt chuẩn – Nâng cao)",
                                  "Vận dụng": "Chương trình giải bài toán vận dụng"}.get(name, "Sản phẩm học tập của HS"),
                step1_transfer=f"GV giao nhiệm vụ: {title}. {emphasis if name == 'Hình thành kiến thức' else ''}".strip(),
                step2_execute="HS làm việc cá nhân/cặp đôi trên máy tính; GV quan sát, hỗ trợ nhóm Cơ bản." if name == "Luyện tập"
                else "HS thực hiện nhiệm vụ theo hướng dẫn trong SGK; GV theo dõi, gợi ý.",
                step3_report="Đại diện HS trình bày kết quả, các HS khác nhận xét, bổ sung.",
                step4_conclude="GV nhận xét, chốt kiến thức trọng tâm" + (f": {yccd[0]['text']}" if yccd and name == "Hình thành kiến thức" else "."),
                citations=cits,
            ))
        enrichment = self.enrichment_provider.get_enrichment(req.target_bai)
        acts = self._enricher.enrich_activities(
            acts, enrichment, emphasis=emphasis, worksheets=worksheets
        )
        lesson_goals = " ".join(y["text"] for y in yccd)
        return LessonPlan5512(
            knowledge_goals=lesson_goals or ol.objective_summary,
            general_competencies="Tự chủ và tự học; Giao tiếp và hợp tác; Giải quyết vấn đề và sáng tạo.",
            cs_competencies="NLc: Giải quyết vấn đề với sự hỗ trợ của CNTT và truyền thông; NLa: Sử dụng môi trường lập trình Python.",
            qualities="Chăm chỉ, trách nhiệm, trung thực khi kiểm thử chương trình.",
            teaching_materials=f"Phòng máy có Python; SGK, SBT Tin học 10 (Kết nối tri thức); 3 phiếu học tập. {req.lab_constraints}".strip(),
            activities=acts,
            worksheets=worksheets,
        )

    def offline_revise(self, req: LessonRequest, previous: LessonPlan5512) -> LessonPlan5512:
        """Offline: thay phiếu lỗi bằng phiếu đã kiểm định trong ngân hàng (cùng tier)."""
        bank = {w.tier: w for w in bank_worksheets(req.target_bai)}
        plan = previous.model_copy(deep=True)
        plan.worksheets = [bank.get(w.tier, w) for w in plan.worksheets] or list(bank.values())
        return plan

    # ---------------- LangGraph node ----------------

    def __call__(self, state) -> dict:
        req = _get(state, "request")
        req = LessonRequest.model_validate(req) if isinstance(req, dict) else req
        outline = _get(state, "outline")
        outline = LessonOutline.model_validate(outline) if isinstance(outline, dict) else outline
        raw = _get(state, "bloom_matrix_json", "") or ""
        profile = json.loads(raw) if raw else build_profile(req)
        chunks = [c if isinstance(c, SourceCitation) else SourceCitation.model_validate(c) for c in (_get(state, "retrieved_chunks", []) or [])]
        prev = _get(state, "draft_plan")
        prev = LessonPlan5512.model_validate(prev) if isinstance(prev, dict) else prev
        report = _get(state, "critic_report")
        revision = (_get(report, "revision_instructions", "") or "") if report is not None and not _get(report, "is_passed", False) else ""
        plan = self.design(req, outline, profile, chunks, prev, revision, int(_get(state, "iteration", 0) or 0))
        return {"draft_plan": plan}

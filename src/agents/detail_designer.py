"""Detail & Worksheet Designer – sinh giáo án chi tiết chuẩn CV 5512, 3 phiếu phân hoá và tự sửa lỗi.

* Có LLM: prompt `src/prompts/designer_*.md` + few-shot từ `src/prompts/worksheet_bank.json`.
  Revision Mode: gửi bản nháp trước + `critic_report.revision_instructions`, chỉ sửa phần lỗi.
* Không có LLM (chế độ offline/demo): dựng giáo án tất định từ khung đã duyệt, chunk SGK đã truy hồi
  và ngân hàng phiếu đã kiểm định. KHÔNG dùng chế độ này để báo cáo số liệu benchmark.

Bất biến sau mọi lần sinh:
- Số phút từng hoạt động = khung GV đã duyệt (HITL là quyết định của GV).
- Với chế độ lập trình, `starter_code` được làm sạch qua `sanitize_worksheet_item` để không lộ lời giải.
"""

from __future__ import annotations

import json
from functools import lru_cache

from src.agents.activity_enricher import ActivityEnrichmentBuilder
from src.agents.pedagogy_enrichment import JsonPedagogicalEnrichmentRepository
from src.agents.profiler import ACTIVITIES, build_profile, load_lesson_yccd_meta, load_yccd_items
from src.prompts import load_prompt
from src.rag.interfaces import PedagogicalEnrichmentProvider
from src.schemas import (
    Activity5512,
    LessonOutline,
    LessonPlan5512,
    LessonRequest,
    SourceCitation,
    WorksheetItem,
)
from src.tools.ast_guard import ROOT, _get, canonical_tier, scope_summary
from src.tools.bloom_metrics import default_activity_blooms
from src.utils.llm import LLMClient, extract_json

BANK_PATH = ROOT / "src" / "prompts" / "worksheet_bank.json"  # few-shot đã kiểm định AST + Sandbox

PLAN_SKELETON = {
    "knowledge_goals": "...", "general_competencies": "...", "cs_competencies": "NLa/NLc: ...", "qualities": "...",
    "teaching_materials": "...",
    "activities": [{
        "activity_name": "Khởi động", "duration_minutes": 0, "goal": "...", "content": "...", "expected_product": "...",
        "step1_transfer": "...", "step2_execute": "...", "step3_report": "...", "step4_conclude": "...",
        "bloom_levels": ["Nhớ", "Hiểu"], "yccd_ids": ["F10.B20.YC1"], "differentiation_notes": "...",
        "citations": [{"doc_name": "...", "bai_so": 0, "section_title": "...", "page_number": 0, "quoted_text": "..."}],
    }],
    "worksheets": [{
        "tier": "Cơ bản | Đạt chuẩn | Nâng cao", "bloom_level": "Nhớ/Hiểu | Vận dụng | Phân tích/Sáng tạo",
        "points": 3.0, "rubric": ["Tiêu chí 1", "Tiêu chí 2"], "hints": ["Gợi ý bước 1"],
        "prompt_text": "...", "starter_code": "...", "solution_code": "...",
        "test_cases": [{"stdin_data": "...", "expected_stdout": "...", "is_edge_case": False}],
    }],
}


def _enrich_worksheet_defaults(ws: WorksheetItem, lesson_mode: str = "programming") -> WorksheetItem:
    t = canonical_tier(ws.tier or "")
    updates: dict = {}
    if not ws.points or ws.points <= 0:
        updates["points"] = {"co ban": 3.0, "dat chuan": 4.0, "nang cao": 3.0}.get(t or "", 3.0)
    if not ws.rubric:
        if t == "co ban":
            updates["rubric"] = [
                "1.5đ: Xác định đúng khái niệm/bước thực hiện hoặc điền đúng chỗ trống.",
                "1.5đ: Trình bày/chạy tay (trace) đúng kết quả với ví dụ mẫu.",
            ]
        elif t == "dat chuan":
            updates["rubric"] = (
                [
                    "2.0đ: Chương trình đúng cú pháp trong phạm vi bài học.",
                    "2.0đ: Vượt qua toàn bộ test case chuẩn input/output.",
                ]
                if lesson_mode == "programming"
                else [
                    "2.0đ: Áp dụng đúng kiến thức vào tình huống thực tế.",
                    "2.0đ: Lập luận mạch lạc, dẫn chứng sát tài liệu nguồn.",
                ]
            )
        else:
            updates["rubric"] = (
                [
                    "1.5đ: Phân tích đúng trường hợp biên / nguyên nhân lỗi.",
                    "1.5đ: Đề xuất giải pháp hoặc cải tiến vượt qua test biên.",
                ]
                if lesson_mode == "programming"
                else [
                    "1.5đ: Phân tích sâu đa chiều vấn đề/rủi ro.",
                    "1.5đ: Đề xuất, đánh giá và sáng tạo giải pháp mới hợp lý.",
                ]
            )
    if not ws.hints:
        if t == "co ban":
            updates["hints"] = ["Đọc kỹ ví dụ mẫu trong SGK và lập bảng theo dõi từng bước."]
        elif t == "dat chuan":
            updates["hints"] = ["Xác định rõ dữ liệu đầu vào (Input), xử lý chính và đầu ra (Output)."]
        else:
            updates["hints"] = ["Thử tự kiểm thử với các trường hợp biên (giá trị 0, âm, rỗng hoặc dữ liệu lớn)."]
    return ws.model_copy(update=updates) if updates else ws


def _general_worksheets(topic: str) -> list[WorksheetItem]:
    label = topic or "nội dung bài học"
    return [
        WorksheetItem(
            tier="Cơ bản",
            bloom_level="Nhớ/Hiểu",
            points=3.0,
            prompt_text=f"Nêu các khái niệm cốt lõi của '{label}' và giải thích ngắn gọn bằng ví dụ minh họa gần gũi trong tài liệu nguồn.",
            rubric=[
                "1.5đ: Nêu đúng và đủ các khái niệm/thuật ngữ trọng tâm.",
                "1.5đ: Giải thích dễ hiểu kèm ít nhất 1 ví dụ đúng.",
            ],
            hints=["Gạch chân các từ khóa chính trong phần kiến thức mới của tài liệu."],
        ),
        WorksheetItem(
            tier="Đạt chuẩn",
            bloom_level="Vận dụng",
            points=4.0,
            prompt_text=f"Vận dụng kiến thức '{label}' để thực hiện giải quyết một tình huống thực tiễn (nêu rõ các bước áp dụng và kết quả dự kiến).",
            rubric=[
                "2.0đ: Áp dụng đúng quy trình/nguyên tắc đã học.",
                "2.0đ: Trình bày rõ ràng, có căn cứ đối chiếu với tài liệu.",
            ],
            hints=["Chia tình huống thành 3 ý: Đầu vào / Vấn đề, Kiến thức áp dụng, Giải pháp."],
        ),
        WorksheetItem(
            tier="Nâng cao",
            bloom_level="Phân tích/Sáng tạo",
            points=3.0,
            prompt_text=f"Phân tích ưu – nhược điểm hoặc sai lầm thường gặp liên quan đến '{label}', sau đó đánh giá và đề xuất cải tiến hoặc thiết kế một kịch bản ứng dụng mới.",
            rubric=[
                "1.5đ: Phân tích được ít nhất 2 rủi ro/trường hợp biên có lý lẽ chặt chẽ.",
                "1.5đ: Đề xuất giải pháp/cải tiến sáng tạo, khả thi và đúng phạm vi bài.",
            ],
            hints=["So sánh cách làm thông thường với phương án tối ưu hơn trong bối cảnh thực tế."],
        ),
    ]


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
    """Chia chunk truy hồi cho 4 hoạt động theo tên mục. Hoạt động nào chưa có nguồn thì lấy chunk còn lại."""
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
    for name in ACTIVITIES:
        if not groups[name]:
            take(name, lambda c: not _is_sbt_answer_chunk(c), 1)
        if not groups[name]:
            take(name, lambda c: True, 1)
    return groups


class DetailDesigner:
    def __init__(
        self,
        llm: LLMClient | None = None,
        yccd_loader=load_yccd_items,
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
        is_prog = req.lesson_mode == "programming" and 16 <= req.target_bai <= 29
        yccd = self.yccd_loader(req.target_bai) if is_prog else []
        bank = bank_worksheets(req.target_bai) if is_prog else []
        fewshot = json.dumps(
            [{"tier": w.tier, "bloom_level": w.bloom_level, "prompt_text": w.prompt_text} for w in bank],
            ensure_ascii=False,
            indent=1,
        ) if bank else "(không có)"
        ol = outline or LessonOutline()
        outline_lines = []
        for idx, (t, m) in enumerate(zip(ol.activity_titles, ol.activity_minutes, strict=False)):
            bl = ol.activity_bloom_levels[idx] if idx < len(ol.activity_bloom_levels) else []
            bl_txt = f" [Bloom: {', '.join(bl)}]" if bl else ""
            outline_lines.append(f"- {t} – {m} phút{bl_txt}")
        outline_txt = "\n".join(outline_lines)
        outline_txt += "\nMục tiêu 3 phiếu: " + "; ".join(ol.worksheet_goals)
        enrichment = self.enrichment_provider.get_enrichment(req.target_bai) if is_prog else None
        scope_txt = (
            scope_summary(req.target_bai)
            if is_prog
            else "Chế độ bài học tổng quát (không ép buộc code Python; ưu tiên hoạt động và phiếu phân hóa theo tài liệu nguồn)."
        )
        return load_prompt("designer_user").format(
            bai=req.target_bai, topic=req.topic_name, scope_mode=req.scope_mode, minutes=req.target_minutes,
            ratios=f"{req.basic_ratio:.0%}/{req.standard_ratio:.0%}/{req.advanced_ratio:.0%}",
            emphasis=profile.get("emphasis", ""),
            bloom_guidance=profile.get("bloom_guidance", ""),
            target_bloom=json.dumps(profile.get("target_bloom_distribution", {}), ensure_ascii=False),
            lab_notes=" ".join(profile.get("lab_notes", [])),
            outline=outline_txt, yccd="\n".join(f"- {y['code']}: {y['text']}" for y in yccd) or "(chưa có)",
            scope=scope_txt, context=_format_chunks(chunks),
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
            user += "\n\n" + load_prompt("designer_revision").format(
                previous=previous.model_dump_json(), iteration=iteration, instructions=revision
            )
        plan = self._ask(user)
        if plan is None:
            return previous  # giữ bản hợp lệ gần nhất
        plan = enforce_outline(plan, outline)
        plan.worksheets = [_enrich_worksheet_defaults(w, req.lesson_mode) for w in plan.worksheets]
        if req.lesson_mode == "programming" and plan.worksheets:
            from src.classroom.exercise_pool import sanitize_worksheet_item

            plan.worksheets = [sanitize_worksheet_item(w, run_sandbox_check=True) for w in plan.worksheets]
        if req.lesson_mode == "programming" and 16 <= req.target_bai <= 29:
            enrichment = self.enrichment_provider.get_enrichment(req.target_bai)
            return self._enricher.merge_missing_components(
                plan,
                enrichment,
                retrieved_chunks=chunks,
                emphasis=profile.get("emphasis", ""),
            )
        return plan

    # ---------------- offline ----------------

    def offline_plan(self, req: LessonRequest, outline: LessonOutline | None, profile: dict, chunks: list[SourceCitation]) -> LessonPlan5512:
        is_prog = req.lesson_mode == "programming" and 16 <= req.target_bai <= 29
        own = [c for c in chunks if (c.bai_so == req.target_bai or not is_prog)] or list(chunks)
        groups = assign_citations(own)
        ol = outline or LessonOutline(activity_titles=ACTIVITIES, activity_minutes=[a["minutes"] for a in profile["activities"]])
        yccd = self.yccd_loader(req.target_bai) if is_prog else []
        yccd_meta = load_lesson_yccd_meta(req.target_bai) if is_prog else {"competency_codes": ["NLa", "NLc"]}
        emphasis = profile.get("emphasis", "")
        raw_ws = bank_worksheets(req.target_bai) if is_prog else _general_worksheets(req.topic_name)
        worksheets = [_enrich_worksheet_defaults(w, req.lesson_mode) for w in raw_ws]
        diff_by_act = {
            "Khởi động": f"Phân hóa gợi mở: {emphasis}",
            "Hình thành kiến thức": "Nhóm Cơ bản bám sát bảng/ví dụ mẫu; nhóm Đạt chuẩn & Nâng cao chủ động phân tích thêm câu hỏi mở.",
            "Luyện tập": f"Phân hóa 3 phiếu theo tỉ lệ lớp Cơ bản {req.basic_ratio:.0%} / Đạt chuẩn {req.standard_ratio:.0%} / Nâng cao {req.advanced_ratio:.0%}.",
            "Vận dụng": "Nhóm Cơ bản hoàn thiện bài chuẩn; nhóm Nâng cao phân tích trường hợp biên, đánh giá giải pháp và mở rộng đề bài.",
        }
        acts = []
        for idx, (title, minutes) in enumerate(zip(ol.activity_titles, ol.activity_minutes, strict=False)):
            name = _activity_name(title)
            cits = [
                c.model_copy(update={"quoted_text": _clean_excerpt(c.quoted_text, 600)})
                for c in groups.get(name, [])
            ]
            text_cits = [c for c in cits if not c.image_path]
            content = "\n\n".join(_clean_excerpt(c.quoted_text, 800) for c in (text_cits or cits)) or title
            bloom_lvls = (
                list(ol.activity_bloom_levels[idx])
                if idx < len(ol.activity_bloom_levels) and ol.activity_bloom_levels[idx]
                else default_activity_blooms(name, req.basic_ratio, req.advanced_ratio)
            )
            yccd_ids = (
                list(ol.activity_yccd_ids[idx])
                if idx < len(ol.activity_yccd_ids) and ol.activity_yccd_ids[idx]
                else [y["code"] for y in yccd if y.get("code")]
            )
            acts.append(Activity5512(
                activity_name=name,
                duration_minutes=int(minutes),
                goal=title.split(":", 1)[-1].strip(),
                content=content,
                expected_product={
                    "Khởi động": "Câu trả lời của HS cho tình huống mở đầu",
                    "Hình thành kiến thức": "HS nêu được cú pháp, giải thích và chạy thử ví dụ SGK" if is_prog else "HS trình bày, phân biệt và tóm tắt được ý chính từ tài liệu",
                    "Luyện tập": "Bài làm hoàn chỉnh của HS trên 3 Phiếu học tập phân hóa (Cơ bản – Đạt chuẩn – Nâng cao)",
                    "Vận dụng": "Chương trình giải bài toán vận dụng, kiểm thử biên và đề xuất cải tiến" if is_prog else "Sản phẩm phân tích, đánh giá và đề xuất giải pháp thực tế",
                }.get(name, "Sản phẩm học tập của HS"),
                step1_transfer=f"GV giao nhiệm vụ: {title}. {emphasis if name == 'Hình thành kiến thức' else ''}".strip(),
                step2_execute="HS làm việc cá nhân/cặp đôi; GV quan sát, hỗ trợ nhóm Cơ bản bằng gợi ý." if name == "Luyện tập"
                else "HS thực hiện nhiệm vụ theo hướng dẫn trong học liệu; GV theo dõi, gợi ý.",
                step3_report="Đại diện HS trình bày kết quả, các HS khác nhận xét, bổ sung.",
                step4_conclude="GV nhận xét, chốt kiến thức trọng tâm" + (f": {yccd[0]['text']}" if yccd and name == "Hình thành kiến thức" else "."),
                citations=cits,
                bloom_levels=bloom_lvls,
                yccd_ids=yccd_ids,
                differentiation_notes=diff_by_act.get(name, emphasis),
            ))
        if is_prog:
            enrichment = self.enrichment_provider.get_enrichment(req.target_bai)
            acts = self._enricher.enrich_activities(
                acts, enrichment, emphasis=emphasis, worksheets=worksheets
            )
        lesson_goals = " ".join(y["text"] for y in yccd)
        comp_codes = ", ".join(yccd_meta.get("competency_codes") or ["NLa", "NLc"])
        return LessonPlan5512(
            knowledge_goals=lesson_goals or ol.objective_summary,
            general_competencies="Tự chủ và tự học; Giao tiếp và hợp tác; Giải quyết vấn đề và sáng tạo.",
            cs_competencies=f"{comp_codes}: Phát triển năng lực Tin học theo Chương trình GDPT 2018.",
            qualities="Chăm chỉ, trách nhiệm, trung thực khi học tập và kiểm thử.",
            teaching_materials=(
                f"Phòng máy có Python; SGK, SBT Tin học 10 (Kết nối tri thức); 3 phiếu học tập. {req.lab_constraints}".strip()
                if is_prog
                else f"Tài liệu học tập PDF đã nạp; phiếu học tập phân hóa 3 mức. {req.lab_constraints}".strip()
            ),
            activities=acts,
            worksheets=worksheets,
        )

    def offline_revise(self, req: LessonRequest, previous: LessonPlan5512) -> LessonPlan5512:
        """Offline: thay phiếu lỗi bằng phiếu đã kiểm định trong ngân hàng (cùng tier)."""
        raw_bank = bank_worksheets(req.target_bai) if req.lesson_mode == "programming" else _general_worksheets(req.topic_name)
        bank = {w.tier: _enrich_worksheet_defaults(w, req.lesson_mode) for w in raw_bank}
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

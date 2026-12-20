"""Builder assembling verified 5-component pedagogical enrichment into CV 5512 activities."""

from __future__ import annotations

from collections.abc import Sequence

from src.agents.pedagogy_enrichment import LessonEnrichment
from src.schemas import Activity5512, WorksheetItem


class ActivityEnrichmentBuilder:
    """Composes 5 Rubric-Level-5 pedagogical components into Activity5512 fields (SRP/Builder)."""

    def format_for_prompt(self, enrichment: LessonEnrichment | None) -> str:
        """Render verified 5-component enrichment as structured context for LLM prompts."""
        if enrichment is None:
            return "(không có)"

        parts: list[str] = [f"BÀI {enrichment.bai_so} – {enrichment.ten_bai}"]
        if enrichment.visual_table_markdown:
            parts.append("Bảng ngữ liệu SGK:\n" + enrichment.visual_table_markdown)

        task_lines: list[str] = []
        for sub in enrichment.sub_tasks:
            imgs = f" [Ảnh: {', '.join(sub.all_image_paths)}]" if sub.all_image_paths else ""
            qs = " | ".join(sub.discussion_questions)
            ans = " | ".join(sub.expected_answers)
            task_lines.append(
                f"- {sub.task_code} ({sub.sgk_section}){imgs}: {sub.title}\n"
                f"  Câu hỏi: {qs}\n  Đáp án dự kiến: {ans}"
            )
        parts.append("Tiểu mục nhiệm vụ:\n" + "\n".join(task_lines))

        mis = enrichment.misconception
        parts.append(
            f"Phản ví dụ ({mis.title}): {mis.misconception_summary}\n"
            f"```python\n{mis.buggy_code}\n```\n"
            f"Bảng chạy tay:\n{mis.trace_table_markdown}\n"
            f"Cách sửa: {mis.fix_explanation}"
        )

        diff = enrichment.differentiation
        parts.append(
            "Điều chỉnh phân hóa tại lớp:\n"
            f"- Nhóm Cơ bản (hay vướng: {diff.basic_struggle}): {diff.basic_hint}\n"
            f"- Nhóm Nâng cao (xong sớm): {diff.advanced_fast_finisher_prompt}"
        )

        checks = "\n".join(
            f"- Câu {idx}: {item.question} → Đáp án: {item.expected_answer}"
            for idx, item in enumerate(enrichment.exit_checks, start=1)
        )
        parts.append(
            f"Kiến thức trọng tâm ghi bảng: {enrichment.board_summary}\n"
            f"Kiểm tra nhanh (Exit Check):\n{checks}"
        )
        return "\n\n".join(parts)

    def enrich_activities(
        self,
        activities: list[Activity5512],
        enrichment: LessonEnrichment | None,
        *,
        emphasis: str = "",
        worksheets: Sequence[WorksheetItem] = (),
    ) -> list[Activity5512]:
        """Enrich Activity 2 (Knowledge Formation) and Activity 3 (Practice) non-destructively."""
        if enrichment is None:
            return activities
        return [
            self.enrich_activity(act, enrichment, emphasis=emphasis, worksheets=worksheets)
            for act in activities
        ]

    def enrich_activity(
        self,
        activity: Activity5512,
        enrichment: LessonEnrichment | None,
        *,
        emphasis: str = "",
        worksheets: Sequence[WorksheetItem] = (),
    ) -> Activity5512:
        """Return an enriched copy of activity preserving name, duration_minutes, and citations."""
        if enrichment is None:
            return activity
        name = activity.activity_name.strip().lower()
        if name.startswith("hình thành kiến thức"):
            return self._enrich_knowledge_activity(activity, enrichment, emphasis=emphasis)
        if name.startswith("luyện tập"):
            return self._enrich_practice_activity(activity, enrichment, worksheets=worksheets)
        return activity

    def _enrich_knowledge_activity(
        self,
        activity: Activity5512,
        enrichment: LessonEnrichment,
        *,
        emphasis: str,
    ) -> Activity5512:
        mis = enrichment.misconception
        diff = enrichment.differentiation

        # 1. Content: SGK base + visual table + sub-tasks + counter-example
        content_sections: list[str] = []
        if activity.content.strip():
            content_sections.append(activity.content.strip())
        if enrichment.visual_table_markdown:
            content_sections.append(
                "Ngữ liệu bảng SGK:\n" + enrichment.visual_table_markdown.strip()
            )
        for sub in enrichment.sub_tasks:
            q_lines = "\n".join(f"- Câu hỏi: {q}" for q in sub.discussion_questions)
            fig_lines = "\n".join(
                f":::figure {img_path} | {sub.task_code} – {sub.title}"
                for img_path in sub.all_image_paths
            )
            block = f"{sub.task_code}. {sub.title} ({sub.sgk_section}):\n{q_lines}"
            if fig_lines:
                block = f"{block}\n{fig_lines}"
            content_sections.append(block)
        content_sections.append(
            f"Tình huống ngộ nhận & Phản ví dụ – {mis.title}:\n"
            f"{mis.misconception_summary}\n"
            f"```python\n{mis.buggy_code}\n```\n"
            f"Bảng chạy tay 3 bước phát hiện lỗi:\n{mis.trace_table_markdown}"
        )

        # 2. Expected product: sub-task answers + counter-example fix + visual table
        product_sections: list[str] = []
        for sub in enrichment.sub_tasks:
            ans_lines = "\n".join(f"- {a}" for a in sub.expected_answers)
            product_sections.append(f"Đáp án {sub.task_code}:\n{ans_lines}")
        product_sections.append(f"Khắc phục phản ví dụ: {mis.fix_explanation}")
        if enrichment.visual_table_markdown:
            product_sections.append(enrichment.visual_table_markdown.strip())

        # 3. Step 1 (Transfer)
        transfer_lines = [
            "GV giao lần lượt các nhiệm vụ theo mục SGK"
            + (f" ({emphasis}):" if emphasis else ":")
        ]
        for sub in enrichment.sub_tasks:
            qs = "; ".join(sub.discussion_questions)
            transfer_lines.append(f"- {sub.task_code} ({sub.title}): {qs}")
            for img_path in sub.all_image_paths:
                transfer_lines.append(f":::figure {img_path} | {sub.task_code} – {sub.title}")
        if enrichment.visual_table_markdown:
            transfer_lines.append("Quan sát bảng ngữ liệu:\n" + enrichment.visual_table_markdown)
        transfer_lines.append(
            f"Thử thách phản ví dụ ({mis.title}):\n```python\n{mis.buggy_code}\n```"
        )

        # 4. Step 2 (Execute + Classroom Differentiation)
        step2 = (
            "HS thảo luận nhóm đôi hoàn thành Nhiệm vụ 2.1, 2.2 và lập bảng chạy tay 3 bước cho phản ví dụ:\n"
            f"{mis.trace_table_markdown}\n"
            "Điều chỉnh phân hóa tại lớp của GV:\n"
            f"- Nhóm Cơ bản ({diff.basic_struggle}): {diff.basic_hint}\n"
            f"- Nhóm Nâng cao (hoàn thành sớm): {diff.advanced_fast_finisher_prompt}"
        )

        # 5. Step 3 (Report)
        step3 = (
            "Đại diện HS trình bày kết quả từng nhiệm vụ và chỉ ra nguyên nhân lỗi trong phản ví dụ; "
            "các nhóm khác nhận xét, đối chiếu với đáp án dự kiến và bảng chạy tay."
        )

        # 6. Step 4 (Board Summary Box + 2 Exit Checks)
        exit_lines = "\n".join(
            f"Câu {idx}: {item.question}\n  → Đáp án dự kiến: {item.expected_answer}"
            for idx, item in enumerate(enrichment.exit_checks, start=1)
        )
        step4 = (
            ":::board\n"
            "Kiến thức trọng tâm ghi bảng:\n"
            f"{enrichment.board_summary}\n"
            ":::\n"
            "Kiểm tra nhanh (Exit Check) trước khi phát 3 Phiếu học tập:\n"
            f"{exit_lines}"
        )

        return activity.model_copy(
            update={
                "content": "\n\n".join(content_sections),
                "expected_product": "\n\n".join(product_sections),
                "step1_transfer": "\n".join(transfer_lines),
                "step2_execute": step2,
                "step3_report": step3,
                "step4_conclude": step4,
            }
        )

    def _enrich_practice_activity(
        self,
        activity: Activity5512,
        enrichment: LessonEnrichment,
        *,
        worksheets: Sequence[WorksheetItem] = (),
    ) -> Activity5512:
        diff = enrichment.differentiation
        updates: dict[str, str] = {}
        if worksheets:
            ws_lines = [
                "HS thực hành phân hóa theo 3 Phiếu học tập ở Phụ lục (đối chiếu ngữ liệu SGK/SBT):"
            ]
            for idx, ws in enumerate(worksheets, start=1):
                first_line = (ws.prompt_text or "").strip().splitlines()[0] if ws.prompt_text else ""
                bloom = f" ({ws.bloom_level})" if ws.bloom_level else ""
                ws_lines.append(f"- Phiếu học tập số {idx} – Nhóm {ws.tier}{bloom}: {first_line}")
            updates["content"] = "\n".join(ws_lines)
            updates["step1_transfer"] = (
                "GV phát 3 Phiếu học tập phân hóa theo nhóm năng lực (Cơ bản – Đạt chuẩn – Nâng cao), "
                "nêu rõ yêu cầu đầu vào/đầu ra và tiêu chí kiểm thử trên Python IDLE."
            )

        updates["step2_execute"] = (
            f"{activity.step2_execute.strip()}\n"
            "Kịch bản hỗ trợ phân hóa tại lớp:\n"
            f"- Nhóm Cơ bản ({diff.basic_struggle}): {diff.basic_hint}\n"
            f"- Nhóm Nâng cao (hoàn thành sớm): {diff.advanced_fast_finisher_prompt}"
        ).strip()
        return activity.model_copy(update=updates)

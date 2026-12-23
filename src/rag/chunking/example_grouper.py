"""Structure-aware atomic grouping for textbook examples and activities.

Keeps [Example/Activity prompt] + [Python code / Markdown table] + [Explanation]
together as a single semantic unit while preserving surrounding theory chunks.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from src.rag.models import ContentType


class MarkdownBlockLike(Protocol):
    """Minimal read-only structural contract for parsed Markdown blocks."""

    block_type: str
    content: str


@dataclass(frozen=True)
class GroupedBlockUnit:
    """One atomic semantic unit produced by structure-aware block grouping."""

    content: str
    loai_noi_dung: ContentType


_INLINE_PROMPT_HEADING_RE = re.compile(
    r"^\s*(?:\*{0,2}\s*)?(?:ví\s+dụ(?:\s+\d+)?|nhiệm\s+vụ(?:\s+\d+)?)\b",
    re.IGNORECASE,
)

_EXERCISE_SECTION_HEADING_RE = re.compile(
    r"^\s*(?:luyện\s+tập|vận\s+dụng|thực\s+hành|bài\s+tập|câu\s+hỏi)\b",
    re.IGNORECASE,
)

_EXAMPLE_START_RE = re.compile(
    r"^\s*(?:\*{0,2}\s*)?"
    r"(?:ví\s+dụ(?:\s+\d+)?|quan\s+sát\s+(?:các\s+)?(?:ví\s+dụ|lệnh|chương\s+trình)|"
    r"xét\s+(?:ví\s+dụ|chương\s+trình)|chạy\s+thử\s+chương\s+trình)"
    r"(?:\s*[:.\-\)])?",
    re.IGNORECASE,
)

_EXERCISE_START_RE = re.compile(
    r"^\s*(?:\*{0,2}\s*)?"
    r"(?:nhiệm\s+vụ(?:\s+\d+)?|bài\s+tập(?:\s+\d+)?|luyện\s+tập|vận\s+dụng|câu\s+\d+)"
    r"(?:\s*[:.\-\)])?",
    re.IGNORECASE,
)

_ACTIVITY_START_RE = re.compile(
    r"^\s*(?:\*{0,2}\s*)?(?:hoạt\s+động(?:\s+\d+)?|hđ\s*\d+)(?:\s*[:.\-\)])?",
    re.IGNORECASE,
)

_EXPLANATION_CONTINUATION_RE = re.compile(
    r"^\s*(?:\*{0,2}\s*)?"
    r"(?:giải\s+thích|nhận\s+xét|kết\s+quả|hướng\s+dẫn|chú\s+ý|"
    r"tên\s+hàm|tham\s+số|giá\s+trị\s+trả\s+lại|trong\s+đó|ở\s+trên|"
    r"khi\s+thực\s+hiện\s+lệnh\s+này|số\s+)",
    re.IGNORECASE,
)

_THEORY_BOX_START_RE = re.compile(
    r"^\s*(?:[•▪➢]\s+|cú\s+pháp\b|câu\s+lệnh\b|tổng\s+quát\b|như\s+vậy\b)",
    re.IGNORECASE,
)

_SYNTAX_PLACEHOLDER_RE = re.compile(r"<[^>\n]{2,40}>")


def is_inline_prompt_heading(heading_text: str) -> bool:
    """Return True when a Markdown heading is actually an inline Example/Task prompt."""
    return bool(_INLINE_PROMPT_HEADING_RE.match(heading_text))


def classify_section_heading(
    heading_text: str,
    fallback_fn: Callable[[str], ContentType],
) -> ContentType:
    """Classify a true section heading without treating discovery 'Hoạt động' as exercises."""
    lower = heading_text.lower()
    if any(kw in lower for kw in ("yêu cầu cần đạt", "sau bài này", "sau bài học này", "mục tiêu")):
        return "yccd"
    if _EXERCISE_SECTION_HEADING_RE.match(heading_text):
        return "bai_tap"
    if _EXAMPLE_START_RE.match(heading_text):
        return "vi_du"
    if _ACTIVITY_START_RE.match(heading_text):
        return "ly_thuyet"
    result = fallback_fn(heading_text)
    return "ly_thuyet" if result == "bai_tap" and "hoạt động" in lower else result


def _is_runnable_code_block(block: MarkdownBlockLike) -> bool:
    if block.block_type != "code":
        return False
    lower = block.content.lower()
    if not (lower.startswith("```python") or lower.startswith("```pycon") or ">>>" in block.content):
        return False
    return not bool(_SYNTAX_PLACEHOLDER_RE.search(block.content))


class StructureAwareBlockGrouper:
    """Groups contiguous example/activity text, code/tables, and explanations atomically."""

    def __init__(
        self,
        *,
        max_chunk_size: int = 500,
        max_grouped_chunk_size: int = 1600,
    ) -> None:
        self.max_chunk_size = max_chunk_size
        self.max_grouped_chunk_size = max(max_grouped_chunk_size, max_chunk_size)

    def group_section_blocks(
        self,
        blocks: Sequence[MarkdownBlockLike],
        *,
        section_content_type: ContentType | None,
        classify_fn: Callable[[str], ContentType],
    ) -> list[GroupedBlockUnit]:
        """Group non-heading blocks within a single section into atomic units."""
        units: list[GroupedBlockUnit] = []
        buffer: list[str] = []
        buffer_len = 0
        buffer_type: ContentType | None = None
        has_structured_block = False
        post_structured_blocks = 0

        def flush() -> None:
            nonlocal buffer, buffer_len, buffer_type, has_structured_block, post_structured_blocks
            if not buffer:
                return
            units.append(
                GroupedBlockUnit(
                    content="\n\n".join(buffer),
                    loai_noi_dung=buffer_type or section_content_type or "ly_thuyet",
                )
            )
            buffer = []
            buffer_len = 0
            buffer_type = None
            has_structured_block = False
            post_structured_blocks = 0

        for block in blocks:
            text = block.content
            block_len = len(text)
            is_structured = block.block_type in ("code", "table")

            is_example_start = not is_structured and bool(_EXAMPLE_START_RE.match(text))
            is_exercise_start = not is_structured and bool(_EXERCISE_START_RE.match(text))
            is_activity_start = not is_structured and bool(_ACTIVITY_START_RE.match(text))
            starts_new_unit = is_example_start or is_exercise_start or is_activity_start

            # Never merge two distinct examples/activities/exercises together.
            if starts_new_unit and buffer:
                flush()

            if is_structured:
                if buffer and (buffer_len + block_len + 2) > self.max_grouped_chunk_size:
                    flush()
                buffer.append(text)
                buffer_len += block_len + (2 if len(buffer) > 1 else 0)
                if buffer_type is None:
                    buffer_type = (
                        "bai_tap"
                        if section_content_type == "bai_tap"
                        else ("vi_du" if _is_runnable_code_block(block) else (section_content_type or "ly_thuyet"))
                    )
                elif (
                    buffer_type == "ly_thuyet"
                    and _is_runnable_code_block(block)
                    and len(buffer) == 2
                    and bool(_ACTIVITY_START_RE.match(buffer[0]))
                ):
                    buffer_type = "vi_du"
                has_structured_block = True
                continue

            # Regular text block after a code/table block:
            # Separate trailing theory summary boxes from a completed example unit.
            if has_structured_block and post_structured_blocks >= 1:
                is_continuation = bool(_EXPLANATION_CONTINUATION_RE.match(text)) and len(text) <= 220
                starts_theory_box = bool(_THEORY_BOX_START_RE.match(text)) or (
                    buffer_type == "vi_du" and not is_continuation and len(text) >= 160
                )
                if starts_theory_box:
                    flush()

            size_limit = (
                self.max_grouped_chunk_size if has_structured_block else self.max_chunk_size
            )
            if buffer and (buffer_len + block_len + 2) > size_limit:
                flush()

            if not buffer:
                buffer_type = self._anchor_unit_type(
                    text,
                    section_content_type=section_content_type,
                    is_example_start=is_example_start,
                    is_exercise_start=is_exercise_start,
                    is_activity_start=is_activity_start,
                    classify_fn=classify_fn,
                )

            buffer.append(text)
            buffer_len += block_len + (2 if len(buffer) > 1 else 0)
            if has_structured_block:
                post_structured_blocks += 1

        flush()
        return units

    @staticmethod
    def _anchor_unit_type(
        lead_text: str,
        *,
        section_content_type: ContentType | None,
        is_example_start: bool,
        is_exercise_start: bool,
        is_activity_start: bool,
        classify_fn: Callable[[str], ContentType],
    ) -> ContentType:
        """Anchor the unit's ContentType from its lead-in without prose keyword hijacking."""
        if section_content_type == "yccd":
            return "yccd"
        if section_content_type == "bai_tap" or is_exercise_start:
            return "bai_tap"
        if is_example_start:
            return "vi_du"
        if is_activity_start:
            return "ly_thuyet"
        classified = classify_fn(lead_text)
        if classified == "yccd":
            return "yccd"
        return section_content_type or "ly_thuyet"

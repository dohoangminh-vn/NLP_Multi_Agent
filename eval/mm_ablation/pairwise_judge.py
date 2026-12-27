"""Rubric-decomposed pairwise judge with balanced A-B position calibration."""

from __future__ import annotations

import csv
import json
import random
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from src.schemas import LessonPlan5512, LessonRequest
from src.utils.llm import LLMClient, extract_json

from eval.mm_ablation.variants import VariantRunOutput

RUBRIC_AXES: tuple[str, ...] = (
    "visual_grounding",
    "misconception_handling",
    "differentiation_script",
    "time_feasibility",
)

RUBRIC_DESCRIPTIONS: dict[str, str] = {
    "visual_grounding": (
        "Trực quan & bám sát học liệu gốc SGK (1-5): nhúng hình ảnh/sơ đồ khối, "
        "bảng Markdown gốc và trích dẫn chính xác SGK."
    ),
    "misconception_handling": (
        "Xử lý ngộ nhận & phản ví dụ (1-5): có tình huống dễ sai khi lập trình "
        "(lỗi biên, lặp vô hạn...) kèm bảng chạy tay/giải thích để HS tự phát hiện."
    ),
    "differentiation_script": (
        "Kịch bản điều chỉnh phân hóa tại lớp (1-5): nêu rõ hành động hỗ trợ "
        "nhóm Cơ bản và thử thách mở rộng cho nhóm Nâng cao."
    ),
    "time_feasibility": (
        "Tính khả thi thời gian & trọng tâm ghi bảng (1-5): vừa vặn quỹ thời gian "
        "45/90 phút, có hộp kiến thức trọng tâm + Exit Check; PHẠT NẶNG nếu viết "
        "dài lan man vượt quá thời lượng tiết học."
    ),
}

_VARIANT_LEAK_RE = re.compile(r"\bV[012]\b")

_JUDGE_SYSTEM_PROMPT = """Bạn là chuyên gia thẩm định giáo án Tin học 10 THPT chuẩn Công văn 5512.
Bạn phải đánh giá hai phương án giáo án ẩn danh (Phương án A và Phương án B) cho cùng một bài học.
KHÔNG thiên vị độ dài hay vị trí xuất hiện (A hay B). Nếu một giáo án viết dài lan man vượt quá quỹ thời gian 45/90 phút, hãy chấm điểm `time_feasibility` thật thấp.

Chấm tách rời 4 trục sau trên thang điểm số nguyên hoặc nửa điểm từ 1.0 đến 5.0:
1. `visual_grounding`: Trực quan & bám sát học liệu gốc SGK (hình ảnh, bảng biểu, trích dẫn nguyên văn).
2. `misconception_handling`: Xử lý ngộ nhận & phản ví dụ (tình huống code dễ sai + chạy tay/phát hiện lỗi).
3. `differentiation_script`: Kịch bản điều chỉnh phân hóa tại lớp (rõ hành động GV cho Cơ bản / Nâng cao).
4. `time_feasibility`: Tính khả thi thời gian 45/90 phút & trọng tâm ghi bảng (phạt nặng nếu lan man quá giờ).

Chỉ trả về JSON hợp lệ đúng cấu trúc sau (không thêm chữ ngoài JSON):
{
  "scores_a": {
    "visual_grounding": 1.0,
    "misconception_handling": 1.0,
    "differentiation_script": 1.0,
    "time_feasibility": 1.0
  },
  "scores_b": {
    "visual_grounding": 1.0,
    "misconception_handling": 1.0,
    "differentiation_script": 1.0,
    "time_feasibility": 1.0
  },
  "rationales": {
    "visual_grounding": "lý do ngắn gọn",
    "misconception_handling": "lý do ngắn gọn",
    "differentiation_script": "lý do ngắn gọn",
    "time_feasibility": "lý do ngắn gọn"
  },
  "winner": "A"
}
Trong đó `"winner"` chỉ nhận một trong ba giá trị: `"A"`, `"B"`, hoặc `"tie"`.
"""


@dataclass(frozen=True)
class SinglePassJudgment:
    """Result of one directed (A vs B) comparison pass."""

    pass_direction: Literal["forward", "reversed"]
    scores_a: dict[str, float]
    scores_b: dict[str, float]
    rationales: dict[str, str]
    winner_label: Literal["A", "B", "tie"]
    raw_response: str


@dataclass(frozen=True)
class PairwiseComparisonResult:
    """Position-calibrated pairwise comparison between variant X and variant Y."""

    bai_so: int
    target_minutes: int
    variant_x: str
    variant_y: str
    forward_pass: SinglePassJudgment
    reversed_pass: SinglePassJudgment
    calibrated_scores_x: dict[str, float]
    calibrated_scores_y: dict[str, float]
    mean_score_x: float
    mean_score_y: float
    calibrated_winner: Literal["X", "Y", "tie"]
    winning_variant: str
    position_flip: bool
    word_count_x: int
    word_count_y: int
    word_count_ratio: float
    time_feasibility_x: float
    time_feasibility_y: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize comparison result to a JSON-compatible dict."""
        return {
            "bai_so": self.bai_so,
            "target_minutes": self.target_minutes,
            "variant_x": self.variant_x,
            "variant_y": self.variant_y,
            "calibrated_winner": self.calibrated_winner,
            "winning_variant": self.winning_variant,
            "position_flip": self.position_flip,
            "mean_score_x": round(self.mean_score_x, 3),
            "mean_score_y": round(self.mean_score_y, 3),
            "calibrated_scores_x": {
                k: round(v, 3) for k, v in self.calibrated_scores_x.items()
            },
            "calibrated_scores_y": {
                k: round(v, 3) for k, v in self.calibrated_scores_y.items()
            },
            "word_count_x": self.word_count_x,
            "word_count_y": self.word_count_y,
            "word_count_ratio": round(self.word_count_ratio, 3),
            "time_feasibility_x": round(self.time_feasibility_x, 3),
            "time_feasibility_y": round(self.time_feasibility_y, 3),
            "forward_winner_label": self.forward_pass.winner_label,
            "reversed_winner_label": self.reversed_pass.winner_label,
        }


@dataclass(frozen=True)
class PairwiseAggregateReport:
    """Aggregate statistics across multiple position-calibrated pairwise comparisons."""

    variant_x: str
    variant_y: str
    total_pairs: int
    wins_x: int
    wins_y: int
    ties: int
    win_rate_x: float
    win_rate_y: float
    tie_rate: float
    position_flip_count: int
    position_flip_rate: float
    mean_axis_scores_x: dict[str, float]
    mean_axis_scores_y: dict[str, float]
    mean_word_count_x: float
    mean_word_count_y: float
    mean_word_count_ratio: float
    mean_time_feasibility_x: float
    mean_time_feasibility_y: float
    comparisons: tuple[PairwiseComparisonResult, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize aggregate report to a JSON-compatible dict."""
        return {
            "variant_x": self.variant_x,
            "variant_y": self.variant_y,
            "total_pairs": self.total_pairs,
            "wins_x": self.wins_x,
            "wins_y": self.wins_y,
            "ties": self.ties,
            "win_rate_x": round(self.win_rate_x, 4),
            "win_rate_y": round(self.win_rate_y, 4),
            "tie_rate": round(self.tie_rate, 4),
            "position_flip_count": self.position_flip_count,
            "position_flip_rate": round(self.position_flip_rate, 4),
            "mean_axis_scores_x": {
                k: round(v, 3) for k, v in self.mean_axis_scores_x.items()
            },
            "mean_axis_scores_y": {
                k: round(v, 3) for k, v in self.mean_axis_scores_y.items()
            },
            "mean_word_count_x": round(self.mean_word_count_x, 1),
            "mean_word_count_y": round(self.mean_word_count_y, 1),
            "mean_word_count_ratio": round(self.mean_word_count_ratio, 3),
            "mean_time_feasibility_x": round(self.mean_time_feasibility_x, 3),
            "mean_time_feasibility_y": round(self.mean_time_feasibility_y, 3),
            "comparisons": [item.to_dict() for item in self.comparisons],
        }


@dataclass(frozen=True)
class BlindPackManifest:
    """Paths generated for blind human teacher evaluation."""

    output_dir: Path
    answer_key_path: Path
    rubric_csv_path: Path
    markdown_files: tuple[Path, ...]
    seed: int


class LessonPlanJudgeRenderer:
    """Render LessonPlan5512 into blind, normalized text for judging."""

    def render(self, request: LessonRequest, plan: LessonPlan5512) -> str:
        """Render plan content while stripping any variant identifier leaks."""
        lines: list[str] = [
            f"### Bài {request.target_bai}: {request.topic_name or f'Bài {request.target_bai}'}",
            f"- Quỹ thời gian mục tiêu: {request.target_minutes} phút ({request.scope_mode})",
            f"- Mục tiêu kiến thức: {plan.knowledge_goals}",
            f"- Năng lực chung: {plan.general_competencies}",
            f"- Năng lực Tin học: {plan.cs_competencies}",
            f"- Phẩm chất: {plan.qualities}",
            f"- Thiết bị dạy học: {plan.teaching_materials}",
            "",
            "#### Tiến trình hoạt động:",
        ]

        for idx, act in enumerate(plan.activities, start=1):
            lines.append(
                f"##### {idx}. {act.activity_name} ({act.duration_minutes} phút)"
            )
            if act.goal:
                lines.append(f"- Mục tiêu: {act.goal}")
            if act.content:
                lines.append(f"- Nội dung: {act.content}")
            if act.expected_product:
                lines.append(f"- Sản phẩm dự kiến: {act.expected_product}")
            if act.step1_transfer:
                lines.append(f"- Bước 1 (Chuyển giao): {act.step1_transfer}")
            if act.step2_execute:
                lines.append(f"- Bước 2 (Thực hiện): {act.step2_execute}")
            if act.step3_report:
                lines.append(f"- Bước 3 (Báo cáo, thảo luận): {act.step3_report}")
            if act.step4_conclude:
                lines.append(f"- Bước 4 (Kết luận, nhận định): {act.step4_conclude}")
            if act.citations:
                cite_strs = []
                for cite in act.citations:
                    fig_info = (
                        f" | Hình: {cite.figure_caption or cite.image_path}"
                        if cite.image_path
                        else ""
                    )
                    cite_strs.append(
                        f"[{cite.doc_name}, Bài {cite.bai_so}, tr.{cite.page_number}{fig_info}]"
                    )
                lines.append(f"- Trích dẫn học liệu: {'; '.join(cite_strs)}")
            lines.append("")

        if plan.worksheets:
            lines.append("#### Phiếu học tập phân hóa:")
            for ws in plan.worksheets:
                lines.append(
                    f"- [{ws.tier} | {ws.bloom_level}]: {ws.prompt_text}"
                )

        rendered = "\n".join(lines)
        return _VARIANT_LEAK_RE.sub("[ẩn]", rendered)

    @staticmethod
    def count_words(text: str) -> int:
        """Count whitespace-separated tokens for length-bias telemetry."""
        return len(text.split())


def _clamp_score(raw: Any, default: float = 3.0) -> float:
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return default
    return max(1.0, min(5.0, val))


def _infer_winner_from_scores(
    scores_a: dict[str, float],
    scores_b: dict[str, float],
    eps: float = 1e-6,
) -> Literal["A", "B", "tie"]:
    mean_a = sum(scores_a.values()) / len(RUBRIC_AXES)
    mean_b = sum(scores_b.values()) / len(RUBRIC_AXES)
    if mean_a - mean_b > eps:
        return "A"
    if mean_b - mean_a > eps:
        return "B"
    return "tie"


def _parse_single_pass_response(
    raw_text: str,
    direction: Literal["forward", "reversed"],
) -> SinglePassJudgment:
    parsed = extract_json(raw_text) or {}
    raw_a = parsed.get("scores_a") if isinstance(parsed.get("scores_a"), dict) else {}
    raw_b = parsed.get("scores_b") if isinstance(parsed.get("scores_b"), dict) else {}
    raw_rat = (
        parsed.get("rationales") if isinstance(parsed.get("rationales"), dict) else {}
    )

    scores_a = {axis: _clamp_score(raw_a.get(axis)) for axis in RUBRIC_AXES}
    scores_b = {axis: _clamp_score(raw_b.get(axis)) for axis in RUBRIC_AXES}
    rationales = {axis: str(raw_rat.get(axis, "")).strip() for axis in RUBRIC_AXES}

    raw_winner = str(parsed.get("winner", "")).strip()
    if raw_winner in ("A", "B"):
        winner_label: Literal["A", "B", "tie"] = raw_winner  # type: ignore[assignment]
    elif raw_winner.lower() == "tie":
        winner_label = "tie"
    else:
        winner_label = _infer_winner_from_scores(scores_a, scores_b)

    return SinglePassJudgment(
        pass_direction=direction,
        scores_a=scores_a,
        scores_b=scores_b,
        rationales=rationales,
        winner_label=winner_label,
        raw_response=raw_text,
    )


def _map_label_to_xy(
    label: Literal["A", "B", "tie"],
    direction: Literal["forward", "reversed"],
) -> Literal["X", "Y", "tie"]:
    if label == "tie":
        return "tie"
    if direction == "forward":
        return "X" if label == "A" else "Y"
    return "Y" if label == "A" else "X"


class BalancedPairwiseJudge:
    """Pairwise rubric judge enforcing 2-pass A-B position swap calibration."""

    def __init__(
        self,
        llm: LLMClient,
        renderer: LessonPlanJudgeRenderer | None = None,
    ) -> None:
        self._llm = llm
        self._renderer = renderer or LessonPlanJudgeRenderer()

    def _evaluate_single_pass(
        self,
        *,
        request: LessonRequest,
        plan_a_text: str,
        plan_b_text: str,
        direction: Literal["forward", "reversed"],
    ) -> SinglePassJudgment:
        user_prompt = (
            f"Bài {request.target_bai} ({request.topic_name or f'Bài {request.target_bai}'}) "
            f"— Thời lượng quy định: {request.target_minutes} phút.\n\n"
            f"================ PHƯƠNG ÁN A ================\n{plan_a_text}\n\n"
            f"================ PHƯƠNG ÁN B ================\n{plan_b_text}\n\n"
            "Hãy chấm điểm 4 trục (1.0 - 5.0) cho Phương án A và Phương án B, "
            "đặt trọng tâm vào tính khả thi trong đúng quỹ thời gian và trả về JSON."
        )
        response = self._llm.complete(_JUDGE_SYSTEM_PROMPT, user_prompt)
        return _parse_single_pass_response(response.text, direction)

    def compare(
        self,
        output_x: VariantRunOutput,
        output_y: VariantRunOutput,
    ) -> PairwiseComparisonResult:
        """Compare X and Y with mandatory (A=X, B=Y) and (A=Y, B=X) passes."""
        text_x = self._renderer.render(output_x.request, output_x.plan)
        text_y = self._renderer.render(output_y.request, output_y.plan)

        word_count_x = self._renderer.count_words(text_x)
        word_count_y = self._renderer.count_words(text_y)
        word_count_ratio = word_count_y / max(1, word_count_x)

        forward = self._evaluate_single_pass(
            request=output_x.request,
            plan_a_text=text_x,
            plan_b_text=text_y,
            direction="forward",
        )
        reversed_pass = self._evaluate_single_pass(
            request=output_x.request,
            plan_a_text=text_y,
            plan_b_text=text_x,
            direction="reversed",
        )

        calibrated_scores_x = {
            axis: (forward.scores_a[axis] + reversed_pass.scores_b[axis]) / 2.0
            for axis in RUBRIC_AXES
        }
        calibrated_scores_y = {
            axis: (forward.scores_b[axis] + reversed_pass.scores_a[axis]) / 2.0
            for axis in RUBRIC_AXES
        }

        mean_score_x = sum(calibrated_scores_x.values()) / len(RUBRIC_AXES)
        mean_score_y = sum(calibrated_scores_y.values()) / len(RUBRIC_AXES)

        winner_fwd_xy = _map_label_to_xy(forward.winner_label, "forward")
        winner_rev_xy = _map_label_to_xy(reversed_pass.winner_label, "reversed")

        if winner_fwd_xy == winner_rev_xy:
            calibrated_winner: Literal["X", "Y", "tie"] = winner_fwd_xy
            position_flip = False
        else:
            calibrated_winner = "tie"
            position_flip = True

        if calibrated_winner == "X":
            winning_variant = output_x.variant_id
        elif calibrated_winner == "Y":
            winning_variant = output_y.variant_id
        else:
            winning_variant = "tie"

        return PairwiseComparisonResult(
            bai_so=output_x.request.target_bai,
            target_minutes=output_x.request.target_minutes,
            variant_x=output_x.variant_id,
            variant_y=output_y.variant_id,
            forward_pass=forward,
            reversed_pass=reversed_pass,
            calibrated_scores_x=calibrated_scores_x,
            calibrated_scores_y=calibrated_scores_y,
            mean_score_x=mean_score_x,
            mean_score_y=mean_score_y,
            calibrated_winner=calibrated_winner,
            winning_variant=winning_variant,
            position_flip=position_flip,
            word_count_x=word_count_x,
            word_count_y=word_count_y,
            word_count_ratio=word_count_ratio,
            time_feasibility_x=calibrated_scores_x["time_feasibility"],
            time_feasibility_y=calibrated_scores_y["time_feasibility"],
        )

    def compare_many(
        self,
        pairs: Sequence[tuple[VariantRunOutput, VariantRunOutput]],
    ) -> PairwiseAggregateReport:
        """Compare a sequence of (X, Y) pairs and compute aggregate metrics."""
        if not pairs:
            raise ValueError("pairs must not be empty")

        results = tuple(self.compare(out_x, out_y) for out_x, out_y in pairs)
        n = len(results)
        wins_x = sum(1 for r in results if r.calibrated_winner == "X")
        wins_y = sum(1 for r in results if r.calibrated_winner == "Y")
        ties = sum(1 for r in results if r.calibrated_winner == "tie")
        flip_count = sum(1 for r in results if r.position_flip)

        mean_axis_x = {
            axis: sum(r.calibrated_scores_x[axis] for r in results) / n
            for axis in RUBRIC_AXES
        }
        mean_axis_y = {
            axis: sum(r.calibrated_scores_y[axis] for r in results) / n
            for axis in RUBRIC_AXES
        }

        return PairwiseAggregateReport(
            variant_x=results[0].variant_x,
            variant_y=results[0].variant_y,
            total_pairs=n,
            wins_x=wins_x,
            wins_y=wins_y,
            ties=ties,
            win_rate_x=wins_x / n,
            win_rate_y=wins_y / n,
            tie_rate=ties / n,
            position_flip_count=flip_count,
            position_flip_rate=flip_count / n,
            mean_axis_scores_x=mean_axis_x,
            mean_axis_scores_y=mean_axis_y,
            mean_word_count_x=sum(r.word_count_x for r in results) / n,
            mean_word_count_y=sum(r.word_count_y for r in results) / n,
            mean_word_count_ratio=sum(r.word_count_ratio for r in results) / n,
            mean_time_feasibility_x=mean_axis_x["time_feasibility"],
            mean_time_feasibility_y=mean_axis_y["time_feasibility"],
            comparisons=results,
        )


def export_blind_ab_pack(
    pairs: Sequence[tuple[VariantRunOutput, VariantRunOutput]],
    output_dir: Path,
    *,
    seed: int = 42,
    renderer: LessonPlanJudgeRenderer | None = None,
) -> BlindPackManifest:
    """Export randomized blind A/B Markdown files, 4-axis CSV rubric, and answer key."""
    if not pairs:
        raise ValueError("pairs must not be empty")

    output_dir.mkdir(parents=True, exist_ok=True)
    plan_renderer = renderer or LessonPlanJudgeRenderer()
    rng = random.Random(seed)

    markdown_files: list[Path] = []
    key_entries: list[dict[str, Any]] = []

    for idx, (out_x, out_y) in enumerate(pairs, start=1):
        bai_so = out_x.request.target_bai
        pair_id = f"pair_{idx:02d}_bai{bai_so:02d}"
        swap = rng.choice((False, True))

        if not swap:
            out_a, out_b = out_x, out_y
        else:
            out_a, out_b = out_y, out_x

        text_a = plan_renderer.render(out_a.request, out_a.plan)
        text_b = plan_renderer.render(out_b.request, out_b.plan)

        md_path = output_dir / f"{pair_id}.md"
        md_content = (
            f"# Phiếu đánh giá mù — {pair_id} (Bài {bai_so}, {out_a.request.target_minutes} phút)\n\n"
            "## Hướng dẫn chấm 4 trục (thang 1–5)\n"
            + "\n".join(f"- **{axis}**: {RUBRIC_DESCRIPTIONS[axis]}" for axis in RUBRIC_AXES)
            + "\n\n---\n\n"
            f"## Phương án A\n\n{text_a}\n\n---\n\n"
            f"## Phương án B\n\n{text_b}\n"
        )
        md_path.write_text(md_content, encoding="utf-8")
        markdown_files.append(md_path)

        key_entries.append(
            {
                "pair_id": pair_id,
                "bai_so": bai_so,
                "target_minutes": out_a.request.target_minutes,
                "A": out_a.variant_id,
                "B": out_b.variant_id,
                "word_count_A": plan_renderer.count_words(text_a),
                "word_count_B": plan_renderer.count_words(text_b),
                "markdown_file": md_path.name,
            }
        )

    csv_path = output_dir / "blind_rubric_sheet.csv"
    fieldnames = [
        "pair_id",
        "bai_so",
        "target_minutes",
        "A_visual_grounding",
        "B_visual_grounding",
        "A_misconception_handling",
        "B_misconception_handling",
        "A_differentiation_script",
        "B_differentiation_script",
        "A_time_feasibility",
        "B_time_feasibility",
        "preferred_overall",
        "notes",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for entry in key_entries:
            writer.writerow(
                {
                    "pair_id": entry["pair_id"],
                    "bai_so": entry["bai_so"],
                    "target_minutes": entry["target_minutes"],
                    "A_visual_grounding": "",
                    "B_visual_grounding": "",
                    "A_misconception_handling": "",
                    "B_misconception_handling": "",
                    "A_differentiation_script": "",
                    "B_differentiation_script": "",
                    "A_time_feasibility": "",
                    "B_time_feasibility": "",
                    "preferred_overall": "",
                    "notes": "",
                }
            )

    key_path = output_dir / "answer_key.json"
    key_payload = {
        "seed": seed,
        "rubric_axes": list(RUBRIC_AXES),
        "pairs": key_entries,
    }
    key_path.write_text(
        json.dumps(key_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return BlindPackManifest(
        output_dir=output_dir,
        answer_key_path=key_path,
        rubric_csv_path=csv_path,
        markdown_files=tuple(markdown_files),
        seed=seed,
    )

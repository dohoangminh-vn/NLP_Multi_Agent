"""CLI orchestrator for V0 -> V1 -> V2 ablation on Dev and Held-out Test splits."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from src.rag.config import RAGConfig
from src.rag.taxonomy import TaxonomyRepository
from src.schemas import LessonRequest
from src.utils.llm import LLMClient, llm_from_env, load_local_env

from eval.mm_ablation.code_grader import CodeGraderReport, DocxAndPlanCodeGrader
from eval.mm_ablation.pairwise_judge import (
    RUBRIC_AXES,
    BalancedPairwiseJudge,
    PairwiseAggregateReport,
    export_blind_ab_pack,
)
from eval.mm_ablation.variants import (
    DEV_LESSONS,
    TEST_LESSONS,
    AblationVariantFactory,
    VariantId,
    VariantRunOutput,
)

VARIANTS: tuple[VariantId, ...] = ("V0", "V1", "V2")
SplitName = Literal["dev", "test", "all"]


@dataclass(frozen=True)
class LessonEvalRecord:
    """Evaluation record for one (split, variant, bai_so)."""

    split: Literal["dev", "test"]
    variant_id: VariantId
    bai_so: int
    p2p_passed: bool
    f2p_passed: bool
    word_count: int
    media_count: int
    failed_p2p_checks: tuple[str, ...]
    failed_f2p_checks: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize record to JSON-compatible dict."""
        return {
            "split": self.split,
            "variant_id": self.variant_id,
            "bai_so": self.bai_so,
            "p2p_passed": self.p2p_passed,
            "f2p_passed": self.f2p_passed,
            "word_count": self.word_count,
            "media_count": self.media_count,
            "failed_p2p_checks": list(self.failed_p2p_checks),
            "failed_f2p_checks": list(self.failed_f2p_checks),
        }


def _summarize_variant_split(
    records: Sequence[LessonEvalRecord],
    variant_id: VariantId,
) -> dict[str, Any]:
    subset = [r for r in records if r.variant_id == variant_id]
    n = len(subset)
    if n == 0:
        return {
            "variant_id": variant_id,
            "total_lessons": 0,
            "p2p_pass_count": 0,
            "p2p_pass_rate": 0.0,
            "f2p_pass_count": 0,
            "f2p_pass_rate": 0.0,
            "mean_word_count": 0.0,
            "lessons_with_media": 0,
        }
    p2p_count = sum(1 for r in subset if r.p2p_passed)
    f2p_count = sum(1 for r in subset if r.f2p_passed)
    return {
        "variant_id": variant_id,
        "total_lessons": n,
        "p2p_pass_count": p2p_count,
        "p2p_pass_rate": round(p2p_count / n, 4),
        "f2p_pass_count": f2p_count,
        "f2p_pass_rate": round(f2p_count / n, 4),
        "mean_word_count": round(sum(r.word_count for r in subset) / n, 1),
        "lessons_with_media": sum(1 for r in subset if r.media_count > 0),
    }


def _build_requests(
    lessons: Sequence[int],
    taxonomy: TaxonomyRepository,
) -> list[LessonRequest]:
    requests: list[LessonRequest] = []
    for bai in lessons:
        entry = taxonomy.get_lesson(bai)
        topic = entry.ten_bai if entry is not None else f"Bài {bai}"
        requests.append(
            LessonRequest(
                target_bai=bai,
                topic_name=topic,
                scope_mode="45m_theory",
                target_minutes=45,
                bypass_hitl=True,
            )
        )
    return requests


def _grade_output(
    split: Literal["dev", "test"],
    out: VariantRunOutput,
    grader: DocxAndPlanCodeGrader,
) -> LessonEvalRecord:
    report: CodeGraderReport = grader.grade(
        out.request,
        out.plan,
        out.docx_bytes,
        out.retrieved_chunks,
    )
    return LessonEvalRecord(
        split=split,
        variant_id=out.variant_id,
        bai_so=out.request.target_bai,
        p2p_passed=report.p2p_passed,
        f2p_passed=report.f2p_passed,
        word_count=report.word_count,
        media_count=len(report.media_sha256s),
        failed_p2p_checks=tuple(c.name for c in report.p2p_checks if not c.passed),
        failed_f2p_checks=tuple(c.name for c in report.f2p_checks if not c.passed),
    )


def _format_markdown_report(payload: dict[str, Any]) -> str:
    lines: list[str] = [
        "# Báo cáo Thực nghiệm Đối chứng Đa phương thức (`V0 → V1 → V2`)",
        "",
        f"- **Thời điểm chạy:** `{payload['generated_at']}`",
        f"- **Chế độ sinh giáo án:** `{payload['mode']}`",
        f"- **Phạm vi split:** `{payload['split']}`",
        f"- **Dev Set:** `{payload['dev_lessons']}`",
        f"- **Held-out Test Set:** `{payload['test_lessons']}`",
        "",
    ]

    for split_key, title in (
        ("dev", "1. Kết quả trên Tập Dev (Bài 16, 19, 20, 21)"),
        ("test", "2. Kết quả trên Tập Held-out Test (Bài 17, 18, 22–29)"),
    ):
        split_data = payload["splits"].get(split_key)
        if not split_data:
            continue
        lines.extend(
            [
                f"## {title}",
                "",
                "| Biến thể | Số bài | P2P Pass | F2P Pass | Số từ TB | Bài có ảnh nhúng |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for v in VARIANTS:
            s = split_data["summary"][v]
            lines.append(
                f"| `{v}` | {s['total_lessons']} | "
                f"{s['p2p_pass_count']}/{s['total_lessons']} ({s['p2p_pass_rate'] * 100:.1f}%) | "
                f"{s['f2p_pass_count']}/{s['total_lessons']} ({s['f2p_pass_rate'] * 100:.1f}%) | "
                f"{s['mean_word_count']:.1f} | {s['lessons_with_media']} |"
            )
        lines.append("")

        lines.extend(
            [
                "### Chi tiết từng bài",
                "",
                "| Bài | Biến thể | P2P | F2P | Số từ | Ảnh nhúng | Cổng F2P chưa đạt |",
                "|---:|---|---|---|---:|---:|---|",
            ]
        )
        for rec in split_data["records"]:
            p2p_str = "PASS" if rec["p2p_passed"] else f"FAIL ({', '.join(rec['failed_p2p_checks'])})"
            f2p_str = "PASS" if rec["f2p_passed"] else "FAIL"
            failed_f2p = ", ".join(rec["failed_f2p_checks"]) or "-"
            lines.append(
                f"| {rec['bai_so']} | `{rec['variant_id']}` | {p2p_str} | {f2p_str} | "
                f"{rec['word_count']} | {rec['media_count']} | {failed_f2p} |"
            )
        lines.append("")

    pairwise = payload.get("pairwise_comparisons") or []
    lines.append("## 3. Đánh giá So sánh cặp (4 trục Rubric & Hiệu chuẩn vị trí A–B)")
    lines.append("")
    if pairwise:
        for comp in pairwise:
            vx = comp["variant_x"]
            vy = comp["variant_y"]
            lines.extend(
                [
                    f"### Cặp `{vx}` vs `{vy}` ({comp['total_pairs']} cặp)",
                    "",
                    f"- **Tỉ lệ thắng sau hiệu chuẩn:** `{vx}` = {comp['win_rate_x']*100:.1f}%, "
                    f"`{vy}` = {comp['win_rate_y']*100:.1f}%, Hòa/Flip = {comp['tie_rate']*100:.1f}%",
                    f"- **Position Flip Rate:** `{comp['position_flip_rate']*100:.1f}%` "
                    f"({comp['position_flip_count']}/{comp['total_pairs']})",
                    f"- **Length Telemetry:** `word_count_ratio ({vy}/{vx})` = `{comp['mean_word_count_ratio']:.2f}` "
                    f"| `time_feasibility`: `{vx}`={comp['mean_time_feasibility_x']:.2f}, "
                    f"`{vy}`={comp['mean_time_feasibility_y']:.2f}",
                    "",
                    f"| Trục Rubric | `{vx}` (TB) | `{vy}` (TB) |",
                    "|---|---:|---:|",
                ]
            )
            for axis in RUBRIC_AXES:
                lines.append(
                    f"| `{axis}` | {comp['mean_axis_scores_x'][axis]:.2f} | "
                    f"{comp['mean_axis_scores_y'][axis]:.2f} |"
                )
            lines.append("")
    else:
        lines.append(
            "- Chưa chạy LLM Judge tự động trong lượt `--mode offline` này "
            "(dùng `--mode llm` để chạy LLM Judge đảo vị trí A–B)."
        )
        lines.append("")

    blind_pack = payload.get("blind_pack")
    if blind_pack:
        lines.extend(
            [
                "## 4. Gói chấm mù dành cho Giáo viên (`blind_ab_pack`)",
                "",
                f"- **Thư mục:** `{blind_pack['output_dir']}`",
                f"- **Phiếu chấm CSV 4 trục:** `{blind_pack['rubric_csv_path']}`",
                f"- **Answer Key (tách riêng, seed={blind_pack['seed']}):** `{blind_pack['answer_key_path']}`",
                f"- **Số cặp Markdown:** {len(blind_pack['markdown_files'])}",
                "",
            ]
        )

    return "\n".join(lines)


def run_ablation(
    *,
    split: SplitName = "all",
    mode: Literal["offline", "llm"] = "offline",
    output_dir: Path = Path("eval/results"),
    seed: int = 42,
    generation_llm: LLMClient | None = None,
    judge_llm: LLMClient | None = None,
    config: RAGConfig | None = None,
) -> dict[str, Any]:
    """Execute V0, V1, V2 ablation across Dev and/or Test splits and save reports."""
    cfg = config or RAGConfig()
    taxonomy = TaxonomyRepository.from_json_file(cfg.taxonomy_file)
    factory = AblationVariantFactory(cfg)
    grader = DocxAndPlanCodeGrader(figures_report_path=cfg.figures_report_file)

    if mode == "llm" and (generation_llm is None or judge_llm is None):
        load_local_env()
    if mode == "llm" and generation_llm is None:
        generation_llm = llm_from_env()
    if mode == "llm" and judge_llm is None:
        judge_llm = generation_llm

    bundles: dict[VariantId, Any] = {
        v: factory.build(v, llm=generation_llm) for v in VARIANTS
    }

    target_splits: list[tuple[Literal["dev", "test"], tuple[int, ...]]] = []
    if split in ("dev", "all"):
        target_splits.append(("dev", DEV_LESSONS))
    if split in ("test", "all"):
        target_splits.append(("test", TEST_LESSONS))

    splits_payload: dict[str, Any] = {}
    outputs_by_split: dict[str, dict[VariantId, list[VariantRunOutput]]] = {}

    for split_name, lesson_ids in target_splits:
        requests = _build_requests(lesson_ids, taxonomy)
        records: list[LessonEvalRecord] = []
        split_outputs: dict[VariantId, list[VariantRunOutput]] = {
            v: [] for v in VARIANTS
        }

        for req in requests:
            for v in VARIANTS:
                out = bundles[v].run_lesson(req)
                split_outputs[v].append(out)
                records.append(_grade_output(split_name, out, grader))

        outputs_by_split[split_name] = split_outputs
        splits_payload[split_name] = {
            "lessons": list(lesson_ids),
            "summary": {v: _summarize_variant_split(records, v) for v in VARIANTS},
            "records": [r.to_dict() for r in records],
        }

    # Pairwise comparison on Dev split (or Test if only test ran)
    ref_split = "dev" if "dev" in outputs_by_split else "test"
    ref_outputs = outputs_by_split[ref_split]
    pair_v0_v2 = list(zip(ref_outputs["V0"], ref_outputs["V2"], strict=True))
    pair_v1_v2 = list(zip(ref_outputs["V1"], ref_outputs["V2"], strict=True))

    pairwise_reports: list[dict[str, Any]] = []
    if judge_llm is not None:
        judge = BalancedPairwiseJudge(judge_llm)
        agg_02: PairwiseAggregateReport = judge.compare_many(pair_v0_v2)
        agg_12: PairwiseAggregateReport = judge.compare_many(pair_v1_v2)
        pairwise_reports.extend([agg_02.to_dict(), agg_12.to_dict()])

    output_dir.mkdir(parents=True, exist_ok=True)
    blind_manifest = export_blind_ab_pack(
        [*pair_v0_v2, *pair_v1_v2],
        output_dir / "blind_ab_pack",
        seed=seed,
    )

    payload: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": mode,
        "split": split,
        "dev_lessons": list(DEV_LESSONS),
        "test_lessons": list(TEST_LESSONS),
        "splits": splits_payload,
        "pairwise_comparisons": pairwise_reports,
        "blind_pack": {
            "output_dir": str(blind_manifest.output_dir.as_posix()),
            "answer_key_path": str(blind_manifest.answer_key_path.as_posix()),
            "rubric_csv_path": str(blind_manifest.rubric_csv_path.as_posix()),
            "markdown_files": [p.name for p in blind_manifest.markdown_files],
            "seed": blind_manifest.seed,
        },
    }

    json_path = output_dir / "mm_ablation_report.json"
    md_path = output_dir / "mm_ablation_report.md"
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_format_markdown_report(payload), encoding="utf-8")
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for multimodal ablation."""
    parser = argparse.ArgumentParser(
        description="Run controlled V0 -> V1 -> V2 ablation on Dev and Test splits."
    )
    parser.add_argument(
        "--split",
        choices=("dev", "test", "all"),
        default="all",
        help="Which split to run (default: all).",
    )
    parser.add_argument(
        "--mode",
        choices=("offline", "llm"),
        default="offline",
        help="Generation & judge mode (default: offline).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("eval/results"),
        help="Directory to write mm_ablation_report.{json,md} and blind_ab_pack.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for blind A/B pack export.",
    )
    args = parser.parse_args(argv)
    run_ablation(
        split=args.split,
        mode=args.mode,
        output_dir=args.output_dir,
        seed=args.seed,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Tests for eval.mm_ablation.runner."""

from __future__ import annotations

import json
from pathlib import Path

from eval.mm_ablation.pairwise_judge import RUBRIC_AXES
from eval.mm_ablation.runner import main, run_ablation
from src.utils.llm import ScriptedLLM


def test_runner_dev_split_offline_with_scripted_judge(tmp_path: Path) -> None:
    def _judge_reply(_system: str, user: str) -> str:
        part_a, _part_b = user.split("================ PHƯƠNG ÁN B ================")
        a_is_v2 = "Exit Check" in part_a
        rich = {
            "visual_grounding": 5.0,
            "misconception_handling": 5.0,
            "differentiation_script": 5.0,
            "time_feasibility": 4.5,
        }
        base = {
            "visual_grounding": 2.0,
            "misconception_handling": 1.5,
            "differentiation_script": 2.0,
            "time_feasibility": 4.0,
        }
        return json.dumps(
            {
                "scores_a": rich if a_is_v2 else base,
                "scores_b": base if a_is_v2 else rich,
                "rationales": {axis: "Đánh giá theo rubric" for axis in RUBRIC_AXES},
                "winner": "A" if a_is_v2 else "B",
            },
            ensure_ascii=False,
        )

    payload = run_ablation(
        split="dev",
        mode="offline",
        output_dir=tmp_path,
        seed=99,
        judge_llm=ScriptedLLM(_judge_reply),
    )

    assert (tmp_path / "mm_ablation_report.json").is_file()
    assert (tmp_path / "mm_ablation_report.md").is_file()
    assert (tmp_path / "blind_ab_pack" / "answer_key.json").is_file()
    assert (tmp_path / "blind_ab_pack" / "blind_rubric_sheet.csv").is_file()
    assert len(payload["blind_pack"]["markdown_files"]) == 8  # 4 dev lessons x (V0vsV2, V1vsV2)

    dev_summary = payload["splits"]["dev"]["summary"]
    assert dev_summary["V0"]["p2p_pass_rate"] == 1.0
    assert dev_summary["V1"]["p2p_pass_rate"] == 1.0
    assert dev_summary["V2"]["p2p_pass_rate"] == 1.0
    assert dev_summary["V0"]["f2p_pass_rate"] == 0.0
    assert dev_summary["V2"]["f2p_pass_rate"] == 1.0

    comps = payload["pairwise_comparisons"]
    assert len(comps) == 2
    for comp in comps:
        assert comp["variant_y"] == "V2"
        assert comp["win_rate_y"] == 1.0
        assert comp["position_flip_rate"] == 0.0
        assert comp["mean_word_count_ratio"] > 1.0
        assert set(comp["mean_axis_scores_y"].keys()) == set(RUBRIC_AXES)


def test_runner_cli_main_test_split_offline(tmp_path: Path) -> None:
    rc = main(
        [
            "--split",
            "test",
            "--mode",
            "offline",
            "--output-dir",
            str(tmp_path),
            "--seed",
            "7",
        ]
    )
    assert rc == 0
    data = json.loads((tmp_path / "mm_ablation_report.json").read_text(encoding="utf-8"))
    assert "test" in data["splits"]
    assert "dev" not in data["splits"]
    test_summary = data["splits"]["test"]["summary"]
    assert test_summary["V0"]["total_lessons"] == 10
    assert test_summary["V0"]["p2p_pass_rate"] == 1.0
    assert test_summary["V1"]["p2p_pass_rate"] == 1.0
    assert test_summary["V2"]["p2p_pass_rate"] == 1.0
    assert test_summary["V0"]["f2p_pass_rate"] == 0.0
    assert test_summary["V2"]["f2p_pass_rate"] == 1.0

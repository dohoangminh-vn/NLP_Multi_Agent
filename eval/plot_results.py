"""Sinh biểu đồ vector chuẩn Q1 (.pdf + .png) trực tiếp từ log JSON trong eval/results/.

Mọi con số đều đọc chương trình từ:
  - eval/results/benchmark_results.json
  - eval/results/retrieval_metrics.json
  - eval/results/retrieval_metrics_neural.json

Chạy:
    python -m eval.plot_results
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "eval" / "results"
FIG_DIR = RESULTS / "figures"

# Bảng màu Okabe-Ito thân thiện người mù màu
OKABE = {
    "blue": "#0072B2",
    "sky": "#56B4E9",
    "teal": "#009E73",
    "orange": "#E69F00",
    "vermilion": "#D55E00",
    "purple": "#CC79A7",
    "gray": "#6E7781",
}


def _configure_style() -> None:
    plt.rcParams.update({
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Times New Roman"],
        "mathtext.fontset": "stix",
        "font.size": 8.2,
        "axes.titlesize": 9.0,
        "axes.titleweight": "bold",
        "axes.labelsize": 8.2,
        "xtick.labelsize": 7.6,
        "ytick.labelsize": 7.6,
        "legend.fontsize": 7.2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.alpha": 0.28,
        "grid.linestyle": "--",
        "figure.dpi": 300,
    })


def _save(fig: plt.Figure, stem: str) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / f"{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_ablation(bench: dict) -> None:
    summary = bench["summary"]
    cfgs = ["B1", "B2", "B3", "B4"]
    labels = ["B1\nZero-shot", "B2\nSingle+RAG", "B3\nLLM Critic", "B4\nNeuro-Sym"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.16, 3.3), gridspec_kw={"width_ratios": [1.38, 1.0]})

    # Panel (a): Quality & Grounding metrics
    x = np.arange(len(cfgs))
    w = 0.20
    metrics = [
        ("faithfulness", "Faithfulness", OKABE["blue"]),
        ("citation_precision", "Citation Prec.", OKABE["sky"]),
        ("yccd_coverage", "YCCĐ Cov.", OKABE["teal"]),
        ("code_pass_rate", "Code Pass", OKABE["orange"]),
    ]
    for idx, (key, lbl, color) in enumerate(metrics):
        vals = [summary[c][key] * 100.0 for c in cfgs]
        offset = (idx - 1.5) * w
        bars = ax1.bar(x + offset, vals, width=w, label=lbl, color=color, edgecolor="white", linewidth=0.5)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 1.3, f"{v:.0f}", ha="center", va="bottom", fontsize=6.3)

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylim(0, 130)
    ax1.set_yticks([0, 20, 40, 60, 80, 100])
    ax1.set_ylabel("Điểm / Tỷ lệ (%) ↑")
    ax1.set_title("(a) Chất lượng giáo án & Code (28 ca)")
    ax1.legend(loc="upper left", ncol=2, frameon=True, framealpha=0.95, columnspacing=0.9, handlelength=1.4)

    # Panel (b): Safety / Failure Rates (lower is better)
    x2 = np.arange(len(cfgs))
    w2 = 0.36
    oos_vals = [summary[c]["out_of_scope_rate"] * 100.0 for c in cfgs]
    miss_vals = [
        (summary[c]["critic_miss_rate"] * 100.0) if summary[c].get("critic_miss_rate") is not None else np.nan
        for c in cfgs
    ]
    b_oos = ax2.bar(x2 - w2 / 2, oos_vals, width=w2, label="Out-of-Scope Rate ↓", color=OKABE["vermilion"], edgecolor="white")
    for idx, (b, v) in enumerate(zip(b_oos, oos_vals)):
        dx = -0.05 if idx == 3 else 0.0
        ax2.text(b.get_x() + b.get_width() / 2 + dx, v + 0.4, f"{v:.1f}%", ha="center", va="bottom", fontsize=6.5)

    valid_x = [xi + w2 / 2 for xi, v in zip(x2, miss_vals) if not np.isnan(v)]
    valid_v = [v for v in miss_vals if not np.isnan(v)]
    b_miss = ax2.bar(valid_x, valid_v, width=w2, label="Critic Miss Rate ↓ (B3/B4)", color=OKABE["purple"], edgecolor="white")
    for idx, (b, v) in enumerate(zip(b_miss, valid_v)):
        dx = 0.08 if idx == 1 else 0.0
        ax2.text(b.get_x() + b.get_width() / 2 + dx, v + 0.4, f"{v:.1f}%", ha="center", va="bottom", fontsize=6.5, fontweight="bold")

    ax2.set_xticks(x2)
    ax2.set_xticklabels(cfgs)
    ax2.set_ylim(0, 19.5)
    ax2.set_ylabel("Tỷ lệ lỗi (%) ↓")
    ax2.set_title("(b) Vượt chương trình & Sót lỗi Critic")
    ax2.legend(loc="upper left", frameon=True, framealpha=0.95, handlelength=1.4)

    fig.tight_layout(pad=1.0, w_pad=1.6)
    _save(fig, "fig1_ablation_b1_b4")


def plot_retrieval(lex: dict, neu: dict) -> None:
    s_lex = lex["corpora"]["tv2"]["summary"]
    s_neu = neu["corpora"]["tv2"]["summary"]

    rows = [
        ("BM25\nthuần", s_neu["bm25_plain"]),
        ("BM25\n+pyvi", s_neu["bm25_vnseg"]),
        ("Dense\nn-gram", s_lex["dense"]),
        ("Hybrid\n+Lex", s_lex["hybrid_rerank"]),
        ("Dense\ne5-small", s_neu["dense"]),
        ("Hybrid\npyvi+e5", s_neu["hybrid"]),
        ("Hybrid\n+CE", s_neu["hybrid_rerank"]),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.16, 3.25), gridspec_kw={"width_ratios": [1.62, 1.0]})

    # Panel (a): 7 retrieval configurations on 60 multi-source queries
    x = np.arange(len(rows))
    w = 0.26
    for idx, (key, lbl, color) in enumerate([
        ("recall_at_5", "Recall@5 ↑", OKABE["blue"]),
        ("hit_at_5", "Hit@5 ↑", OKABE["teal"]),
        ("mrr", "MRR ↑", OKABE["orange"]),
    ]):
        vals = [r[1][key] for r in rows]
        bars = ax1.bar(x + (idx - 1) * w, vals, width=w, label=lbl, color=color, edgecolor="white", linewidth=0.4)
        for j, (b, v) in enumerate(zip(bars, vals)):
            if idx == 0 or j == len(rows) - 1:
                ax1.text(b.get_x() + b.get_width() / 2, v + 0.005, f"{v:.3f}", ha="center", va="bottom", fontsize=5.6, rotation=90)

    ax1.set_xticks(x)
    ax1.set_xticklabels([r[0] for r in rows], fontsize=6.9)
    ax1.set_ylim(0.80, 1.08)
    ax1.set_yticks([0.80, 0.85, 0.90, 0.95, 1.00])
    ax1.set_ylabel("Điểm truy hồi ↑")
    ax1.set_title("(a) Truy hồi TV2 (860 chunks, 60 truy vấn)")
    ax1.legend(loc="upper left", ncol=3, frameon=True, framealpha=0.95, columnspacing=0.8, handlelength=1.2)

    # Panel (b): Per-source breakdown (SGK / SBT / CT2018) Lexical vs Neural hybrid_rerank
    sources = [("sgk", "SGK\n(45 q)"), ("sbt", "SBT\n(10 q)"), ("ct2018", "CT 2018\n(5 q)")]
    x2 = np.arange(len(sources))
    w2 = 0.36
    lex_rec = [lex["corpora"]["tv2"]["by_doc_type"][k]["hybrid_rerank"]["recall_at_5"] for k, _ in sources]
    neu_rec = [neu["corpora"]["tv2"]["by_doc_type"][k]["hybrid_rerank"]["recall_at_5"] for k, _ in sources]

    b1 = ax2.bar(x2 - w2 / 2, lex_rec, width=w2, label="Lexical Rerank", color=OKABE["sky"], edgecolor="white")
    b2 = ax2.bar(x2 + w2 / 2, neu_rec, width=w2, label="Neural Cross-Encoder", color=OKABE["blue"], edgecolor="white")
    for b in b1:
        v = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2 - 0.02, v + 0.005, f"{v:.2f}" if v == 1.0 else f"{v:.3f}", ha="center", va="bottom", fontsize=6.5)
    for b in b2:
        v = b.get_height()
        ax2.text(b.get_x() + b.get_width() / 2 + 0.02, v + 0.005, f"{v:.2f}" if v == 1.0 else f"{v:.3f}", ha="center", va="bottom", fontsize=6.5, fontweight="bold")

    ax2.set_xticks(x2)
    ax2.set_xticklabels([lbl for _, lbl in sources])
    ax2.set_ylim(0.80, 1.08)
    ax2.set_yticks([0.80, 0.85, 0.90, 0.95, 1.00])
    ax2.set_ylabel("Recall@5 theo nguồn ↑")
    ax2.set_title("(b) Recall@5 từng nguồn (0 rò rỉ)")
    ax2.legend(loc="lower right", frameon=True, framealpha=0.95, handlelength=1.3)

    fig.tight_layout(pad=1.0, w_pad=1.6)
    _save(fig, "fig2_retrieval_comparison")


def plot_cost_latency(bench: dict) -> None:
    summary = bench["summary"]
    cfgs = ["B1", "B2", "B3", "B4"]
    colors = [OKABE["gray"], OKABE["orange"], OKABE["sky"], OKABE["teal"]]
    offsets = {
        "B1": (10.8, 49.5),
        "B2": (13.3, 76.5),
        "B3": (13.2, 95.5),
        "B4": (19.6, 81.5),
    }

    fig, ax = plt.subplots(figsize=(5.5, 3.15))
    xs, ys = [], []
    for c, col in zip(cfgs, colors):
        s = summary[c]
        lat = s["latency_s_mean"]
        comp = 100.0 * (s["faithfulness"] + s["citation_precision"] + s["code_pass_rate"]) / 3.0
        cost_per_case = s["token_cost_usd"] / max(1, s["n_cases"])
        xs.append(lat)
        ys.append(comp)
        ax.scatter(lat, comp, s=110 + cost_per_case * 9000, color=col, edgecolors="black", linewidth=0.85, zorder=4)
        tx, ty = offsets[c]
        ax.annotate(
            f"{c}: {comp:.1f}%\n({lat:.1f}s · ${cost_per_case:.4f}/ca)",
            xy=(lat, comp),
            xytext=(tx, ty),
            fontsize=7.3,
            fontweight="bold" if c == "B4" else "normal",
            bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "#CCCCCC", "alpha": 0.92},
            arrowprops={"arrowstyle": "->", "lw": 0.8, "color": "#444444", "shrinkA": 2, "shrinkB": 6},
        )

    ax.plot(xs, ys, color="#888888", linestyle=":", linewidth=1.1, zorder=2)
    ax.set_xlabel("Độ trễ trung bình mỗi giáo án (giây) ↓")
    ax.set_ylabel("Chất lượng tổng hợp (%) ↑\n[TB: Faithfulness, Citation, Code Pass]")
    ax.set_xlim(6, 28)
    ax.set_ylim(42, 106)
    ax.set_title("Đánh đổi Chi phí / Độ trễ vs Chất lượng (B1–B4 · 28 ca)")

    fig.tight_layout()
    _save(fig, "fig3_cost_latency_pareto")


def main() -> int:
    _configure_style()
    bench = json.loads((RESULTS / "benchmark_results.json").read_text(encoding="utf-8"))
    lex = json.loads((RESULTS / "retrieval_metrics.json").read_text(encoding="utf-8"))
    neu = json.loads((RESULTS / "retrieval_metrics_neural.json").read_text(encoding="utf-8"))
    plot_ablation(bench)
    plot_retrieval(lex, neu)
    plot_cost_latency(bench)
    print(f"Đã xuất 3 biểu đồ vector (.pdf + .png) → {FIG_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

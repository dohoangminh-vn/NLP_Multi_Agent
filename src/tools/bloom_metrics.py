"""Chỉ số định lượng thang tư duy Bloom (6 bậc) gắn với phân hóa lớp học & CT GDPT 2018.

Cung cấp 4 chỉ số tất định:
1. target_distribution: Vector xác suất mục tiêu trên 6 bậc Bloom suy từ tỉ lệ phân hóa lớp & chế độ tiết.
2. bloom_alignment: Độ khớp (1 - sqrt(JSD_base2)) giữa phân bố Bloom thực tế và mục tiêu.
3. bloom_coverage: Tỉ lệ các bậc Bloom bắt buộc theo YCCĐ bài học được bao phủ.
4. bloom_progression & bloom_verb_consistency: Tính tăng tiến nhận thức (HĐ1→HĐ4, 3 phiếu)
   và kiểm soát hiện tượng gắn nhãn hình thức ("Bloom washing") dựa trên động từ hành động.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from src.schemas import BloomMetrics, LessonPlan5512, LessonRequest
from src.tools.ast_guard import canonical_tier, strip_accents

BLOOM_LEVELS: tuple[str, ...] = ("Nhớ", "Hiểu", "Vận dụng", "Phân tích", "Đánh giá", "Sáng tạo")

# Quy đổi 6 bậc Bloom <-> 4 mức đánh giá Chương trình GDPT 2018
BLOOM_TO_GDPT2018: dict[str, str] = {
    "Nhớ": "Nhận biết",
    "Hiểu": "Thông hiểu",
    "Vận dụng": "Vận dụng",
    "Phân tích": "Vận dụng cao",
    "Đánh giá": "Vận dụng cao",
    "Sáng tạo": "Vận dụng cao",
}

# Trọng số phân bố Bloom cơ sở theo từng nhóm trình độ học sinh
_TIER_BLOOM_WEIGHTS: dict[str, list[float]] = {
    "basic": [0.45, 0.45, 0.10, 0.00, 0.00, 0.00],
    "standard": [0.10, 0.25, 0.50, 0.15, 0.00, 0.00],
    "advanced": [0.00, 0.05, 0.25, 0.35, 0.15, 0.20],
}

# Hiệu chỉnh nhẹ theo chế độ tiết học (lý thuyết nghiêng về Nhớ/Hiểu; thực hành nghiêng về Vận dụng/Phân tích)
_MODE_MODIFIERS: dict[str, list[float]] = {
    "45m_theory": [1.15, 1.15, 0.90, 0.90, 0.95, 0.90],
    "45m_practice": [0.75, 0.85, 1.25, 1.20, 1.05, 1.10],
    "90m_full": [1.00, 1.00, 1.05, 1.10, 1.05, 1.05],
}

# Từ khóa / động từ hành động chuẩn (đã bỏ dấu, chữ thường)
BLOOM_VERBS: dict[str, tuple[str, ...]] = {
    "Nhớ": (
        "neu", "ke ten", "liet ke", "nhan biet", "ghi nho", "xac dinh", "nhan dien",
        "nhac lai", "goi ten", "chep lai", "quan sat", "chon",
    ),
    "Hiểu": (
        "giai thich", "mo ta", "phan biet", "tom tat", "doc hieu", "trace", "chay tay",
        "du doan", "dien khuyet", "trinh bay", "minh hoa", "dien dat", "chuyen hoa",
        "tra loi", "lam ro",
    ),
    "Vận dụng": (
        "viet chuong trinh", "ap dung", "van dung", "thuc hien", "tinh toan", "xay dung doan ma",
        "giai bai toan", "lap trinh", "su dung", "chuyen doi", "nhap", "in ra", "dem",
        "tinh tong", "tim gia tri", "hoan thien",
    ),
    "Phân tích": (
        "phan tich", "so sanh", "tim va sua loi", "sua loi", "debug", "truong hop bien",
        "gia tri bien", "du lieu bien", "test bien", "phan ra", "doi chieu", "truy vet loi",
        "kiem thu", "ly giai", "xu li", "xu ly", "nguyen nhan", "tinh huong loi",
    ),
    "Đánh giá": (
        "danh gia", "nhan xet", "kiem chung", "bien luan", "toi uu", "lua chon giai phap",
        "phan bien", "kiem tra tinh dung", "de xuat tieu chi", "so sanh hieu qua", "chat luong",
    ),
    "Sáng tạo": (
        "thiet ke", "cai tien", "de xuat", "mo rong", "sang tao", "xay dung bai toan",
        "tu thiet ke test", "tong hop", "phat trien", "tao moi", "to chuc lai", "bien tau",
    ),
}

# Các mẫu nhận diện nhiệm vụ bậc thấp rõ rệt (phục vụ bắt lỗi Bloom washing)
_LOW_ORDER_ONLY_CUES = (
    "chep lai", "sao chep nguyen", "dien khuyet 1", "chon dap an dung nhat", "ghi nho dinh nghia",
    "nhac lai cu phap", "doc thuoc", "in dong chu hello",
)

# Ánh xạ tên cũ/tiếng Anh sang tên chuẩn
_LEVEL_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Sáng tạo", ("sang tao", "create", "van dung cao")),
    ("Đánh giá", ("danh gia", "evaluate")),
    ("Phân tích", ("phan tich", "analyze")),
    ("Vận dụng", ("van dung", "apply")),
    ("Hiểu", ("hieu", "thong hieu", "understand", "comprehend")),
    ("Nhớ", ("nho", "nhan biet", "remember", "recall")),
)


def _norm(text: str) -> str:
    return " ".join(strip_accents(text or "").lower().split())


def parse_bloom_labels(raw: str | Sequence[str] | None) -> list[str]:
    """Tách chuỗi (vd 'Nhớ/Hiểu', 'Phân tích, Sáng tạo') hoặc list thành các bậc Bloom chuẩn."""
    if raw is None:
        return []
    tokens: list[str] = []
    items = [raw] if isinstance(raw, str) else list(raw)
    for item in items:
        for part in re.split(r"[/,;+|&]", str(item or "")):
            p = _norm(part)
            if not p:
                continue
            matched = False
            # Handle "van dung cao" explicitly before "van dung"
            if "van dung cao" in p:
                tokens.append("Phân tích")
                continue
            for canonical, keys in _LEVEL_ALIASES:
                if canonical == "Sáng tạo" and "van dung cao" in p:
                    continue
                if any(k in p for k in keys):
                    if canonical not in tokens:
                        tokens.append(canonical)
                    matched = True
                    break
            if not matched:
                for canonical in BLOOM_LEVELS:
                    if _norm(canonical) in p and canonical not in tokens:
                        tokens.append(canonical)
    return [lvl for lvl in BLOOM_LEVELS if lvl in tokens]


def bloom_index(level: str) -> int:
    try:
        return BLOOM_LEVELS.index(level)
    except ValueError:
        parsed = parse_bloom_labels(level)
        return BLOOM_LEVELS.index(parsed[0]) if parsed else -1


def compute_target_bloom_distribution(
    basic: float,
    standard: float,
    advanced: float,
    scope_mode: str = "45m_theory",
) -> dict[str, float]:
    """Tính phân bố xác suất mục tiêu trên 6 bậc Bloom từ tỉ lệ phân hóa lớp & chế độ tiết."""
    r_b, r_s, r_a = max(0.0, float(basic)), max(0.0, float(standard)), max(0.0, float(advanced))
    total_r = r_b + r_s + r_a
    if total_r <= 0:
        r_b, r_s, r_a = 0.3, 0.5, 0.2
    else:
        r_b, r_s, r_a = r_b / total_r, r_s / total_r, r_a / total_r

    mods = _MODE_MODIFIERS.get(scope_mode, _MODE_MODIFIERS["45m_theory"])
    raw = []
    for i in range(len(BLOOM_LEVELS)):
        w = (
            r_b * _TIER_BLOOM_WEIGHTS["basic"][i]
            + r_s * _TIER_BLOOM_WEIGHTS["standard"][i]
            + r_a * _TIER_BLOOM_WEIGHTS["advanced"][i]
        )
        raw.append(w * mods[i])
    denom = sum(raw) or 1.0
    probs = [round(x / denom, 4) for x in raw]
    # Guarantee exact sum = 1.0
    diff = round(1.0 - sum(probs), 4)
    if diff != 0:
        max_idx = max(range(len(probs)), key=lambda idx: probs[idx])
        probs[max_idx] = round(probs[max_idx] + diff, 4)
    return dict(zip(BLOOM_LEVELS, probs, strict=True))


def default_activity_blooms(activity_name: str, basic_ratio: float = 0.3, advanced_ratio: float = 0.2) -> list[str]:
    """Gợi ý bậc Bloom chuẩn cho từng hoạt động (có thích ứng theo hồ sơ lớp)."""
    n = _norm(activity_name)
    if n.startswith("khoi dong"):
        return ["Nhớ", "Hiểu"]
    if n.startswith("hinh thanh"):
        return ["Nhớ", "Hiểu"] if basic_ratio >= 0.45 else ["Hiểu", "Vận dụng"]
    if n.startswith("luyen tap"):
        if advanced_ratio >= 0.35:
            return ["Vận dụng", "Phân tích", "Đánh giá"]
        if basic_ratio >= 0.45:
            return ["Nhớ", "Hiểu", "Vận dụng"]
        return ["Hiểu", "Vận dụng", "Phân tích"]
    if n.startswith("van dung"):
        if advanced_ratio >= 0.35:
            return ["Phân tích", "Đánh giá", "Sáng tạo"]
        return ["Vận dụng", "Phân tích", "Sáng tạo"] if advanced_ratio >= 0.2 else ["Vận dụng", "Phân tích"]
    return ["Hiểu", "Vận dụng"]


def infer_bloom_from_text(text: str, *, fallback_levels: Sequence[str] = ()) -> list[str]:
    """Suy luận các bậc Bloom có mặt trong văn bản hoạt động/đề bài dựa trên từ khóa hành động."""
    norm_txt = _norm(text)
    if not norm_txt:
        return list(fallback_levels)
    matched: list[str] = []
    for lvl in BLOOM_LEVELS:
        if any(re.search(rf"\b{re.escape(v)}\b", norm_txt) for v in BLOOM_VERBS[lvl]):
            matched.append(lvl)
    return matched or list(fallback_levels)


def check_verb_consistency(text: str, declared_levels: Sequence[str]) -> tuple[bool, str | None]:
    """Kiểm tra tính nhất quán giữa nhãn Bloom khai báo và nội dung/động từ hành động (chống Bloom washing)."""
    declared = parse_bloom_labels(list(declared_levels))
    if not declared:
        return False, "Chưa khai báo bậc Bloom hợp lệ."
    norm_txt = _norm(text)
    if not norm_txt:
        return False, "Nội dung trống nên không thể kiểm chứng bậc Bloom."

    max_declared = max(bloom_index(lvl) for lvl in declared)
    min_declared = min(bloom_index(lvl) for lvl in declared)
    has_low_only_cue = any(cue in norm_txt for cue in _LOW_ORDER_ONLY_CUES)

    # Check whether any declared level or adjacent level (tolerance ±1 for higher-order verbs) matches
    verb_hits = [
        bloom_index(lvl)
        for lvl in BLOOM_LEVELS
        if any(re.search(rf"\b{re.escape(v)}\b", norm_txt) for v in BLOOM_VERBS[lvl])
    ]

    if max_declared >= 3:  # Phân tích / Đánh giá / Sáng tạo
        if has_low_only_cue and not any(h >= 3 for h in verb_hits):
            return (
                False,
                f"Nhãn '{'/'.join(declared)}' nhưng nội dung chỉ mang tính ghi nhớ/điền khuyết/chép lại (Bloom washing).",
            )
        if verb_hits and max(verb_hits) <= 1:
            found_names = "/".join(BLOOM_LEVELS[h] for h in sorted(set(verb_hits)))
            return (
                False,
                f"Nhãn '{'/'.join(declared)}' chưa khớp động từ hành động trong nội dung (chỉ thấy dấu hiệu mức {found_names}).",
            )
        if not verb_hits:
            return (
                False,
                f"Nhãn '{'/'.join(declared)}' thiếu động từ hành động bậc cao (vd: phân tích, sửa lỗi, kiểm thử biên, đánh giá, thiết kế, cải tiến).",
            )

    if min_declared >= 2 and verb_hits and max(verb_hits) == 0 and len(norm_txt) < 120:
        return (
            False,
            f"Nhãn '{'/'.join(declared)}' nhưng đề bài quá ngắn và chỉ mang tính nhận biết/liệt kê.",
        )

    return True, None


def _js_divergence_base2(p: Sequence[float], q: Sequence[float]) -> float:
    eps = 1e-12
    p_sum = sum(p) or 1.0
    q_sum = sum(q) or 1.0
    pn = [max(0.0, x) / p_sum for x in p]
    qn = [max(0.0, x) / q_sum for x in q]
    mn = [(a + b) * 0.5 for a, b in zip(pn, qn, strict=True)]

    def _kl(a: Sequence[float], b: Sequence[float]) -> float:
        total = 0.0
        for ai, bi in zip(a, b, strict=True):
            if ai > eps:
                total += ai * math.log2(ai / max(bi, eps))
        return total

    return max(0.0, min(1.0, 0.5 * _kl(pn, mn) + 0.5 * _kl(qn, mn)))


def analyze_plan_bloom(
    plan: LessonPlan5512,
    request: LessonRequest,
    expected_yccd_blooms: Sequence[str] = (),
) -> BloomMetrics:
    """Tính đầy đủ 4 chỉ số Bloom trên toàn bộ kế hoạch bài dạy và 3 phiếu học tập."""
    target = compute_target_bloom_distribution(
        request.basic_ratio,
        request.standard_ratio,
        request.advanced_ratio,
        request.scope_mode,
    )

    counts = dict.fromkeys(BLOOM_LEVELS, 0.0)
    covered_levels: set[str] = set()
    issues: list[str] = []

    # 1. Hoạt động dạy học (trọng số theo số phút)
    act_avg_ranks: list[float] = []
    consistency_checks: list[bool] = []
    for act in plan.activities:
        weight = float(max(1, act.duration_minutes))
        declared = parse_bloom_labels(act.bloom_levels) or default_activity_blooms(
            act.activity_name, request.basic_ratio, request.advanced_ratio
        )
        per_lvl = weight / len(declared)
        for lvl in declared:
            counts[lvl] += per_lvl
            covered_levels.add(lvl)
        act_avg_ranks.append(sum(bloom_index(lvl) for lvl in declared) / len(declared))
        act_text = " ".join(filter(None, [act.goal, act.content, act.expected_product, act.step1_transfer]))
        if act.bloom_levels:
            ok, msg = check_verb_consistency(act_text, declared)
            consistency_checks.append(ok)
            if not ok and msg:
                issues.append(f"Hoạt động '{act.activity_name}': {msg}")

    # 2. Phiếu học tập phân hóa (trọng số theo tỉ lệ học sinh lớp học!)
    tier_weights = {
        "co ban": max(0.05, request.basic_ratio),
        "dat chuan": max(0.05, request.standard_ratio),
        "nang cao": max(0.05, request.advanced_ratio),
    }
    ws_total_weight = max(15.0, float(request.target_minutes) * 0.6)
    tier_ranks: dict[str, float] = {}
    for ws in plan.worksheets:
        t_key = canonical_tier(ws.tier or "")
        declared = parse_bloom_labels(ws.bloom_level)
        if not declared:
            consistency_checks.append(False)
            issues.append(f"Phiếu '{ws.tier}': không xác định được bậc Bloom ('{ws.bloom_level}').")
            continue
        w = ws_total_weight * tier_weights.get(t_key or "", 0.33)
        for lvl in declared:
            counts[lvl] += w / len(declared)
            covered_levels.add(lvl)
        if t_key:
            tier_ranks[t_key] = sum(bloom_index(lvl) for lvl in declared) / len(declared)
        ws_text = " ".join(filter(None, [ws.prompt_text, " ".join(ws.hints), " ".join(ws.rubric)]))
        ok, msg = check_verb_consistency(ws_text, declared)
        consistency_checks.append(ok)
        if not ok and msg:
            issues.append(f"Phiếu '{ws.tier}': {msg}")

    total_mass = sum(counts.values()) or 1.0
    actual = {lvl: round(counts[lvl] / total_mass, 4) for lvl in BLOOM_LEVELS}
    diff = round(1.0 - sum(actual.values()), 4)
    if diff != 0:
        max_lvl = max(BLOOM_LEVELS, key=lambda l: actual[l])
        actual[max_lvl] = round(actual[max_lvl] + diff, 4)

    # Metric 1: Bloom Alignment (1 - sqrt(JSD_base2))
    jsd = _js_divergence_base2(
        [actual[l] for l in BLOOM_LEVELS],
        [target[l] for l in BLOOM_LEVELS],
    )
    alignment = round(max(0.0, min(1.0, 1.0 - math.sqrt(jsd))), 4)

    # Metric 2: Bloom Coverage vs expected YCCĐ Bloom levels
    expected_set = set(parse_bloom_labels(list(expected_yccd_blooms)))
    if expected_set:
        coverage = round(len(expected_set & covered_levels) / len(expected_set), 4)
        missing_b = [l for l in BLOOM_LEVELS if l in expected_set and l not in covered_levels]
        if missing_b:
            issues.append(f"Thiếu bậc Bloom theo YCCĐ của bài: {', '.join(missing_b)}.")
    else:
        coverage = round(min(1.0, len(covered_levels) / 3.0), 4)

    # Metric 3: Bloom Progression (activities non-decreasing + worksheets strictly increasing)
    prog_checks: list[float] = []
    if len(act_avg_ranks) >= 2:
        for a, b in zip(act_avg_ranks, act_avg_ranks[1:], strict=False):
            prog_checks.append(1.0 if b + 0.05 >= a else 0.0)
    ordered_tiers = [tier_ranks[t] for t in ("co ban", "dat chuan", "nang cao") if t in tier_ranks]
    if len(ordered_tiers) >= 2:
        for a, b in zip(ordered_tiers, ordered_tiers[1:], strict=False):
            prog_checks.append(1.0 if b > a else 0.0)
    progression = round(sum(prog_checks) / len(prog_checks), 4) if prog_checks else 0.0
    if progression < 1.0:
        issues.append("Độ tăng tiến bậc Bloom chưa chặt (kiểm tra lại HĐ1→HĐ4 và Phiếu Cơ bản < Đạt chuẩn < Nâng cao).")

    # Metric 4: Verb consistency
    verb_consistency = (
        round(sum(1.0 for ok in consistency_checks if ok) / len(consistency_checks), 4)
        if consistency_checks
        else 1.0
    )

    return BloomMetrics(
        target_distribution=target,
        actual_distribution=actual,
        bloom_coverage=coverage,
        bloom_alignment=alignment,
        bloom_progression=progression,
        bloom_verb_consistency=verb_consistency,
        issues=issues,
    )


__all__ = [
    "BLOOM_LEVELS",
    "BLOOM_TO_GDPT2018",
    "BLOOM_VERBS",
    "analyze_plan_bloom",
    "bloom_index",
    "check_verb_consistency",
    "compute_target_bloom_distribution",
    "default_activity_blooms",
    "infer_bloom_from_text",
    "parse_bloom_labels",
]

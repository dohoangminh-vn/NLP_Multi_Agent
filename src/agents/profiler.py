"""Class & Bloom Profiler – ánh xạ hồ sơ lớp -> vector phân bố Bloom mục tiêu, năng lực Tin học, khung phút.

Tất định (không gọi LLM) để chạy song song với Retriever và luôn ổn định khi đánh giá.
Đầu ra ghi vào `AgentState.bloom_matrix_json` (chuỗi JSON).
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Dict, List

from src.schemas import LessonRequest
from src.tools.ast_guard import ROOT, _get
from src.tools.bloom_metrics import (
    BLOOM_LEVELS,
    BLOOM_TO_GDPT2018,
    compute_target_bloom_distribution,
    default_activity_blooms,
)

ACTIVITIES = ["Khởi động", "Hình thành kiến thức", "Luyện tập", "Vận dụng"]
TAXONOMY_PATH = ROOT / "data" / "yccd_taxonomy.json"

# Khung phút chuẩn theo chế độ tiết (tổng đúng 45/90)
BASE_MINUTES: Dict[str, List[int]] = {
    "45m_theory": [5, 20, 12, 8],
    "45m_practice": [5, 10, 20, 10],
    "90m_full": [10, 30, 32, 18],
}

# Năng lực đặc thù Tin học – Chương trình GDPT 2018 môn Tin học
CS_COMPETENCIES = {
    "NLa": "Sử dụng và quản lí các phương tiện công nghệ thông tin và truyền thông",
    "NLb": "Ứng xử phù hợp trong môi trường số",
    "NLc": "Giải quyết vấn đề với sự hỗ trợ của công nghệ thông tin và truyền thông",
    "NLd": "Ứng dụng công nghệ thông tin và truyền thông trong học và tự học",
    "NLe": "Hợp tác trong môi trường số",
}

TIERS = [
    {
        "tier": "Cơ bản",
        "bloom": ["Nhớ", "Hiểu"],
        "competencies": ["NLa", "NLc"],
        "task_types": ["Đọc hiểu code", "Lập bảng trace giá trị biến", "Điền khuyết 1–2 dòng (___)"],
        "support": "Có code mẫu, gợi ý từng bước, ví dụ input/output cụ thể",
    },
    {
        "tier": "Đạt chuẩn",
        "bloom": ["Vận dụng"],
        "competencies": ["NLc"],
        "task_types": ["Tự viết chương trình giải bài toán chuẩn SGK"],
        "support": "Có đặc tả input/output và 1 ví dụ",
    },
    {
        "tier": "Nâng cao",
        "bloom": ["Phân tích", "Sáng tạo"],
        "competencies": ["NLc", "NLd"],
        "task_types": ["Xử lí trường hợp biên", "Tìm và sửa lỗi lôgic", "Cải tiến thuật toán trong phạm vi bài"],
        "support": "Chỉ nêu yêu cầu, HS tự thiết kế test",
    },
]


@lru_cache(maxsize=1)
def _load_taxonomy_lessons() -> dict[int, dict]:
    if not TAXONOMY_PATH.is_file():
        return {}
    raw = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
    return {int(row["bai_so"]): row for row in raw.get("lessons", [])}


def load_lesson_yccd_meta(bai_so: int) -> dict:
    """Trả về danh sách YCCĐ đầy đủ (kèm bloom_levels và competency_codes) cho bài học."""
    row = _load_taxonomy_lessons().get(int(bai_so))
    if not row:
        return {"items": [], "bloom_levels": [], "competency_codes": []}
    items = row.get("yccd_items", [])
    blooms: list[str] = []
    comps: list[str] = []
    for item in items:
        for b in item.get("bloom_levels", []):
            if b not in blooms:
                blooms.append(b)
        for c in item.get("competency_codes", []):
            if c not in comps:
                comps.append(c)
    ordered_blooms = [b for b in BLOOM_LEVELS if b in blooms]
    return {"items": items, "bloom_levels": ordered_blooms, "competency_codes": comps}


def load_yccd_items(bai_so: int) -> List[dict]:
    """Đọc danh sách YCCĐ dạng {code, text, keywords} trực tiếp từ data/yccd_taxonomy.json (không phụ thuộc RAG nặng)."""
    row = _load_taxonomy_lessons().get(int(bai_so))
    if not row:
        return []
    return [
        {
            "code": str(item.get("yccd_id") or ""),
            "text": str(item.get("description") or ""),
            "keywords": list(item.get("keywords") or []),
        }
        for item in (row.get("yccd_items") or [])
    ]


def target_minutes_for(scope_mode: str) -> int:
    return 90 if scope_mode == "90m_full" else 45


def allocate_minutes(request: LessonRequest) -> List[int]:
    minutes = list(BASE_MINUTES.get(request.scope_mode, BASE_MINUTES["45m_theory"]))
    shift = 3 if request.target_minutes >= 90 else 2
    if request.basic_ratio >= 0.45 and minutes[3] - shift >= 5:
        minutes[1] += shift
        minutes[3] -= shift
    elif request.advanced_ratio >= 0.35 and minutes[1] - shift >= 8:
        minutes[1] -= shift
        minutes[3] += shift
    diff = request.target_minutes - sum(minutes)
    minutes[2] += diff
    return minutes


def normalize_ratios(request: LessonRequest) -> List[float]:
    r = [max(0.0, request.basic_ratio), max(0.0, request.standard_ratio), max(0.0, request.advanced_ratio)]
    s = sum(r) or 1.0
    return [round(x / s, 4) for x in r]


def build_profile(request: LessonRequest) -> dict:
    ratios = normalize_ratios(request)
    minutes = allocate_minutes(request)
    target_bloom = compute_target_bloom_distribution(
        ratios[0], ratios[1], ratios[2], request.scope_mode
    )
    yccd_meta = load_lesson_yccd_meta(request.target_bai) if request.lesson_mode == "programming" else {
        "items": [], "bloom_levels": ["Nhớ", "Hiểu", "Vận dụng", "Phân tích"], "competency_codes": ["NLa", "NLc"],
    }
    tiers = []
    for t, ratio in zip(TIERS, ratios):
        task_types = t["task_types"] if request.lesson_mode == "programming" else [
            "Đọc hiểu & điền khuyết khái niệm" if t["tier"] == "Cơ bản"
            else "Giải thích & áp dụng tình huống thực tế" if t["tier"] == "Đạt chuẩn"
            else "Phân tích, phản biện và đề xuất giải pháp mới"
        ]
        tiers.append({
            **t,
            "task_types": task_types,
            "ratio": ratio,
            "competency_text": [f"{c}: {CS_COMPETENCIES[c]}" for c in t["competencies"]],
        })
    dominant = max(range(3), key=lambda i: ratios[i])
    emphasis = [
        "Lớp nhiều HS cần hỗ trợ: tăng ví dụ mẫu, bảng trace, làm mẫu trước khi giao bài.",
        "Lớp đại trà: cân bằng giữa làm mẫu và tự luyện tập.",
        "Lớp khá giỏi: rút ngắn làm mẫu, tăng bài toán mở, phân tích trường hợp biên và sáng tạo.",
    ][dominant]
    top_blooms = sorted(target_bloom.items(), key=lambda kv: kv[1], reverse=True)[:3]
    bloom_guidance = (
        "Trọng tâm Bloom của lớp: "
        + ", ".join(f"{k} ({v:.0%} · {BLOOM_TO_GDPT2018[k]})" for k, v in top_blooms)
        + "."
    )
    lab = request.lab_constraints or ""
    lab_notes = []
    if "2 HS" in lab or "2 hs" in lab.lower():
        lab_notes.append("2 HS/1 máy: tổ chức theo cặp (1 HS gõ, 1 HS kiểm tra), đổi vai giữa các phiếu.")
    if "không" in lab.lower() and "máy chiếu" in lab.lower():
        lab_notes.append("Không có máy chiếu: in sẵn học liệu mẫu trên phiếu, GV viết bảng.")
    activity_blooms = [
        default_activity_blooms(act, ratios[0], ratios[2]) for act in ACTIVITIES
    ]
    return {
        "target_bai": request.target_bai,
        "scope_mode": request.scope_mode,
        "lesson_mode": request.lesson_mode,
        "target_minutes": request.target_minutes,
        "class_profile_name": request.class_profile_name,
        "activities": [
            {"activity": a, "minutes": m, "bloom_levels": b}
            for a, m, b in zip(ACTIVITIES, minutes, activity_blooms)
        ],
        "tiers": tiers,
        "target_bloom_distribution": target_bloom,
        "expected_yccd_blooms": yccd_meta["bloom_levels"],
        "expected_competencies": yccd_meta["competency_codes"],
        "bloom_guidance": bloom_guidance,
        "emphasis": emphasis,
        "lab_notes": lab_notes,
        "general_competencies": ["Tự chủ và tự học", "Giao tiếp và hợp tác", "Giải quyết vấn đề và sáng tạo"],
        "qualities": ["Chăm chỉ", "Trách nhiệm", "Trung thực"],
    }


class ClassProfiler:
    """Node LangGraph: state -> {"bloom_matrix_json": str}."""

    def __call__(self, state) -> dict:
        req = _get(state, "request")
        if isinstance(req, dict):
            req = LessonRequest.model_validate(req)
        return {"bloom_matrix_json": json.dumps(build_profile(req), ensure_ascii=False)}

"""Curriculum Retriever (TV2) – node truy xuất + Document Grader + Query Rewriter.

1. Sinh truy vấn từ yêu cầu: tên bài + từng YCCĐ + "ví dụ"/"luyện tập" (đa truy vấn).
2. Hybrid Search lọc cứng bai_so <= target_bai, gộp kết quả (RRF theo truy vấn), khử trùng lặp.
3. Grader (tất định): đủ chunk của bài mục tiêu? có lí thuyết/ví dụ? có bài tập? mỗi YCCĐ có chunk phủ?
4. Thiếu → Query Rewriter (LLM nếu có, không thì mở rộng từ khoá theo bài) và truy hồi lại (≤ 2 lần).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from src.rag.hybrid_search import HybridSearcher, SearchHit
from src.schemas import LessonRequest, SourceCitation
from src.tools.ast_guard import SyllabusRules, _get
from src.rag.ingest import load_yccd
from src.utils.llm import LLMClient, extract_json

MAX_REWRITES = 2


@dataclass
class GradeResult:
    ok: bool
    missing: List[str] = field(default_factory=list)


class CurriculumRetriever:
    def __init__(self, searcher: Optional[HybridSearcher] = None, llm: Optional[LLMClient] = None,
                 top_n: int = 10, per_query_k: int = 5, yccd_loader=load_yccd,
                 source_quota: Optional[Dict[str, int]] = None):
        self._searcher = searcher
        # Hạn mức nguồn bổ trợ cho bài mục tiêu (corpus TV2): bài tập SBT + YCCĐ Chương trình 2018
        self.source_quota = {"sbt": 2, "ct2018": 1} if source_quota is None else source_quota
        self.llm = llm
        self.top_n = top_n
        self.k = per_query_k
        self.yccd_loader = yccd_loader
        self.rules = SyllabusRules.load()
        self.last_meta: dict = {}

    @property
    def searcher(self) -> HybridSearcher:
        if self._searcher is None:  # nạp lười: chỉ dựng index khi cần
            self._searcher = HybridSearcher()
        return self._searcher

    # ---------------- truy vấn ----------------

    def base_queries(self, req: LessonRequest) -> List[str]:
        lesson = self.rules.lesson(req.target_bai) or {}
        topic = req.topic_name or lesson.get("title", "")
        qs = [topic, f"{topic} ví dụ", f"{topic} thực hành luyện tập"]
        qs += [y["text"] for y in self.yccd_loader(req.target_bai)]
        return [q for q in qs if q]

    def rewrite(self, req: LessonRequest, missing: List[str]) -> List[str]:
        lesson = self.rules.lesson(req.target_bai) or {}
        if self.llm is not None:
            prompt = (
                f"Bài {req.target_bai} – {lesson.get('title', '')} (SGK Tin học 10 KNTT). Truy hồi còn thiếu: {', '.join(missing)}.\n"
                "Viết 3 truy vấn tìm kiếm ngắn bằng tiếng Việt (dùng đúng thuật ngữ SGK) để bổ sung. "
                'Trả JSON: {"queries": ["...", "...", "..."]}'
            )
            try:
                data = extract_json(self.llm.complete("Bạn là trợ lý tìm kiếm học liệu.", prompt).text) or {}
                qs = [str(q) for q in data.get("queries", []) if q]
                if qs:
                    return qs[:3]
            except Exception:
                pass
        summary = lesson.get("summary", "")
        return [f"{lesson.get('title', '')} {m}" for m in missing] + ([summary] if summary else [])

    # ---------------- grader ----------------

    def grade(self, req: LessonRequest, hits: List[SearchHit]) -> GradeResult:
        own = [h for h in hits if h.chunk.bai_so == req.target_bai]
        missing = []
        if len(own) < 3:
            missing.append("nội dung của chính bài học")
        if not any(h.chunk.loai_noi_dung in ("ly_thuyet", "vi_du") for h in own):
            missing.append("lí thuyết và ví dụ")
        if not any(h.chunk.loai_noi_dung == "bai_tap" for h in own):
            missing.append("bài tập luyện tập/vận dụng")
        text = " ".join(h.chunk.text.lower() for h in own)
        for y in self.yccd_loader(req.target_bai):
            keywords = [k.lower() for k in y.get("keywords") or [] if k]
            if keywords:  # taxonomy TV2 có từ khoá → đủ nếu ngữ cảnh chứa ít nhất 1 từ khoá
                covered = any(k in text for k in keywords)
            else:
                words = [w for w in y["text"].lower().replace(".", " ").split() if len(w) > 3]
                covered = not words or sum(w in text for w in words) / len(words) >= 0.5
            if not covered:
                missing.append(f"YCCĐ {y['code']}")
        return GradeResult(ok=not missing, missing=missing)

    # ---------------- chạy ----------------

    def _search_many(self, queries: List[str], bai: int, scores: Dict[str, float], store: Dict[str, SearchHit]) -> None:
        for q in queries:
            for h in self.searcher.search(q, bai, k=self.k):
                cid = h.chunk.chunk_id
                scores[cid] = scores.get(cid, 0.0) + 1.0 / (60 + h.rank)
                store.setdefault(cid, h)

    def retrieve_hits(self, req: LessonRequest) -> List[SearchHit]:
        scores: Dict[str, float] = {}
        store: Dict[str, SearchHit] = {}
        queries = self.base_queries(req)
        self._search_many(queries, req.target_bai, scores, store)
        extra = self._source_hits(req, queries)
        rewrites, grade = 0, None
        while True:
            ranked = sorted(store.values(), key=lambda h: scores[h.chunk.chunk_id], reverse=True)
            # SGK của bài mục tiêu là chính; thêm nguồn bổ trợ (SBT, CT 2018) của CÙNG bài theo hạn mức;
            # giữ tối đa 2 chunk kế thừa từ bài trước
            extra_ids = {h.chunk.chunk_id for h in extra}
            own = [h for h in ranked if h.chunk.bai_so == req.target_bai and h.chunk.chunk_id not in extra_ids
                   and h.chunk.doc_type not in self.source_quota]
            prev = [h for h in ranked if h.chunk.bai_so < req.target_bai][:2]
            top = (own[: max(3, self.top_n - len(prev) - len(extra))] + extra + prev)[: self.top_n]
            grade = self.grade(req, top)
            if grade.ok or rewrites >= MAX_REWRITES:
                break
            rewrites += 1
            new_q = self.rewrite(req, grade.missing)
            queries += new_q
            self._search_many(new_q, req.target_bai, scores, store)
        assert all(h.chunk.bai_so <= req.target_bai for h in top), "Lọt chunk vượt bài!"
        self.last_meta = {"rewrites": rewrites, "queries": queries, "grade_ok": grade.ok, "missing": grade.missing}
        return top

    def _source_hits(self, req: LessonRequest, queries: List[str]) -> List[SearchHit]:
        """Với mỗi nguồn bổ trợ có trong corpus, lấy chunk CỦA CHÍNH BÀI mục tiêu khớp truy vấn nhất."""
        out: List[SearchHit] = []
        have = {c.doc_type for c in self.searcher.chunks}
        for doc_type, n in self.source_quota.items():
            if n <= 0 or doc_type not in have:
                continue
            best: Dict[str, tuple] = {}
            for q in queries:
                for h in self.searcher.search(q, req.target_bai, k=10, doc_types=[doc_type]):
                    if h.chunk.bai_so != req.target_bai:
                        continue
                    cid = h.chunk.chunk_id
                    rr = 1.0 / (60 + h.rank)
                    best[cid] = (best.get(cid, (0.0, h))[0] + rr, h)
            # SBT: ưu tiên ĐỀ bài tập (dùng cho hoạt động Luyện tập) hơn phần đáp án
            def is_answer(h):
                return "answers" in h.chunk.chunk_id or h.chunk.muc.lower().startswith("đáp án")
            out += [h for _, h in sorted(best.values(), key=lambda t: (not is_answer(t[1]), t[0]), reverse=True)[:n]]
        return out

    def retrieve(self, request: LessonRequest) -> List[SourceCitation]:
        return [SourceCitation.model_validate(h.to_citation()) for h in self.retrieve_hits(request)]

    def __call__(self, state) -> dict:
        req = _get(state, "request")
        req = LessonRequest.model_validate(req) if isinstance(req, dict) else req
        return {"retrieved_chunks": self.retrieve(req), "retrieval_meta": json.dumps(self.last_meta, ensure_ascii=False)}


_SHARED: Optional[CurriculumRetriever] = None


def build_benchmark_retriever() -> CurriculumRetriever:
    """Factory cho `eval/run_benchmark.py --retriever src.agents.retriever:build_benchmark_retriever`."""
    global _SHARED
    if _SHARED is None:
        _SHARED = CurriculumRetriever()
    return _SHARED

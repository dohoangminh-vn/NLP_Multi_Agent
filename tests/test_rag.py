"""Tầng dữ liệu & Hybrid RAG (TV2)."""

import json

import pytest

from src.rag.ingest import CHUNKS_PATH, SGK_OBJECTIVES_PATH, TV2_CHUNKS_PATH, load_chunks, load_yccd
from src.tools.ast_guard import ROOT

pytestmark = pytest.mark.skipif(not CHUNKS_PATH.exists(), reason="Chưa chạy python -m src.rag.ingest")
needs_tv2 = pytest.mark.skipif(not TV2_CHUNKS_PATH.exists(), reason="Chưa có corpus TV2 (data/processed/chunks.jsonl)")
TYPES = {"ly_thuyet", "vi_du", "bai_tap", "yccd"}


def _rules_pages():
    rules = json.loads((ROOT / "data" / "syllabus_rules.json").read_text(encoding="utf-8"))
    return {l["bai"]: l["sgk_pages"] for l in rules["lessons"]}


def test_sgk_pipeline_chunks_clean():
    chunks = load_chunks(corpus="sgk")
    assert len(chunks) > 150
    assert {c.bai_so for c in chunks} == set(range(16, 30))
    for c in chunks:
        assert c.doc_type == "sgk" and c.page_number > 0 and c.muc and c.loai_noi_dung in TYPES
        assert "ﬂ" not in c.text and "ﬁ" not in c.text and "/dslash" not in c.text
    text = " ".join(c.text for c in chunks)
    assert "Lệnh range(n) trả lại vùng giá trị" in text and "float(" in text  # tiếng Việt + code đọc đúng


@needs_tv2
def test_tv2_corpus_matches_tv2_verification_report():
    """Corpus TV2 nạp đủ, khớp số liệu chính TV2 công bố trong index_verification.json."""
    report = json.loads((ROOT / "data" / "processed" / "index_verification.json").read_text(encoding="utf-8"))
    chunks = load_chunks(corpus="tv2")
    assert len(chunks) == report["chunk_count"]
    counts = {}
    for c in chunks:
        counts[c.doc_type] = counts.get(c.doc_type, 0) + 1
        assert c.loai_noi_dung in TYPES and c.text and 16 <= c.bai_so <= 29
        assert "ﬂ" not in c.text and "ﬁ" not in c.text
    assert counts == report["counts_by_source"]
    assert len({c.chunk_id for c in chunks}) == len(chunks)


@needs_tv2
def test_tv2_pdf_pages_converted_to_printed_pages():
    """TV2 lưu TRANG PDF; nhánh khanh dùng TRANG IN (giống trích dẫn GV đối chiếu trên sách)."""
    rng = _rules_pages()
    for c in load_chunks(corpus="tv2"):
        if c.doc_type == "sgk":
            lo, hi = rng[c.bai_so]
            assert lo <= c.page_number <= hi and c.pdf_page == c.page_number + 1
        elif c.doc_type == "sbt":
            assert c.pdf_page == c.page_number + 1 and 34 <= c.page_number <= 130
        else:  # CT 2018: trang PDF 983 = trang in 45 (data/ct2018_lesson_mapping.json)
            assert (c.pdf_page, c.page_number) == (983, 45) and c.yccd_ids


def test_sgk_pipeline_pages_within_lesson_range():
    rng = _rules_pages()
    for c in load_chunks(corpus="sgk"):
        lo, hi = rng[c.bai_so]
        assert lo <= c.page_number <= hi


def test_yccd_taxonomy_every_lesson():
    for bai in range(16, 30):
        items = load_yccd(bai)
        assert items, f"Bài {bai} không có YCCĐ"
        assert all(i["code"].startswith(f"F10.B{bai}.") and i["text"] for i in items)
    # nguồn dự phòng trích từ SGK vẫn đúng nguyên văn
    sgk = load_yccd(20, SGK_OBJECTIVES_PATH)
    assert sgk[0]["text"] == "Biết được ý nghĩa của vùng giá trị tạo bởi lệnh range()."


@needs_tv2
def test_yccd_taxonomy_is_tv2_tt32_with_keywords():
    items = load_yccd(20)
    assert [i["code"] for i in items] == ["F10.B20.YC1", "F10.B20.YC2"]
    assert all(i["keywords"] for i in items)


@pytest.fixture(scope="module")
def searcher():
    from src.rag.hybrid_search import HybridSearcher

    return HybridSearcher()


@pytest.mark.parametrize("bai", [16, 19, 22, 25, 29])
def test_no_future_lesson_leak(searcher, bai):
    for q in ["hàm def return", "danh sách append", "xâu kí tự split", "lệnh while", "lỗi chương trình"]:
        for mode in ("bm25", "dense", "hybrid"):
            assert all(h.chunk.bai_so <= bai for h in searcher.search(q, bai, k=10, mode=mode))


def test_retrieval_quality_threshold():
    from eval.retrieval_eval import QUERIES, evaluate
    from src.rag.hybrid_search import HybridSearcher

    queries = json.loads(QUERIES.read_text(encoding="utf-8"))["queries"]
    res = evaluate(HybridSearcher(), queries, "hybrid", True)
    assert res["leaks"] == 0
    assert res["recall_at_5"] >= 0.85 and res["hit_at_5"] >= 0.9


def test_curriculum_retriever_grades_and_filters():
    from src.agents.retriever import CurriculumRetriever
    from src.schemas import LessonRequest

    r = CurriculumRetriever()
    cs = r.retrieve(LessonRequest(target_bai=22, topic_name="Kiểu dữ liệu danh sách"))
    assert cs and all(c.bai_so <= 22 for c in cs)
    assert sum(c.bai_so == 22 for c in cs) >= 3
    assert r.last_meta["grade_ok"]


def test_font_map_committed():
    m = json.loads((ROOT / "data" / "processed" / "font_maps" / "sgk-tin-hoc-10-kntt.json").read_text(encoding="utf-8"))
    assert m["ArialMT"]["55"] == "T"  # GID 55 = 'T' (Arial)


@needs_tv2
@pytest.mark.parametrize("bai", [17, 20, 22, 25, 28])
def test_retriever_uses_all_tv2_sources(bai):
    """Corpus TV2: giáo án nhận cả SGK (chính), bài tập SBT và YCCĐ CT 2018 của CHÍNH bài đó."""
    from src.agents.retriever import CurriculumRetriever
    from src.schemas import LessonRequest
    from src.tools.ast_guard import SyllabusRules

    r = CurriculumRetriever()
    cs = r.retrieve(LessonRequest(target_bai=bai, topic_name=SyllabusRules.load().lesson(bai)["title"]))
    assert all(c.bai_so <= bai for c in cs)
    own = [c for c in cs if c.bai_so == bai]
    assert sum("SGK" in c.doc_name for c in own) >= 3
    sbt = [c for c in own if "SBT" in c.doc_name]
    assert sbt and all(c.section_title.startswith("Bài tập") for c in sbt)  # đề bài, không phải đáp án
    assert any("Chương trình GDPT 2018" in c.doc_name for c in own)


def test_hybrid_search_reports_index_embedding_fallback(tmp_path, monkeypatch):
    import src.rag.ingest as ingest
    import src.rag.hybrid_search as hybrid
    from src.rag.ingest import VnTokenizer, chunks_fingerprint, load_chunks

    chunks = load_chunks(corpus="sgk")[:4]
    tokenizer = VnTokenizer()
    monkeypatch.setattr(ingest, "INDEX_DIR", tmp_path)
    monkeypatch.setattr(hybrid, "INDEX_DIR", tmp_path)

    meta = {
        "fingerprint": chunks_fingerprint(chunks),
        "n_chunks": len(chunks),
        "tokenizer": tokenizer.name,
        "embedder": "bkai-foundation-models/vietnamese-bi-encoder",
    }
    tokens = [tokenizer(hybrid.index_text(c)) for c in chunks]
    (tmp_path / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (tmp_path / "bm25_tokens.json").write_text(
        json.dumps({"fingerprint": meta["fingerprint"], "n_chunks": len(chunks),
                    "tokenizer": tokenizer.name, "tokens": tokens}),
        encoding="utf-8",
    )

    searcher = hybrid.HybridSearcher(chunks=chunks)
    assert searcher.embedding_backend == "char-ngram-tfidf"
    assert searcher.index_expected_embedder == "bkai-foundation-models/vietnamese-bi-encoder"
    assert searcher.embedding_mismatch is True
    assert searcher.dense_index_loaded is False
    assert "runtime uses" in searcher.embedding_warning

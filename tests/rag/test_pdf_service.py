"""Tests for multimodal PDFDocumentService: mojibake detection, valid/corrupt PDFs, corpus inspection."""

from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfWriter

from src.rag.pdf_service import LOCAL_SGK_PDF, PDFDocumentService, detect_mojibake_ratio


def _make_blank_pdf_bytes() -> bytes:
    import io

    writer = PdfWriter()
    writer.add_blank_page(width=400, height=600)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_detect_mojibake_clean_vs_garbled():
    clean = "Bài 20: Câu lệnh lặp for trong Python. Sử dụng hàm range(n) để lặp n lần."
    garbled = "Ӄ ѭ ӧ ҳ ҹ ӳ ӟ ӝ ӫ ӭ &kXKӓL 7LQ KӑF 10"
    assert detect_mojibake_ratio(clean) < 0.01
    assert detect_mojibake_ratio(garbled) > 0.25


def test_ingest_blank_pdf_warns_without_crash(tmp_path: Path):
    svc = PDFDocumentService(base_dir=tmp_path)
    summary = svc.ingest_uploaded_pdf(_make_blank_pdf_bytes(), "empty_scan.pdf", title="Scan Test")
    assert summary.page_count == 1
    assert summary.text_chunks_count == 0
    assert summary.warnings
    assert len(svc.list_materials()) >= 4
    assert svc.delete_material(summary.material_id) is True
    assert svc.delete_material(summary.material_id) is False


def test_ingest_corrupt_pdf_raises_value_error(tmp_path: Path):
    svc = PDFDocumentService(base_dir=tmp_path)
    with pytest.raises(ValueError):
        svc.ingest_uploaded_pdf(b"not a real pdf", "broken.pdf")
    with pytest.raises(ValueError):
        svc.ingest_uploaded_pdf(b"abc", "notes.txt")


def test_local_sgk_proof_pdf_flags_mojibake():
    if not LOCAL_SGK_PDF.is_file():
        pytest.skip("Local SGK proof PDF not present")
    from pypdf import PdfReader

    reader = PdfReader(str(LOCAL_SGK_PDF))
    sample = (reader.pages[3].extract_text() or "") + "\n" + (reader.pages[4].extract_text() or "")
    assert detect_mojibake_ratio(sample) >= 0.03


def test_inspect_lesson_corpus_bai20():
    svc = PDFDocumentService()
    info = svc.inspect_lesson_corpus(20)
    assert info["bai_so"] == 20
    assert info["text_chunks_count"] > 0
    assert info["figures_count"] >= 1
    assert info["yccd_items"]
    assert info["scope_summary"]

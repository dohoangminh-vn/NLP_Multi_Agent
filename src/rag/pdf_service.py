"""Multimodal PDF Processing & Materials Service (Text + Tables/Code + Figures + Corpus Inspector).

Uses pypdf + Pillow as the zero-extra-dependency baseline, detects broken PDF font encodings
(mojibake, e.g. publisher proof PDFs), filters tiny decorative images, persists chunks/figures
under data/uploads/, and provides live inspection for the built-in CS 10 KNTT corpus.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image
from pydantic import BaseModel, Field
from pypdf import PdfReader
from rank_bm25 import BM25L

from src.rag.taxonomy import TaxonomyRepository
from src.schemas import SourceCitation
from src.tools.ast_guard import ROOT, SyllabusRules, scope_summary

UPLOADS_DIR = ROOT / "data" / "uploads"
MATERIALS_INDEX = UPLOADS_DIR / "materials.json"
CHUNKS_DIR = UPLOADS_DIR / "chunks"
UPLOAD_FIGURES_DIR = UPLOADS_DIR / "figures"

GROUPED_CHUNKS_PATH = ROOT / "data" / "processed" / "chunks_grouped.jsonl"
FIGURE_CHUNKS_PATH = ROOT / "data" / "processed" / "figure_chunks.jsonl"
TAXONOMY_PATH = ROOT / "data" / "yccd_taxonomy.json"
LOCAL_SGK_PDF = ROOT / "books" / "sgk-tin-hoc-10-kntt.pdf"

TOKEN_RE = re.compile(r"\w+", re.UNICODE)
MIN_FIGURE_W = 120
MIN_FIGURE_H = 80
MOJIBAKE_WARN_THRESHOLD = 0.03

# Vietnamese + standard ASCII + common typography punctuation allowed in clean text
_VIET_ALLOWED_EXT = set(
    "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợ"
    "ùúủũụưừứửữựỳýỷỹỵđ"
    "ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢ"
    "ÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ"
    "–—•·…“”‘’„‟«»≤≥≠±×÷→←↔✓✗°§¶"
)


class PDFExtractionSummary(BaseModel):
    material_id: str
    filename: str
    title: str
    category: str = "Tài liệu giáo viên"
    lesson_mode: str = "general"
    page_count: int = 0
    text_chunks_count: int = 0
    figures_count: int = 0
    tables_count: int = 0
    mojibake_ratio: float = 0.0
    encoding_warning: bool = False
    warnings: list[str] = Field(default_factory=list)
    created_at: str = ""
    source_type: str = "upload"


def detect_mojibake_ratio(text: str) -> float:
    """Measure ratio of unexpected glyph/encoding artifacts relative to non-whitespace chars."""
    chars = [ch for ch in (text or "") if not ch.isspace()]
    if not chars:
        return 0.0
    bad = 0
    for ch in chars:
        code = ord(ch)
        if code < 128:
            continue
        if ch in _VIET_ALLOWED_EXT:
            continue
        # Cyrillic / replacement char / private use / weird Latin math artifacts
        if (
            ch == "\ufffd"
            or 0x0400 <= code <= 0x052F
            or 0xE000 <= code <= 0xF8FF
            or 0x0370 <= code <= 0x03FF
            or code < 0x00C0
        ):
            bad += 1
        else:
            bad += 1
    return round(bad / len(chars), 4)


def _chunk_page_text(text: str, page_number: int, max_chars: int = 900) -> list[dict[str, Any]]:
    """Split a PDF page into structured paragraph/code/table-aware chunks."""
    cleaned = "\n".join(line.rstrip() for line in (text or "").splitlines()).strip()
    if not cleaned:
        return []
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", cleaned) if b.strip()]
    chunks: list[dict[str, Any]] = []
    buf: list[str] = []
    buf_len = 0
    section_guess = ""
    for block in blocks:
        first_line = block.splitlines()[0].strip()
        if len(first_line) <= 90 and re.match(r"^(Bài|Chương|Chủ đề|Mục|\d+\.|[IVX]+\.)\s*", first_line, re.I):
            section_guess = first_line[:90]
        if buf and buf_len + len(block) > max_chars:
            body = "\n\n".join(buf)
            chunks.append({
                "page_number": page_number,
                "section_title": section_guess or f"Trang {page_number}",
                "content": body,
                "is_table": "|" in body or bool(re.search(r"\t.+\t", body)),
            })
            buf, buf_len = [], 0
        buf.append(block)
        buf_len += len(block)
    if buf:
        body = "\n\n".join(buf)
        chunks.append({
            "page_number": page_number,
            "section_title": section_guess or f"Trang {page_number}",
            "content": body,
            "is_table": "|" in body or bool(re.search(r"\t.+\t", body)),
        })
    return chunks


def _tokenize_vi(text: str) -> list[str]:
    return [tok.lower() for tok in TOKEN_RE.findall(text or "") if len(tok) >= 1]


class PDFDocumentService:
    """Manages teacher-uploaded PDFs and exposes inspection for built-in SGK corpus."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or UPLOADS_DIR
        self.index_path = self.base_dir / "materials.json"
        self.chunks_dir = self.base_dir / "chunks"
        self.figures_dir = self.base_dir / "figures"

    def _ensure_dirs(self) -> None:
        self.chunks_dir.mkdir(parents=True, exist_ok=True)
        self.figures_dir.mkdir(parents=True, exist_ok=True)

    def _read_registry(self) -> list[dict[str, Any]]:
        if not self.index_path.is_file():
            return []
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _write_registry(self, items: list[dict[str, Any]]) -> None:
        self._ensure_dirs()
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.index_path)

    def ingest_uploaded_pdf(
        self,
        file_bytes: bytes,
        filename: str,
        title: str = "",
        category: str = "Tài liệu giáo viên",
        lesson_mode: str = "general",
        max_pages: int = 80,
    ) -> PDFExtractionSummary:
        """Parse an uploaded PDF into text chunks + filtered PNG figures and register it."""
        if not file_bytes or not filename.lower().endswith(".pdf"):
            raise ValueError("Vui lòng tải lên file PDF hợp lệ (.pdf).")
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
        except Exception as exc:
            raise ValueError(f"Không đọc được file PDF (có thể bị hỏng hoặc đặt mật khẩu): {exc}") from exc

        total_pages = len(reader.pages)
        if total_pages == 0:
            raise ValueError("File PDF không có trang nào.")

        self._ensure_dirs()
        material_id = f"mat_{uuid.uuid4().hex[:10]}"
        fig_dir = self.figures_dir / material_id
        fig_dir.mkdir(parents=True, exist_ok=True)

        warnings: list[str] = []
        pages_to_read = min(total_pages, max_pages)
        if total_pages > max_pages:
            warnings.append(f"PDF có {total_pages} trang; hệ thống trích xuất {max_pages} trang đầu để tối ưu tốc độ.")

        all_text_parts: list[str] = []
        text_chunks: list[dict[str, Any]] = []
        figure_chunks: list[dict[str, Any]] = []
        tables_count = 0

        for page_idx in range(pages_to_read):
            page = reader.pages[page_idx]
            page_num = page_idx + 1
            try:
                page_text = page.extract_text() or ""
            except Exception:
                page_text = ""
            if page_text.strip():
                all_text_parts.append(page_text)
                for c in _chunk_page_text(page_text, page_num):
                    if c.pop("is_table", False):
                        tables_count += 1
                    text_chunks.append({
                        "chunk_id": f"{material_id}_p{page_num}_t{len(text_chunks) + 1}",
                        "doc_name": title.strip() or Path(filename).stem,
                        "bai_so": 0,
                        "page_number": c["page_number"],
                        "section_title": c["section_title"],
                        "content": c["content"],
                        "modality": "text",
                        "image_path": None,
                        "figure_caption": None,
                    })

            # Extract embedded figures (skip tiny decorative icons)
            try:
                images = list(getattr(page, "images", []) or [])
            except Exception:
                images = []
            for img_idx, img_file in enumerate(images, start=1):
                if len(figure_chunks) >= 24:
                    break
                try:
                    raw = img_file.data
                    with Image.open(io.BytesIO(raw)) as im:
                        w, h = im.size
                        if w < MIN_FIGURE_W or h < MIN_FIGURE_H:
                            continue
                        rgb = im.convert("RGB") if im.mode not in ("RGB", "RGBA") else im
                        fname = f"p{page_num:03d}_fig{img_idx}.png"
                        out_path = fig_dir / fname
                        rgb.save(out_path, format="PNG")
                        try:
                            rel_posix = out_path.resolve().relative_to(ROOT.resolve()).as_posix()
                        except ValueError:
                            rel_posix = out_path.as_posix()
                        caption = f"Hình minh họa trang {page_num} ({Path(filename).stem})"
                        figure_chunks.append({
                            "chunk_id": f"{material_id}_p{page_num}_f{img_idx}",
                            "doc_name": title.strip() or Path(filename).stem,
                            "bai_so": 0,
                            "page_number": page_num,
                            "section_title": f"Hình trang {page_num}",
                            "content": f"{caption} — kích thước {w}×{h}px trích xuất từ {filename}.",
                            "modality": "figure",
                            "image_path": rel_posix,
                            "figure_caption": caption,
                        })
                except Exception:
                    continue

        full_text = "\n".join(all_text_parts)
        mojibake = detect_mojibake_ratio(full_text)
        encoding_warning = mojibake >= MOJIBAKE_WARN_THRESHOLD
        if encoding_warning:
            warnings.append(
                f"Phát hiện tỷ lệ ký tự mã font bất thường ({mojibake:.1%}). "
                "Nếu đây là bản in thử SGK Tin học 10 bị lỗi mã font, hãy dùng nguồn chuẩn hóa sẵn cho Bài 16–29 hoặc tải PDF Unicode."
            )
        if not text_chunks and not figure_chunks:
            warnings.append("PDF có thể là bản scan ảnh chưa qua OCR (chưa trích được văn bản hay ảnh nhúng).")

        chunk_file = self.chunks_dir / f"{material_id}.jsonl"
        with chunk_file.open("w", encoding="utf-8") as fh:
            for row in text_chunks + figure_chunks:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

        summary = PDFExtractionSummary(
            material_id=material_id,
            filename=Path(filename).name,
            title=title.strip() or Path(filename).stem,
            category=category.strip() or "Tài liệu giáo viên",
            lesson_mode="programming" if lesson_mode == "programming" else "general",
            page_count=total_pages,
            text_chunks_count=len(text_chunks),
            figures_count=len(figure_chunks),
            tables_count=tables_count,
            mojibake_ratio=mojibake,
            encoding_warning=encoding_warning,
            warnings=warnings,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            source_type="upload",
        )
        items = self._read_registry()
        items.insert(0, summary.model_dump())
        self._write_registry(items)
        return summary

    def delete_material(self, material_id: str) -> bool:
        items = self._read_registry()
        remaining = [it for it in items if it.get("material_id") != material_id]
        if len(remaining) == len(items):
            return False
        self._write_registry(remaining)
        (self.chunks_dir / f"{material_id}.jsonl").unlink(missing_ok=True)
        shutil.rmtree(self.figures_dir / material_id, ignore_errors=True)
        return True

    def get_material_detail(self, material_id: str) -> dict[str, Any] | None:
        items = self._read_registry()
        meta = next((it for it in items if it.get("material_id") == material_id), None)
        if meta is None:
            return None
        chunk_file = self.chunks_dir / f"{material_id}.jsonl"
        text_chunks: list[dict[str, Any]] = []
        figures: list[dict[str, Any]] = []
        if chunk_file.is_file():
            for line in chunk_file.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("modality") == "figure":
                    figures.append(row)
                else:
                    text_chunks.append(row)
        return {"material": meta, "text_chunks": text_chunks[:30], "figures": figures}

    def search_custom_materials(
        self,
        material_ids: list[str],
        query: str,
        top_k: int = 6,
    ) -> list[SourceCitation]:
        """BM25 retrieval across one or more teacher-uploaded PDF materials."""
        rows: list[dict[str, Any]] = []
        for mid in material_ids:
            if not re.match(r"^mat_[a-f0-9]+$", str(mid or "")):
                continue
            chunk_file = self.chunks_dir / f"{mid}.jsonl"
            if not chunk_file.is_file():
                continue
            for line in chunk_file.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rows.append(json.loads(line))
        if not rows:
            return []

        text_rows = [r for r in rows if r.get("modality") != "figure"]
        fig_rows = [r for r in rows if r.get("modality") == "figure"]

        chosen: list[dict[str, Any]] = []
        if text_rows:
            corpus_tokens = [_tokenize_vi(f"{r.get('section_title', '')} {r.get('content', '')}") for r in text_rows]
            q_tokens = _tokenize_vi(query)
            if q_tokens and any(corpus_tokens):
                bm25 = BM25L(corpus_tokens)
                scores = bm25.get_scores(q_tokens)
                ranked = sorted(range(len(text_rows)), key=lambda i: float(scores[i]), reverse=True)
                chosen.extend(text_rows[i] for i in ranked[:top_k])
            else:
                chosen.extend(text_rows[:top_k])
        chosen.extend(fig_rows[:2])

        return [
            SourceCitation(
                doc_name=str(r.get("doc_name") or "Tài liệu PDF"),
                bai_so=int(r.get("bai_so") or 0),
                section_title=str(r.get("section_title") or ""),
                page_number=int(r.get("page_number") or 1),
                quoted_text=str(r.get("content") or "")[:900],
                image_path=r.get("image_path"),
                figure_caption=r.get("figure_caption"),
            )
            for r in chosen
        ]

    def list_materials(self) -> list[dict[str, Any]]:
        """Return built-in verified curriculum sources plus teacher-uploaded PDFs."""
        by_doc: Counter[str] = Counter()
        if GROUPED_CHUNKS_PATH.is_file():
            for line in GROUPED_CHUNKS_PATH.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                md = json.loads(line).get("metadata", {})
                by_doc[str(md.get("doc_type", "sgk"))] += 1
        fig_count = 0
        if FIGURE_CHUNKS_PATH.is_file():
            fig_count = sum(1 for ln in FIGURE_CHUNKS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip())

        built_in = [
            {
                "material_id": "builtin_sgk",
                "filename": "sgk-tin-hoc-10-kntt-unicode.pdf",
                "title": "SGK Tin học 10 – Kết nối tri thức (Chủ đề F: Bài 16–29)",
                "category": "Học liệu chuẩn đã kiểm duyệt",
                "lesson_mode": "programming",
                "page_count": 62,
                "text_chunks_count": by_doc.get("sgk", 0),
                "figures_count": fig_count,
                "tables_count": 0,
                "encoding_warning": False,
                "warnings": [],
                "source_type": "builtin",
            },
            {
                "material_id": "builtin_sbt",
                "filename": "sbt-tin-hoc-10-kntt.pdf",
                "title": "SBT Tin học 10 – Kết nối tri thức (Bài 16–29)",
                "category": "Học liệu chuẩn đã kiểm duyệt",
                "lesson_mode": "programming",
                "page_count": 46,
                "text_chunks_count": by_doc.get("sbt", 0),
                "figures_count": 0,
                "tables_count": 0,
                "encoding_warning": False,
                "warnings": [],
                "source_type": "builtin",
            },
            {
                "material_id": "builtin_ct2018",
                "filename": "ct-gdpt-2018-tin-hoc.pdf",
                "title": "Chương trình GDPT 2018 – Môn Tin học (YCCĐ & Năng lực NLa–NLe)",
                "category": "Khung chương trình chuẩn",
                "lesson_mode": "programming",
                "page_count": 2,
                "text_chunks_count": by_doc.get("ct2018", 0),
                "figures_count": 0,
                "tables_count": 0,
                "encoding_warning": False,
                "warnings": [],
                "source_type": "builtin",
            },
        ]
        if LOCAL_SGK_PDF.is_file():
            built_in.append({
                "material_id": "local_sgk_full",
                "filename": LOCAL_SGK_PDF.name,
                "title": "SGK Tin học 10 – Bản đầy đủ cục bộ (books/, 170 trang)",
                "category": "Tài liệu gốc cục bộ",
                "lesson_mode": "general",
                "page_count": 170,
                "text_chunks_count": 0,
                "figures_count": 0,
                "tables_count": 0,
                "encoding_warning": True,
                "warnings": ["Bản in thử cục bộ có mã font đặc thù; dùng để tham khảo mục lục hoặc trích xuất trang."],
                "source_type": "local_raw",
            })
        return built_in + self._read_registry()

    def inspect_lesson_corpus(self, bai_so: int) -> dict[str, Any]:
        """Inspect real text chunks, SGK figures, YCCĐ items, competencies, and AST rules for one lesson."""
        text_chunks: list[dict[str, Any]] = []
        if GROUPED_CHUNKS_PATH.is_file():
            for line in GROUPED_CHUNKS_PATH.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                md = row.get("metadata", {})
                if int(md.get("bai_so") or 0) == bai_so:
                    text_chunks.append({
                        "chunk_id": row.get("chunk_id"),
                        "doc_name": md.get("doc_name"),
                        "doc_type": md.get("doc_type"),
                        "section_title": md.get("muc") or md.get("ten_bai") or "",
                        "page_number": md.get("page_number"),
                        "content_type": md.get("loai_noi_dung"),
                        "yccd_ids": md.get("yccd_ids", []),
                        "content": (row.get("content") or "")[:900],
                    })

        figures: list[dict[str, Any]] = []
        if FIGURE_CHUNKS_PATH.is_file():
            for line in FIGURE_CHUNKS_PATH.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                md = row.get("metadata", {})
                if int(md.get("bai_so") or 0) == bai_so:
                    figures.append({
                        "chunk_id": row.get("chunk_id"),
                        "figure_caption": md.get("figure_caption"),
                        "page_number": md.get("page_number"),
                        "image_path": md.get("image_path"),
                        "description": (row.get("content") or "")[:400],
                    })

        yccd_items: list[dict[str, Any]] = []
        title = f"Bài {bai_so}"
        sgk_pages = ""
        if TAXONOMY_PATH.is_file() and 16 <= bai_so <= 29:
            repo = TaxonomyRepository.from_json_file(TAXONOMY_PATH)
            lesson = repo.get_lesson(bai_so)
            title = lesson.ten_bai
            sgk_pages = f"{lesson.sgk_page_start}–{lesson.sgk_page_end}"
            yccd_items = [item.model_dump() for item in lesson.yccd_items]

        rules = SyllabusRules.load()
        unlocked_summary = scope_summary(bai_so) if 16 <= bai_so <= 29 else ""
        lesson_meta = rules.lesson(bai_so) if 16 <= bai_so <= 29 else None
        return {
            "bai_so": bai_so,
            "ten_bai": title,
            "sgk_pages": sgk_pages,
            "text_chunks_count": len(text_chunks),
            "figures_count": len(figures),
            "text_chunks": text_chunks,
            "figures": figures,
            "yccd_items": yccd_items,
            "scope_summary": unlocked_summary,
            "unlock": (lesson_meta or {}).get("unlock", {}),
        }


__all__ = [
    "PDFDocumentService",
    "PDFExtractionSummary",
    "detect_mojibake_ratio",
]

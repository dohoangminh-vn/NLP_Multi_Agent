"""Multimodal PDF Processing & Materials Service (Text + Tables/Code + Figures + Corpus Inspector).

Uses pypdf (+ Pillow when available) to extract text, detect broken PDF font encodings
(mojibake, e.g. publisher proof PDFs), filter tiny decorative images, persist chunks/figures
under data/uploads/, and provide live inspection for the built-in CS 10 KNTT corpus.
Supports optional per-teacher isolation while staying backward-compatible with global materials.
"""

from __future__ import annotations

import io
import json
import math
import re
import shutil
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from pypdf import PdfReader

try:
    from PIL import Image
except ImportError:  # pragma: no cover - lightweight local venv without Pillow
    Image = None

try:
    from rank_bm25 import BM25L
except ImportError:  # pragma: no cover - lightweight local venv without rank_bm25
    BM25L = None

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
    owner_teacher_id: int | None = None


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


try:
    from pyvi import ViTokenizer as _ViTokenizer
except ImportError:  # pragma: no cover - optional
    _ViTokenizer = None


def _tokenize_vi(text: str) -> list[str]:
    raw = text or ""
    base = [tok.lower() for tok in TOKEN_RE.findall(raw) if len(tok) >= 1]
    if _ViTokenizer is not None and raw.strip():
        try:
            seg = _ViTokenizer.tokenize(raw[:2500])
            compounds = [t.lower() for t in re.findall(r"[\w_]+", seg, re.UNICODE) if "_" in t]
            if compounds:
                return base + compounds
        except Exception:
            pass
    return base


def _bm25_scores_fallback(corpus_tokens: list[list[str]], q_tokens: list[str]) -> list[float]:
    """Pure-Python BM25 fallback when rank_bm25 is not installed in a minimal venv."""
    n_docs = len(corpus_tokens)
    if n_docs == 0 or not q_tokens:
        return [0.0] * n_docs
    avgdl = sum(len(doc) for doc in corpus_tokens) / max(1, n_docs)
    df: Counter[str] = Counter()
    for doc in corpus_tokens:
        for tok in set(doc):
            df[tok] += 1
    k1, b = 1.5, 0.75
    scores: list[float] = []
    for doc in corpus_tokens:
        tf = Counter(doc)
        dl = len(doc) or 1
        s = 0.0
        for q in q_tokens:
            if q not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
            f = tf[q]
            s += idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / max(1.0, avgdl)))
        scores.append(s)
    return scores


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

    def _visible_to(self, item: dict[str, Any], teacher_id: int | None) -> bool:
        if teacher_id is None:
            return True
        owner = item.get("owner_teacher_id")
        return owner is None or int(owner) == int(teacher_id)

    def ingest_uploaded_pdf(
        self,
        file_bytes: bytes,
        filename: str,
        title: str = "",
        category: str = "Tài liệu giáo viên",
        lesson_mode: str = "general",
        max_pages: int = 80,
        owner_teacher_id: int | None = None,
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
        skipped_images_no_pil = False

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

            # Extract embedded figures (skip tiny decorative icons; requires Pillow)
            if Image is not None:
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
            else:
                try:
                    if getattr(page, "images", None):
                        skipped_images_no_pil = True
                except Exception:
                    pass

        if skipped_images_no_pil:
            warnings.append("Môi trường hiện tại chưa cài Pillow nên tạm bỏ qua trích xuất ảnh nhúng trong PDF.")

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
            owner_teacher_id=owner_teacher_id,
        )
        items = self._read_registry()
        items.insert(0, summary.model_dump())
        self._write_registry(items)
        return summary

    def delete_material(self, material_id: str, *, teacher_id: int | None = None) -> bool:
        items = self._read_registry()
        target = next((it for it in items if it.get("material_id") == material_id), None)
        if target is None or not self._visible_to(target, teacher_id):
            return False
        remaining = [it for it in items if it.get("material_id") != material_id]
        self._write_registry(remaining)
        (self.chunks_dir / f"{material_id}.jsonl").unlink(missing_ok=True)
        shutil.rmtree(self.figures_dir / material_id, ignore_errors=True)
        return True

    def get_material_detail(self, material_id: str, *, teacher_id: int | None = None) -> dict[str, Any] | None:
        items = self._read_registry()
        meta = next((it for it in items if it.get("material_id") == material_id), None)
        if meta is None or not self._visible_to(meta, teacher_id):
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

    def get_materials_metadata(
        self,
        material_ids: list[str],
        *,
        teacher_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Trả về metadata của các tài liệu PDF giáo viên có quyền truy cập theo đúng thứ tự yêu cầu."""
        by_id = {
            str(it.get("material_id")): it
            for it in self._read_registry()
            if self._visible_to(it, teacher_id)
        }
        out: list[dict[str, Any]] = []
        for mid in material_ids:
            m = by_id.get(str(mid or ""))
            if m:
                out.append(m)
        return out

    def get_materials_overview(
        self,
        material_ids: list[str],
        *,
        teacher_id: int | None = None,
        max_chunks: int = 10,
    ) -> tuple[list[dict[str, Any]], list[SourceCitation]]:
        """Lấy cấu trúc mục lục & mẫu đại diện xuyên suốt tài liệu phục vụ tóm tắt (/tomtat) và hỏi tổng quan."""
        metas = self.get_materials_metadata(material_ids, teacher_id=teacher_id)
        if not metas:
            return [], []

        per_doc_budget = max(3, max_chunks // max(1, len(metas)))
        overview_meta: list[dict[str, Any]] = []
        sampled: list[dict[str, Any]] = []

        for meta in metas:
            mid = str(meta.get("material_id") or "")
            chunk_file = self.chunks_dir / f"{mid}.jsonl"
            if not chunk_file.is_file():
                continue
            rows = [json.loads(ln) for ln in chunk_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
            text_rows = [r for r in rows if r.get("modality") != "figure"]
            sections: list[str] = []
            for r in text_rows:
                sec = str(r.get("section_title") or "").strip()
                if sec and not re.match(r"^Trang\s+\d+$", sec, re.I) and sec not in sections:
                    sections.append(sec)
            overview_meta.append({
                "material_id": mid,
                "title": meta.get("title") or meta.get("filename") or mid,
                "page_count": int(meta.get("page_count") or 0),
                "text_chunks_count": len(text_rows),
                "figures_count": sum(1 for r in rows if r.get("modality") == "figure"),
                "sections": sections[:15],
            })
            if not text_rows:
                continue
            if len(text_rows) <= per_doc_budget:
                chosen_rows = text_rows
            else:
                # Rải đều từ trang đầu đến trang cuối để bao quát toàn bộ tài liệu
                n_rows = len(text_rows)
                if per_doc_budget <= 1:
                    chosen_idx = [0]
                else:
                    step = (n_rows - 1) / (per_doc_budget - 1)
                    chosen_idx = sorted({min(n_rows - 1, int(round(k * step))) for k in range(per_doc_budget)})
                chosen_rows = [text_rows[i] for i in chosen_idx[:per_doc_budget]]
            sampled.extend(chosen_rows)

        cits = [
            SourceCitation(
                doc_name=str(r.get("doc_name") or "Tài liệu PDF"),
                bai_so=int(r.get("bai_so") or 0),
                section_title=str(r.get("section_title") or ""),
                page_number=int(r.get("page_number") or 1),
                quoted_text=str(r.get("content") or "")[:900],
                image_path=r.get("image_path"),
                figure_caption=r.get("figure_caption"),
            )
            for r in sampled[:max_chunks]
        ]
        return overview_meta, cits

    def search_custom_materials(
        self,
        material_ids: list[str],
        query: str,
        top_k: int = 6,
        *,
        teacher_id: int | None = None,
        include_neighbors: bool = False,
        include_figures: bool = True,
    ) -> list[SourceCitation]:
        """BM25 + exact-phrase boost + optional neighbor expansion across teacher-uploaded PDFs."""
        allowed_ids: set[str] | None = None
        if teacher_id is not None:
            allowed_ids = {
                str(it.get("material_id"))
                for it in self._read_registry()
                if self._visible_to(it, teacher_id)
            }

        rows: list[dict[str, Any]] = []
        for mid in material_ids:
            mid_s = str(mid or "")
            if not re.match(r"^mat_[a-f0-9]+$", mid_s):
                continue
            if allowed_ids is not None and mid_s not in allowed_ids:
                continue
            chunk_file = self.chunks_dir / f"{mid_s}.jsonl"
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
            q_clean = " ".join((query or "").lower().split())
            if q_tokens and any(corpus_tokens):
                if BM25L is not None:
                    bm25 = BM25L(corpus_tokens)
                    raw_scores = [float(s) for s in bm25.get_scores(q_tokens)]
                else:
                    raw_scores = _bm25_scores_fallback(corpus_tokens, q_tokens)

                # Cộng điểm khi khớp nguyên cụm từ hoặc tiêu đề mục
                boosted: list[tuple[int, float]] = []
                q_words = [w for w in TOKEN_RE.findall(q_clean) if len(w) >= 2]
                bigrams = [f"{a} {b}" for a, b in zip(q_words, q_words[1:])]
                for idx, base_s in enumerate(raw_scores):
                    sec_low = str(text_rows[idx].get("section_title") or "").lower()
                    body_low = str(text_rows[idx].get("content") or "").lower()
                    bonus = 0.0
                    if len(q_clean) >= 5 and q_clean in body_low:
                        bonus += 3.5
                    elif bigrams:
                        bg_hits = sum(1 for bg in bigrams if bg in body_low)
                        bonus += min(2.5, bg_hits * 0.8)
                    if any(w in sec_low for w in q_words):
                        bonus += 1.0
                    boosted.append((idx, base_s + bonus))

                boosted.sort(key=lambda item: item[1], reverse=True)
                best_score = boosted[0][1] if boosted else 0.0
                if best_score <= 0.01:
                    # Query tổng quát không khớp từ khóa nào → rải đều mẫu đầu/giữa tài liệu
                    chosen_indices = [i for i in range(min(top_k, len(text_rows)))]
                else:
                    chosen_indices = [idx for idx, sc in boosted[:top_k] if sc > 0.01]
                    if include_neighbors and chosen_indices and len(chosen_indices) < top_k:
                        top_idx = chosen_indices[0]
                        nxt = top_idx + 1
                        if nxt < len(text_rows) and nxt not in chosen_indices:
                            if text_rows[nxt].get("doc_name") == text_rows[top_idx].get("doc_name"):
                                chosen_indices.insert(1, nxt)
                chosen.extend(text_rows[i] for i in chosen_indices[:top_k])
            else:
                chosen.extend(text_rows[:top_k])
        if include_figures:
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

    def list_materials(self, *, teacher_id: int | None = None) -> list[dict[str, Any]]:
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
        uploads = [it for it in self._read_registry() if self._visible_to(it, teacher_id)]
        return built_in + uploads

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
            raw_tax = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
            lesson_row = next((r for r in raw_tax.get("lessons", []) if int(r.get("bai_so") or 0) == bai_so), None)
            if lesson_row:
                title = str(lesson_row.get("ten_bai") or title)
                sgk_pages = f"{lesson_row.get('sgk_page_start', '')}–{lesson_row.get('sgk_page_end', '')}"
                yccd_items = list(lesson_row.get("yccd_items") or [])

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

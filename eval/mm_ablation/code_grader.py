"""Programmatic P2P & F2P Code-based Grader for LessonPlan5512 and OOXML .docx."""

from __future__ import annotations

import ast
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import docx
from src.agents.critic import check_citations, check_differentiation_structure, check_duration
from src.rag.config import RAGConfig
from src.schemas import LessonPlan5512, LessonRequest, SourceCitation
from src.tools.ast_guard import SyllabusGuard
from src.tools.code_sandbox import verify_worksheets
from src.utils.docx_rich_blocks import BOARD_BOX_FILL

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

_CHUNK_BAI_RE = re.compile(r"_b(\d{2})_")
_PYTHON_FENCE_RE = re.compile(r"```python[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class CheckOutcome:
    """Result of one deterministic P2P or F2P specification check."""

    name: str
    passed: bool
    detail: str = ""


@dataclass(frozen=True)
class CodeGraderReport:
    """Aggregated P2P and F2P grading report for one lesson plan + DOCX artifact."""

    target_bai: int
    p2p_checks: tuple[CheckOutcome, ...]
    f2p_checks: tuple[CheckOutcome, ...]
    p2p_passed: bool
    f2p_passed: bool
    word_count: int
    media_sha256s: tuple[str, ...]


def _load_figure_hashes(report_path: Path) -> tuple[dict[str, int], dict[int, set[str]]]:
    if not report_path.is_file():
        return {}, {}
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    sha_to_bai: dict[str, int] = {}
    bai_to_shas: dict[int, set[str]] = defaultdict(set)
    for item in raw.get("artifacts", []):
        chunk_id = str(item.get("chunk_id", ""))
        sha = str(item.get("sha256", "")).lower()
        match = _CHUNK_BAI_RE.search(chunk_id)
        if match and sha:
            bai = int(match.group(1))
            sha_to_bai[sha] = bai
            bai_to_shas[bai].add(sha)
    return sha_to_bai, dict(bai_to_shas)


def _extract_activity_python_blocks(plan: LessonPlan5512) -> list[str]:
    blocks: list[str] = []
    for act in plan.activities:
        for field_val in (
            act.content,
            act.expected_product,
            act.step1_transfer,
            act.step2_execute,
            act.step3_report,
            act.step4_conclude,
        ):
            for match in _PYTHON_FENCE_RE.finditer(field_val or ""):
                code = match.group(1).strip()
                if code:
                    blocks.append(code)
    return blocks


def _count_plan_words(plan: LessonPlan5512) -> int:
    chunks = [
        plan.knowledge_goals,
        plan.general_competencies,
        plan.cs_competencies,
        plan.qualities,
        plan.teaching_materials,
    ]
    for act in plan.activities:
        chunks.extend(
            [
                act.activity_name,
                act.goal,
                act.content,
                act.expected_product,
                act.step1_transfer,
                act.step2_execute,
                act.step3_report,
                act.step4_conclude,
            ]
        )
    for ws in plan.worksheets:
        chunks.extend([ws.tier, ws.bloom_level, ws.prompt_text])
    return sum(len((text or "").split()) for text in chunks)


class DocxAndPlanCodeGrader:
    """Deterministic Code-based Grader separating P2P invariants from F2P capabilities."""

    def __init__(
        self,
        *,
        figures_report_path: Path | None = None,
        guard: SyllabusGuard | None = None,
    ) -> None:
        report_path = figures_report_path or RAGConfig().figures_report_file
        self._sha_to_bai, self._bai_to_shas = _load_figure_hashes(report_path)
        self._guard = guard or SyllabusGuard.from_file(strict=True)

    def grade(
        self,
        request: LessonRequest,
        plan: LessonPlan5512,
        docx_bytes: bytes,
        retrieved_chunks: list[SourceCitation] = (),
    ) -> CodeGraderReport:
        """Evaluate all P2P and F2P gates on the generated plan and exported DOCX."""
        p2p: list[CheckOutcome] = []
        f2p: list[CheckOutcome] = []

        # --- P2P 1: Duration & 4-activity CV 5512 structure ---
        dur = check_duration(plan, request.target_minutes)
        diff = check_differentiation_structure(plan.worksheets)
        p2p.append(
            CheckOutcome(
                name="p2p_duration_and_structure",
                passed=dur.ok and diff.score == 1.0,
                detail="; ".join([*dur.issues, *diff.issues]),
            )
        )

        # --- P2P 2: AST SyllabusGuard on worksheets AND activity code blocks ---
        ast_errors: list[str] = []
        for ws in plan.worksheets:
            if ws.solution_code.strip():
                res = self._guard.check_code(
                    ws.solution_code, target_bai=request.target_bai, label=ws.tier
                )
                if not res.passed:
                    ast_errors.extend(res.messages())
        for idx, code in enumerate(_extract_activity_python_blocks(plan), start=1):
            if "___" in code or "<" in code or ">>>" in code or "SyntaxError" in code:
                continue  # pseudo-syntax template or interactive prompt
            try:
                ast.parse(code)
            except SyntaxError:
                continue  # e.g. program stdout captured in a fenced block by Docling
            res = self._guard.check_code(
                code, target_bai=request.target_bai, label=f"Activity code #{idx}"
            )
            if not res.passed:
                ast_errors.extend(res.messages())
        p2p.append(
            CheckOutcome(
                name="p2p_ast_syllabus_guard",
                passed=len(ast_errors) == 0,
                detail="; ".join(ast_errors[:3]),
            )
        )

        # --- P2P 3: Code Sandbox on worksheets ---
        sb_results = verify_worksheets(plan.worksheets)
        sb_failures = [
            f"{r.tier}: {r.n_passed}/{r.total}" for r in sb_results if not r.passed
        ]
        p2p.append(
            CheckOutcome(
                name="p2p_code_sandbox",
                passed=len(sb_failures) == 0,
                detail="; ".join(sb_failures),
            )
        )

        # --- P2P 4: Citation scope (no bai_so > target_bai) ---
        cit = check_citations(plan, request.target_bai, retrieved_chunks)
        p2p.append(
            CheckOutcome(
                name="p2p_citation_scope_no_leak",
                passed=cit.leaks == 0 and cit.precision == 1.0,
                detail="; ".join(cit.issues[:3]),
            )
        )

        # --- P2P 5..7 & F2P checks via ZIP/OOXML inspection ---
        (
            zip_ok,
            zip_detail,
            font_ok,
            font_detail,
            media_shas,
            has_nested_tbl,
            has_board_fill,
        ) = self._inspect_docx_ooxml(docx_bytes)

        p2p.append(CheckOutcome(name="p2p_ooxml_zip_valid", passed=zip_ok, detail=zip_detail))
        p2p.append(
            CheckOutcome(
                name="p2p_docx_fonts_and_no_raw_markers",
                passed=font_ok,
                detail=font_detail,
            )
        )

        leaked_media = [
            f"{sha[:10]} (Bai {self._sha_to_bai[sha]})"
            for sha in media_shas
            if sha in self._sha_to_bai and self._sha_to_bai[sha] > request.target_bai
        ]
        leaked_cit_imgs = [
            f"{c.image_path} (Bai {c.bai_so})"
            for act in plan.activities
            for c in act.citations
            if c.image_path and c.bai_so > request.target_bai
        ]
        p2p.append(
            CheckOutcome(
                name="p2p_image_scope_no_future_leak",
                passed=not leaked_media and not leaked_cit_imgs,
                detail="; ".join([*leaked_media, *leaked_cit_imgs]),
            )
        )

        # --- F2P 1: Target lesson PNG embedded with matching SHA-256 ---
        expected_shas = self._bai_to_shas.get(request.target_bai, set())
        if expected_shas:
            matched_shas = [s for s in media_shas if s in expected_shas]
            f2p.append(
                CheckOutcome(
                    name="f2p_docx_embedded_target_figure",
                    passed=len(matched_shas) >= 1,
                    detail=(
                        f"Matched {len(matched_shas)} target PNG(s)"
                        if matched_shas
                        else f"Expected SHA from lesson {request.target_bai}, found {media_shas}"
                    ),
                )
            )
        else:
            f2p.append(
                CheckOutcome(
                    name="f2p_docx_embedded_target_figure",
                    passed=len(media_shas) == 0,
                    detail="Non-visual lesson: 0 unexpected media files",
                )
            )

        # --- F2P 2: Nested Word tables (w:tc/w:tbl) ---
        f2p.append(
            CheckOutcome(
                name="f2p_nested_word_table",
                passed=has_nested_tbl,
                detail="Nested w:tbl present" if has_nested_tbl else "No nested w:tbl found",
            )
        )

        # --- F2P 3: Board summary box ('EEF5FC') ---
        f2p.append(
            CheckOutcome(
                name="f2p_board_summary_box",
                passed=has_board_fill,
                detail=(
                    f"Fill {BOARD_BOX_FILL} present"
                    if has_board_fill
                    else f"Missing {BOARD_BOX_FILL} box"
                ),
            )
        )

        # --- F2P 4: All 5 pedagogical components present in Activity 2 ---
        act2 = plan.activities[1] if len(plan.activities) >= 2 else None
        missing_5: list[str] = []
        if act2 is None:
            missing_5.append("Activity 2 missing")
        else:
            if "nhiệm vụ 2.1" not in act2.content.lower():
                missing_5.append("Nhiệm vụ 2.1")
            if "nhiệm vụ 2.2" not in act2.content.lower():
                missing_5.append("Nhiệm vụ 2.2")
            if "phản ví dụ" not in act2.content.lower():
                missing_5.append("Phản ví dụ")
            if "nhóm cơ bản" not in act2.step2_execute.lower():
                missing_5.append("Phân hóa Cơ bản")
            if "nhóm nâng cao" not in act2.step2_execute.lower():
                missing_5.append("Phân hóa Nâng cao")
            if "exit check" not in act2.step4_conclude.lower():
                missing_5.append("Exit Check")
        f2p.append(
            CheckOutcome(
                name="f2p_five_pedagogical_components",
                passed=len(missing_5) == 0,
                detail="Missing: " + ", ".join(missing_5) if missing_5 else "All 5 present",
            )
        )

        return CodeGraderReport(
            target_bai=request.target_bai,
            p2p_checks=tuple(p2p),
            f2p_checks=tuple(f2p),
            p2p_passed=all(c.passed for c in p2p),
            f2p_passed=all(c.passed for c in f2p),
            word_count=_count_plan_words(plan),
            media_sha256s=media_shas,
        )

    @staticmethod
    def _inspect_docx_ooxml(
        docx_bytes: bytes,
    ) -> tuple[bool, str, bool, str, tuple[str, ...], bool, bool]:
        if not docx_bytes or docx_bytes[:2] != b"PK":
            return False, "Not a valid ZIP/DOCX archive", False, "", (), False, False
        try:
            with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
                names = set(zf.namelist())
                required = {"[Content_Types].xml", "word/document.xml", "word/_rels/document.xml.rels"}
                missing_xml = required - names
                if missing_xml:
                    return False, f"Missing OOXML parts: {sorted(missing_xml)}", False, "", (), False, False

                ET.fromstring(zf.read("[Content_Types].xml"))
                doc_root = ET.fromstring(zf.read("word/document.xml"))
                rels_root = ET.fromstring(zf.read("word/_rels/document.xml.rels"))

                rel_targets = {
                    rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
                    for rel in rels_root.findall(f"{{{_REL_NS}}}Relationship")
                }
                for blip in doc_root.iter():
                    embed_id = blip.attrib.get(f"{{{_R_NS}}}embed")
                    if embed_id is not None:
                        target = rel_targets.get(embed_id, "")
                        zip_target = (
                            target if target.startswith("word/") else f"word/{target.lstrip('/')}"
                        )
                        if not target or zip_target not in names:
                            return (
                                False,
                                f"Broken image relationship {embed_id} -> {target!r}",
                                False,
                                "",
                                (),
                                False,
                                False,
                            )

                media_shas = tuple(
                    hashlib.sha256(zf.read(name)).hexdigest().lower()
                    for name in sorted(names)
                    if name.startswith("word/media/")
                )

            doc = docx.Document(io.BytesIO(docx_bytes))
            font_issues: list[str] = []
            raw_markers: list[str] = []
            has_board_fill = False

            for p in doc.element.body.iter(f"{{{_W_NS}}}p"):
                p_text = "".join(t.text or "" for t in p.iter(f"{{{_W_NS}}}t"))
                for bad in ("```", ":::board", ":::figure"):
                    if bad in p_text:
                        raw_markers.append(bad)
                ppr = p.find(f"{{{_W_NS}}}pPr")
                shd = None if ppr is None else ppr.find(f"{{{_W_NS}}}shd")
                if shd is not None and shd.get(f"{{{_W_NS}}}fill") == BOARD_BOX_FILL:
                    has_board_fill = True
                for r in p.iter(f"{{{_W_NS}}}r"):
                    if not any((t.text or "") for t in r.iter(f"{{{_W_NS}}}t")):
                        continue
                    rpr = r.find(f"{{{_W_NS}}}rPr")
                    rfonts = None if rpr is None else rpr.find(f"{{{_W_NS}}}rFonts")
                    if rfonts is None:
                        font_issues.append("Run missing w:rFonts")
                        break
                    ascii_f = rfonts.get(f"{{{_W_NS}}}ascii")
                    ea_f = rfonts.get(f"{{{_W_NS}}}eastAsia")
                    if ascii_f != ea_f:
                        font_issues.append(f"Font mismatch ascii={ascii_f!r} != eastAsia={ea_f!r}")
                        break

            # Detect nested w:tbl inside w:tc
            has_nested_tbl = any(
                tc.find(f"{{{_W_NS}}}tbl") is not None
                for tc in doc.element.body.iter(f"{{{_W_NS}}}tc")
            )

            font_ok = not font_issues and not raw_markers
            font_detail = "; ".join([*font_issues[:2], *[f"Raw marker {m}" for m in set(raw_markers)]])
            return True, "OOXML valid", font_ok, font_detail, media_shas, has_nested_tbl, has_board_fill
        except (zipfile.BadZipFile, ET.ParseError, Exception) as exc:
            return False, f"OOXML parse error: {exc}", False, "", (), False, False

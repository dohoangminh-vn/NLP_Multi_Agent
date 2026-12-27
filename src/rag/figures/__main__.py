"""CLI entrypoint for offline textbook figure workflow (propose | extract | verify)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.rag.config import RAGConfig
from src.rag.exceptions import RAGException
from src.rag.figures.chunk_builder import FigureChunkBuilder
from src.rag.figures.docling_locator import DoclingFigureLocator
from src.rag.figures.extraction_service import FigureExtractionService
from src.rag.figures.manifest_repository import FigureManifestRepository, compute_file_sha256
from src.rag.figures.pdfium_renderer import PdfiumFigureRenderer


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.rag.figures",
        description="Offline textbook figure extraction and verification CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    propose_cmd = sub.add_parser("propose", help="Run Docling offline to propose candidate figure bboxes.")
    propose_cmd.add_argument("--pdf", type=Path, default=None, help="Path to source SGK PDF.")
    propose_cmd.add_argument("--start-page", type=int, default=87, help="1-based physical PDF start page.")
    propose_cmd.add_argument("--end-page", type=int, default=145, help="1-based physical PDF end page.")
    propose_cmd.add_argument("--out", type=Path, default=None, help="Output JSON path for proposed candidates.")

    extract_cmd = sub.add_parser("extract", help="Crop reviewed manifest figures to PNGs and write report.")
    extract_cmd.add_argument("--manifest", type=Path, default=None, help="Path to sgk_figures.json.")
    extract_cmd.add_argument("--out-dir", type=Path, default=None, help="Directory for output PNGs.")
    extract_cmd.add_argument("--report", type=Path, default=None, help="Path for figures_report.json.")

    verify_cmd = sub.add_parser("verify", help="Verify extracted PNGs against manifest, dimensions, and SHA-256.")
    verify_cmd.add_argument("--manifest", type=Path, default=None, help="Path to sgk_figures.json.")
    verify_cmd.add_argument("--out-dir", type=Path, default=None, help="Directory containing PNGs.")
    verify_cmd.add_argument("--report", type=Path, default=None, help="Path to figures_report.json.")

    build_cmd = sub.add_parser("build-chunks", help="Verify PNGs and export contextual figure chunks JSONL.")
    build_cmd.add_argument("--manifest", type=Path, default=None, help="Path to sgk_figures.json.")
    build_cmd.add_argument("--out-dir", type=Path, default=None, help="Directory containing PNGs.")
    build_cmd.add_argument("--report", type=Path, default=None, help="Path to figures_report.json.")
    build_cmd.add_argument("--out", type=Path, default=None, help="Output JSONL path for figure chunks.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    config = RAGConfig()

    try:
        if args.command == "propose":
            pdf_path = args.pdf or (config.raw_pdfs_dir / "sgk-tin-hoc-10-kntt-unicode.pdf")
            locator = DoclingFigureLocator(config=config)
            candidates = locator.locate_figures(pdf_path, start_page=args.start_page, end_page=args.end_page)
            payload = {
                "source_pdf": pdf_path.name,
                "source_sha256": compute_file_sha256(pdf_path),
                "printed_page_offset": config.sgk_printed_page_offset,
                "candidate_count": len(candidates),
                "candidates": [c.model_dump(mode="json") for c in candidates],
            }
            out_path = args.out or (config.project_root / "data" / "review" / "sgk_figures.proposed.json")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"Proposed {len(candidates)} figure candidates -> {out_path}")
            return 0

        repo = FigureManifestRepository(config=config)
        service = FigureExtractionService(
            repository=repo,
            renderer=PdfiumFigureRenderer(),
            config=config,
        )

        if args.command == "extract":
            report = service.extract(
                manifest_path=args.manifest,
                output_dir=args.out_dir,
                report_path=args.report,
            )
            print(
                f"Extracted {report.extracted_count}/{report.total_manifest_figures} figures "
                f"(skipped_unreviewed={report.skipped_unreviewed_count}, excluded={report.excluded_count})."
            )
            return 0

        if args.command == "verify":
            report = service.verify(
                manifest_path=args.manifest,
                output_dir=args.out_dir,
                report_path=args.report,
            )
            print(f"Verified {report.extracted_count} figure PNG assets (dpi={report.dpi}).")
            return 0

        if args.command == "build-chunks":
            manifest = repo.load(args.manifest, verify_source_sha256=True)
            report = service.verify(
                manifest_path=args.manifest,
                output_dir=args.out_dir,
                report_path=args.report,
            )
            builder = FigureChunkBuilder(config=config)
            chunks = builder.build_chunks(manifest, report=report)
            out_path = builder.export_jsonl(chunks, output_path=args.out)
            print(f"Built {len(chunks)} figure chunks -> {out_path}")
            return 0
    except RAGException as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

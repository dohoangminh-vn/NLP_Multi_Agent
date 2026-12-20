"""Builder for contextualized textbook figure DocumentChunks."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from src.rag.config import RAGConfig
from src.rag.exceptions import FigureExtractionError, FigureManifestError
from src.rag.figures.extraction_service import build_figure_chunk_id
from src.rag.figures.manifest_repository import extract_figure_number
from src.rag.figures.models import (
    ExtractedFigureArtifact,
    FigureExtractionReport,
    FigureManifest,
    FigureRecord,
)
from src.rag.models import ChunkMetadata, DocumentChunk
from src.rag.taxonomy import TaxonomyProvider, TaxonomyRepository

DEFAULT_SGK_DOC_NAME = "SGK Tin học 10 - Kết nối tri thức với cuộc sống"


def load_figure_chunks(path: Path) -> list[DocumentChunk]:
    """Load and validate figure DocumentChunks from a JSONL file."""
    if not path.is_file():
        raise FigureExtractionError(f"Figure chunks file not found: {path}")
    chunks: list[DocumentChunk] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped:
            chunks.append(DocumentChunk.model_validate_json(stripped))
    return chunks


class FigureChunkBuilder:
    """Build contextualized DocumentChunks from reviewed textbook figure records."""

    def __init__(
        self,
        taxonomy: TaxonomyProvider | None = None,
        config: RAGConfig | None = None,
        doc_name: str = DEFAULT_SGK_DOC_NAME,
    ) -> None:
        self.config = config or RAGConfig()
        self.doc_name = doc_name
        self._taxonomy = taxonomy
        if self._taxonomy is None and self.config.taxonomy_file.is_file():
            self._taxonomy = TaxonomyRepository.from_json_file(self.config.taxonomy_file)

    def build_chunk(
        self,
        record: FigureRecord,
        artifact: ExtractedFigureArtifact | None = None,
    ) -> DocumentChunk:
        """Build one figure DocumentChunk with contextual prefix and verbatim caption."""
        if not record.reviewed:
            raise FigureManifestError(
                f"Cannot build chunk for unreviewed figure '{record.figure_id}'."
            )

        chunk_id = artifact.chunk_id if artifact is not None else build_figure_chunk_id(record)
        image_path = (
            artifact.image_path
            if artifact is not None
            else f"data/processed/figures/{chunk_id}.png"
        )

        ten_bai = f"Bài {record.bai_so}"
        yccd_ids: list[str] = []
        if self._taxonomy is not None:
            lesson = self._taxonomy.get_lesson(record.bai_so)
            ten_bai = lesson.ten_bai
            yccd_ids = self._taxonomy.get_yccd_ids_for_lesson(record.bai_so)

        fig_num = extract_figure_number(record.caption)
        short_fig = f"Hình {fig_num[0]}.{fig_num[1]}" if fig_num is not None else record.figure_id
        context_line = (
            f"[SGK Tin học 10 KNTT | Bài {record.bai_so}: {ten_bai} | "
            f"{record.muc} | Trang {record.printed_page} | {short_fig}]"
        )
        content = f"{context_line}\n{record.caption.strip()}\nMô tả: {record.description.strip()}"

        metadata = ChunkMetadata(
            doc_type="sgk",
            doc_name=self.doc_name,
            bai_so=record.bai_so,
            ten_bai=ten_bai,
            muc=record.muc,
            page_number=record.printed_page,
            loai_noi_dung=record.loai_noi_dung,
            yccd_ids=yccd_ids,
            modality="figure",
            figure_id=record.figure_id,
            image_path=image_path,
            figure_caption=record.caption.strip(),
        )
        return DocumentChunk(
            chunk_id=chunk_id,
            content=content,
            metadata=metadata,
            token_count=len(content.split()),
        )

    def build_chunks(
        self,
        manifest: FigureManifest,
        report: FigureExtractionReport | None = None,
    ) -> list[DocumentChunk]:
        """Build figure chunks for all reviewed figures in a manifest."""
        artifacts_by_id = (
            {artifact.figure_id: artifact for artifact in report.artifacts}
            if report is not None
            else {}
        )
        chunks: list[DocumentChunk] = []
        for record in manifest.figures:
            if not record.reviewed:
                continue
            artifact: ExtractedFigureArtifact | None = None
            if report is not None:
                artifact = artifacts_by_id.get(record.figure_id)
                if artifact is None:
                    raise FigureExtractionError(
                        f"Missing extracted PNG artifact for reviewed figure '{record.figure_id}'."
                    )
            chunks.append(self.build_chunk(record, artifact=artifact))
        return chunks

    def export_jsonl(
        self,
        chunks: Sequence[DocumentChunk],
        output_path: Path | None = None,
    ) -> Path:
        """Atomically write figure chunks to data/processed/figure_chunks.jsonl."""
        dest = output_path or self.config.figure_chunks_file
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".jsonl.tmp")
        payload = "\n".join(
            json.dumps(chunk.model_dump(mode="json"), ensure_ascii=False) for chunk in chunks
        )
        tmp.write_text(payload + ("\n" if payload else ""), encoding="utf-8")
        tmp.replace(dest)
        return dest

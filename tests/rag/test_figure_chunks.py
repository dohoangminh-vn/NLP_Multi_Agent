"""Unit and integration tests for FigureChunkBuilder, build-chunks CLI, and opt-in indexing."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pypdfium2")
pytest.importorskip("qdrant_client")

from src.rag.config import RAGConfig
from src.rag.exceptions import FigureManifestError
from src.rag.figures.__main__ import main as figures_cli_main
from src.rag.figures.chunk_builder import FigureChunkBuilder, load_figure_chunks
from src.rag.figures.manifest_repository import FigureManifestRepository, compute_file_sha256
from src.rag.figures.models import BoundingBox, FigureManifest, FigureRecord
from src.rag.hybrid_search import HybridSearchService
from src.rag.indexing import PersistentBM25Repository, QdrantVectorRepository
from src.rag.ingest import create_pipeline
from src.rag.models import ChunkMetadata, DocumentChunk
from src.rag.taxonomy import TaxonomyRepository
from src.rag.tokenizers import PyViVietnameseTokenizer

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class _KeywordFakeEmbeddings:
    """Deterministic 4-dim embedding provider for fast Qdrant + HybridSearch tests."""

    dimension = 4

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        lower = query.lower()
        return [
            1.0 if ("while" in lower or "sơ đồ" in lower or "hình 21.1" in lower) else 0.1,
            1.0 if "for" in lower else 0.1,
            1.0 if "if" in lower else 0.1,
            0.5,
        ]


@pytest.fixture
def taxonomy() -> TaxonomyRepository:
    return TaxonomyRepository.from_json_file(PROJECT_ROOT / "data" / "yccd_taxonomy.json")


def test_figure_chunk_builder_contextual_content_and_verbatim_citation(
    taxonomy: TaxonomyRepository,
    tmp_path: Path,
) -> None:
    builder = FigureChunkBuilder(taxonomy=taxonomy)
    record = FigureRecord(
        figure_id="fig21_1",
        bai_so=21,
        pdf_page=109,
        printed_page=108,
        muc="1. Lệnh lặp while",
        caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
        description="Kiểm tra điều kiện lặp; nhánh Đúng thực hiện khối lệnh rồi quay lại, nhánh Sai thoát.",
        bbox=BoundingBox(x0=80.0, y0=150.0, x1=320.0, y1=320.0),
        reviewed=True,
    )

    chunk = builder.build_chunk(record)
    assert chunk.chunk_id == "sgk_b21_p0108_fig21_1"
    assert chunk.metadata.modality == "figure"
    assert chunk.metadata.figure_id == "fig21_1"
    assert chunk.metadata.image_path == "data/processed/figures/sgk_b21_p0108_fig21_1.png"
    assert chunk.metadata.figure_caption == "Hình 21.1. Sơ đồ khối lệnh lặp while"
    assert chunk.metadata.loai_noi_dung == "ly_thuyet"
    assert "F10.B21.YC1" in chunk.metadata.yccd_ids
    assert "[SGK Tin học 10 KNTT | Bài 21:" in chunk.content
    assert "Mô tả: Kiểm tra điều kiện lặp" in chunk.content
    assert "base64" not in chunk.content.lower()

    citation = chunk.to_source_citation()
    assert citation.quoted_text == "Hình 21.1. Sơ đồ khối lệnh lặp while"
    assert citation.page_number == 108

    out_jsonl = builder.export_jsonl([chunk], output_path=tmp_path / "figure_chunks.jsonl")
    reloaded = load_figure_chunks(out_jsonl)
    assert reloaded == [chunk]

    unreviewed = record.model_copy(update={"reviewed": False})
    with pytest.raises(FigureManifestError, match="unreviewed"):
        builder.build_chunk(unreviewed)


def test_cli_build_chunks_and_opt_in_ingest_and_scoped_hybrid_search(
    taxonomy: TaxonomyRepository,
    tmp_path: Path,
) -> None:
    sgk_pdf = PROJECT_ROOT / "data" / "raw_pdfs" / "sgk-tin-hoc-10-kntt-unicode.pdf"
    sha = compute_file_sha256(sgk_pdf)
    manifest = FigureManifest(
        source_pdf="data/raw_pdfs/sgk-tin-hoc-10-kntt-unicode.pdf",
        source_sha256=sha,
        printed_page_offset=1,
        figures=[
            FigureRecord(
                figure_id="fig20_1",
                bai_so=20,
                pdf_page=106,
                printed_page=105,
                muc="1. Lệnh lặp for",
                caption="Hình 20.1. Sơ đồ khối lệnh lặp for",
                description="Duyệt lần lượt từng phần tử trong range(n).",
                bbox=BoundingBox(x0=80.0, y0=150.0, x1=320.0, y1=320.0),
                reviewed=True,
            ),
            FigureRecord(
                figure_id="fig21_1",
                bai_so=21,
                pdf_page=109,
                printed_page=108,
                muc="1. Lệnh lặp while",
                caption="Hình 21.1. Sơ đồ khối lệnh lặp while",
                description="Kiểm tra điều kiện lặp; nhánh Đúng thực hiện khối lệnh, nhánh Sai thoát.",
                bbox=BoundingBox(x0=80.0, y0=150.0, x1=320.0, y1=320.0),
                reviewed=True,
            ),
        ],
    )
    manifest_path = tmp_path / "sgk_figures.json"
    out_dir = tmp_path / "figures"
    report_path = tmp_path / "figures_report.json"
    chunks_jsonl = tmp_path / "figure_chunks.jsonl"

    FigureManifestRepository().save(manifest, path=manifest_path)
    assert (
        figures_cli_main(
            ["extract", "--manifest", str(manifest_path), "--out-dir", str(out_dir), "--report", str(report_path)]
        )
        == 0
    )
    assert (
        figures_cli_main(
            [
                "build-chunks",
                "--manifest",
                str(manifest_path),
                "--out-dir",
                str(out_dir),
                "--report",
                str(report_path),
                "--out",
                str(chunks_jsonl),
            ]
        )
        == 0
    )

    fig_chunks = load_figure_chunks(chunks_jsonl)
    assert [c.chunk_id for c in fig_chunks] == [
        "sgk_b20_p0105_fig20_1",
        "sgk_b21_p0108_fig21_1",
    ]

    # Verify opt-in flag in composition root create_pipeline
    cfg_off = RAGConfig(include_figures_in_index=False, figure_chunks_file=chunks_jsonl)
    pipe_off = create_pipeline(cfg_off, dry_run=True)
    assert pipe_off.extra_chunks == []

    cfg_on = RAGConfig(include_figures_in_index=True, figure_chunks_file=chunks_jsonl)
    pipe_on = create_pipeline(cfg_on, dry_run=True)
    assert len(pipe_on.extra_chunks) == 2

    # Verify Dual-Index + HybridSearchService retrieves figure chunk and enforces bai_so <= target_bai
    text_chunk = DocumentChunk(
        chunk_id="sgk_b20_p0105_c001",
        content="Câu lệnh lặp for với vùng giá trị range(n) dùng khi biết trước số lần lặp.",
        metadata=ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống",
            bai_so=20,
            ten_bai="Câu lệnh lặp For",
            muc="1. Lệnh lặp for",
            page_number=105,
            loai_noi_dung="ly_thuyet",
            yccd_ids=["F10.B20.YC1"],
        ),
        token_count=16,
    )
    all_chunks = [text_chunk, *fig_chunks]

    bm25 = PersistentBM25Repository(PyViVietnameseTokenizer())
    bm25.build_index(all_chunks)
    embedder = _KeywordFakeEmbeddings()
    vector = QdrantVectorRepository(tmp_path / "qdrant", "test_figures", embedder.dimension)
    try:
        vector.upsert_chunks(all_chunks, embedder.embed_texts([c.content for c in all_chunks]))
        hybrid = HybridSearchService(bm25=bm25, vector=vector, embeddings=embedder)

        hits_b21 = hybrid.search("sơ đồ khối vòng lặp while Hình 21.1", target_bai=21, top_k=5)
        assert any(c.chunk_id == "sgk_b21_p0108_fig21_1" for c, _ in hits_b21)

        hits_b20 = hybrid.search("sơ đồ khối vòng lặp while Hình 21.1", target_bai=20, top_k=5)
        assert all(c.metadata.bai_so <= 20 for c, _ in hits_b20)
        assert not any(c.chunk_id == "sgk_b21_p0108_fig21_1" for c, _ in hits_b20)
    finally:
        vector.close()

"""Central configuration for RAG ingestion, indexing, and search."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ImportError:  # pragma: no cover - lightweight venv without pydantic-settings
    from pydantic import BaseModel as BaseSettings
    from pydantic import ConfigDict as _ConfigDict

    def SettingsConfigDict(**kwargs):  # type: ignore[misc]
        kwargs.pop("env_prefix", None)
        return _ConfigDict(**kwargs)


class RAGConfig(BaseSettings):
    """Configuration settings for the RAG subsystem.

    Values can be overridden using environment variables with prefix 'RAG_'.
    """

    model_config = SettingsConfigDict(env_prefix="RAG_", extra="ignore")

    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parents[2])

    # Data paths
    raw_pdfs_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "raw_pdfs"
    )
    processed_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "processed"
    )
    indexes_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "indexes"
    )
    taxonomy_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "data"
        / "yccd_taxonomy.json"
    )
    manifest_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "data"
        / "raw_pdfs"
        / "manifest.json"
    )

    workbook_review_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "review" / "sbt"
    )
    curriculum_mapping_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "data"
        / "ct2018_lesson_mapping.json"
    )

    # Chunking parameters
    default_chunk_size: int = 500
    default_chunk_overlap: int = 50
    group_examples_atomically: bool = False
    max_grouped_chunk_size: int = Field(default=1600, ge=300)
    grouped_chunks_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "data"
        / "processed"
        / "chunks_grouped.jsonl"
    )
    parser_batch_pages: int = Field(default=6, ge=1)
    sgk_printed_page_offset: int = Field(default=1, ge=0)
    textbook_layout_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "review" / "sgk_layout.json"
    )

    # Figure chunking parameters (Step 1 multimodal expansion; opt-in via flag)
    figures_manifest_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "review" / "sgk_figures.json"
    )
    figures_output_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "processed" / "figures"
    )
    figure_chunks_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "processed" / "figure_chunks.jsonl"
    )
    figures_report_file: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "data" / "processed" / "figures_report.json"
    )
    figure_render_dpi: int = Field(default=300, ge=72, le=600)
    include_figures_in_index: bool = False
    require_visual_evidence: bool = False
    require_exercise_evidence: bool = False

    # Index parameters
    bm25_index_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "data"
        / "indexes"
        / "bm25"
    )
    qdrant_storage_path: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "data"
        / "indexes"
        / "qdrant"
    )
    qdrant_collection_name: str = "cs10_curriculum"
    embedding_model_name: str = "bkai-foundation-models/vietnamese-bi-encoder"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # Domain bounds (Topic F: Lessons 16-29)
    min_lesson: int = 16
    max_lesson: int = 29

    @classmethod
    def for_production_runtime(cls, **overrides: object) -> RAGConfig:
        """Return runtime configuration using grouped examples and reviewed figure chunks."""
        defaults: dict[str, object] = {
            "group_examples_atomically": True,
            "include_figures_in_index": True,
            "require_visual_evidence": True,
        }
        defaults.update(overrides)
        return cls(**defaults)

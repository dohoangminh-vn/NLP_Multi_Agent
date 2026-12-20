"""Isolated V0 / V1 / V2 variant factory with strict Dev / Held-out Test split."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.agents.critic import CriticAgent
from src.agents.detail_designer import DetailDesigner
from src.agents.outline_planner import OutlinePlanner
from src.agents.pedagogy_enrichment import (
    JsonPedagogicalEnrichmentRepository,
    NullPedagogicalEnrichmentProvider,
)
from src.agents.profiler import ClassProfiler
from src.agents.retriever import (
    WorkflowRetrieverAdapter,
    build_curriculum_retriever,
)
from src.rag.config import RAGConfig
from src.rag.figures.catalog import ManifestFigureCatalog
from src.rag.figures.chunk_builder import load_figure_chunks
from src.rag.indexing import PersistentBM25Repository
from src.rag.models import DocumentChunk
from src.rag.taxonomy import TaxonomyRepository
from src.rag.tokenizers import PyViVietnameseTokenizer
from src.schemas import CriticReport, LessonPlan5512, LessonRequest, SourceCitation
from src.utils.docx_exporter import export_lesson_docx
from src.utils.llm import LLMClient

VariantId = Literal["V0", "V1", "V2"]

# CS329Z Lecture 13: strict separation between Dev (diagnostic) and Held-out Test
DEV_LESSONS: tuple[int, ...] = (16, 19, 20, 21)
TEST_LESSONS: tuple[int, ...] = (17, 18, 22, 23, 24, 25, 26, 27, 28, 29)


@dataclass(frozen=True)
class VariantRunOutput:
    """Complete output of running one variant on one LessonRequest."""

    variant_id: VariantId
    request: LessonRequest
    retrieved_chunks: list[SourceCitation]
    plan: LessonPlan5512
    critic_report: CriticReport
    docx_bytes: bytes


class VariantBundle:
    """Self-contained isolated pipeline for one ablation variant (V0, V1, or V2)."""

    def __init__(
        self,
        *,
        variant_id: VariantId,
        retriever: WorkflowRetrieverAdapter,
        profiler: ClassProfiler,
        outline_planner: OutlinePlanner,
        designer: DetailDesigner,
        critic: CriticAgent,
    ) -> None:
        self.variant_id = variant_id
        self.retriever = retriever
        self.profiler = profiler
        self.outline_planner = outline_planner
        self.designer = designer
        self.critic = critic

    def run_lesson(self, request: LessonRequest) -> VariantRunOutput:
        """Execute Retriever -> Profiler -> Outline -> Designer -> Critic -> DOCX."""
        retrieved_chunks = self.retriever.retrieve(request)
        profile = json.loads(self.profiler({"request": request})["bloom_matrix_json"])
        outline = self.outline_planner.plan(request, profile, retrieved_chunks)
        outline = outline.model_copy(update={"is_approved": True})

        plan = self.designer.design(request, outline, profile, retrieved_chunks)
        if plan is None:
            raise RuntimeError(
                f"Variant {self.variant_id} produced None plan for lesson {request.target_bai}."
            )
        review = self.critic.review(request, plan, retrieved_chunks)
        docx_bytes = export_lesson_docx(request, plan)
        return VariantRunOutput(
            variant_id=self.variant_id,
            request=request,
            retrieved_chunks=retrieved_chunks,
            plan=plan,
            critic_report=review.report,
            docx_bytes=docx_bytes,
        )


def _load_jsonl_chunks(path: Path) -> list[DocumentChunk]:
    return [
        DocumentChunk.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


class AblationVariantFactory:
    """Builds isolated V0, V1, V2 variants without mutating global shared state."""

    def __init__(self, base_config: RAGConfig | None = None) -> None:
        self._base_config = base_config or RAGConfig()
        self._taxonomy = TaxonomyRepository.from_json_file(self._base_config.taxonomy_file)
        self._tokenizer = PyViVietnameseTokenizer()
        self._legacy_bm25: PersistentBM25Repository | None = None
        self._mm_bm25: PersistentBM25Repository | None = None
        self._figure_catalog: ManifestFigureCatalog | None = None

    def _get_legacy_bm25(self) -> PersistentBM25Repository:
        if self._legacy_bm25 is None:
            chunks = _load_jsonl_chunks(self._base_config.processed_dir / "chunks.jsonl")
            repo = PersistentBM25Repository(self._tokenizer)
            repo.build_index(chunks)
            self._legacy_bm25 = repo
        return self._legacy_bm25

    def _get_multimodal_bm25(self) -> PersistentBM25Repository:
        if self._mm_bm25 is None:
            grouped_path = self._base_config.grouped_chunks_file
            text_path = (
                grouped_path
                if grouped_path.is_file()
                else (self._base_config.processed_dir / "chunks.jsonl")
            )
            chunks = _load_jsonl_chunks(text_path)
            if self._base_config.figure_chunks_file.is_file():
                chunks.extend(load_figure_chunks(self._base_config.figure_chunks_file))
            repo = PersistentBM25Repository(self._tokenizer)
            repo.build_index(chunks)
            self._mm_bm25 = repo
        return self._mm_bm25

    def _get_figure_catalog(self) -> ManifestFigureCatalog:
        if self._figure_catalog is None:
            self._figure_catalog = ManifestFigureCatalog.from_config(
                self._base_config, verify_source_sha256=False
            )
        return self._figure_catalog

    def build(
        self,
        variant_id: VariantId,
        *,
        llm: LLMClient | None = None,
    ) -> VariantBundle:
        """Construct an isolated VariantBundle for V0, V1, or V2."""
        if variant_id == "V0":
            cfg = self._base_config.model_copy(
                update={
                    "group_examples_atomically": False,
                    "include_figures_in_index": False,
                    "require_visual_evidence": False,
                }
            )
            bm25 = self._get_legacy_bm25()
            retriever_core = build_curriculum_retriever(
                cfg, bm25, self._taxonomy, max_attempts=3, top_k=5
            )
            enrichment_provider = NullPedagogicalEnrichmentProvider()
        elif variant_id == "V1":
            cfg = self._base_config.model_copy(
                update={
                    "group_examples_atomically": True,
                    "include_figures_in_index": True,
                    "require_visual_evidence": True,
                }
            )
            bm25 = self._get_multimodal_bm25()
            retriever_core = build_curriculum_retriever(
                cfg,
                bm25,
                self._taxonomy,
                figure_catalog=self._get_figure_catalog(),
                max_attempts=3,
                top_k=5,
            )
            enrichment_provider = NullPedagogicalEnrichmentProvider()
        elif variant_id == "V2":
            cfg = self._base_config.model_copy(
                update={
                    "group_examples_atomically": True,
                    "include_figures_in_index": True,
                    "require_visual_evidence": True,
                }
            )
            bm25 = self._get_multimodal_bm25()
            retriever_core = build_curriculum_retriever(
                cfg,
                bm25,
                self._taxonomy,
                figure_catalog=self._get_figure_catalog(),
                max_attempts=3,
                top_k=5,
            )
            enrichment_provider = JsonPedagogicalEnrichmentRepository()
        else:
            raise ValueError(f"Unknown ablation variant: {variant_id!r}")

        return VariantBundle(
            variant_id=variant_id,
            retriever=WorkflowRetrieverAdapter(retriever_core, bm25),
            profiler=ClassProfiler(),
            outline_planner=OutlinePlanner(llm=llm),
            designer=DetailDesigner(llm=llm, enrichment_provider=enrichment_provider),
            critic=CriticAgent(llm=llm),
        )

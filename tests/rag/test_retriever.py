"""Coverage, query refinement, and graph state handoff for curriculum retrieval."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from src.agents.retriever import CurriculumRetriever
from src.rag.exceptions import SyllabusScopeViolationError
from src.rag.models import ChunkMetadata, DocumentChunk
from src.rag.taxonomy import TaxonomyRepository

TAXONOMY = TaxonomyRepository.from_json_file(Path("data/yccd_taxonomy.json"))


def chunk(name: str, content_type: str, yccd: list[str], lesson: int = 20) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=name,
        content=f"Nguyên văn {name} về câu lệnh for.",
        metadata=ChunkMetadata(
            doc_type="sgk", doc_name="SGK Tin học 10", bai_so=lesson,
            ten_bai="Câu lệnh lặp For", muc=f"Mục {name}", page_number=105,
            loai_noi_dung=content_type, yccd_ids=yccd,
        ),
    )


THEORY = chunk("theory", "ly_thuyet", ["F10.B20.YC1"])
EXAMPLE = chunk("example", "vi_du", ["F10.B20.YC2"])


def test_complete_evidence_stops_after_one_search_and_updates_only_own_state() -> None:
    search = Mock()
    search.search.return_value = [(THEORY, 0.8), (EXAMPLE, 0.7)]
    retriever = CurriculumRetriever(search, TAXONOMY)

    result = retriever.retrieve(20, "Bài 20 for")

    assert result.coverage.is_complete
    assert result.attempts == 1
    assert len(result.retrieved_chunks) == 2
    assert result.retrieved_chunks[0].model_dump() == {
        "doc_name": "SGK Tin học 10", "bai_so": 20,
        "section_title": "Mục theory", "page_number": 105,
        "quoted_text": THEORY.content,
    }
    search.search.assert_called_once_with("Bài 20 for", target_bai=20, top_k=5)
    assert list(retriever({"request": {"target_bai": 20, "topic_name": "for"}})) == [
        "retrieved_chunks"
    ]


def test_missing_requirements_are_rewritten_and_evidence_accumulates() -> None:
    search = Mock()
    search.search.side_effect = [[(THEORY, 0.8)], [(EXAMPLE, 0.9)]]
    result = CurriculumRetriever(search, TAXONOMY).retrieve(20, "for")

    assert result.coverage.is_complete
    assert result.attempts == 2
    assert len(result.retrieved_chunks) == 2
    assert "F10.B20.YC2" not in search.search.call_args_list[1].args[0]
    assert "tính tổng" in search.search.call_args_list[1].args[0]
    assert all(call.kwargs["target_bai"] == 20 for call in search.search.call_args_list)


def test_exhausted_search_reports_missing_content_and_stops(caplog: pytest.LogCaptureFixture) -> None:
    search = Mock()
    search.search.return_value = [(THEORY, 0.8)]
    result = CurriculumRetriever(search, TAXONOMY, max_attempts=3).retrieve(20, "for")

    assert result.attempts == 3
    assert result.coverage.missing_yccd_ids == ("F10.B20.YC2",)
    assert result.coverage.missing_example
    assert not result.coverage.missing_context
    assert len(result.retrieved_chunks) == 1
    assert "retrieval incomplete" in caplog.text
    assert search.search.call_count == 3


def test_future_lesson_is_rejected_before_citation_export() -> None:
    search = Mock()
    search.search.return_value = [(chunk("future", "vi_du", [], lesson=21), 1.0)]
    with pytest.raises(SyllabusScopeViolationError):
        CurriculumRetriever(search, TAXONOMY).retrieve(20, "for")

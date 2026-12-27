"""Unit tests for Structure-Aware Example/Activity Grouping and SourceCitation multimodal fields."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.rag.chunking.hierarchical_chunker import HierarchicalCurriculumChunker
from src.rag.config import RAGConfig
from src.rag.models import ChunkMetadata, DocumentChunk, ParsedPage, SourceCitation
from src.rag.taxonomy import TaxonomyRepository

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def taxonomy() -> TaxonomyRepository:
    return TaxonomyRepository.from_json_file(PROJECT_ROOT / "data" / "yccd_taxonomy.json")


def test_source_citation_text_omits_none_figure_fields_for_p2p_compatibility() -> None:
    text_chunk = DocumentChunk(
        chunk_id="sgk_b21_p0108_c001",
        content="Cú pháp câu lệnh lặp while <điều kiện>: <khối lệnh>",
        metadata=ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK Tin học 10 KNTT",
            bai_so=21,
            ten_bai="Câu lệnh lặp While",
            muc="1. Lệnh lặp while",
            page_number=108,
            loai_noi_dung="ly_thuyet",
        ),
    )
    citation = text_chunk.to_source_citation(quoted_text=text_chunk.content)
    assert citation.image_path is None
    assert citation.figure_caption is None
    dumped = citation.model_dump()
    assert set(dumped.keys()) == {
        "doc_name",
        "bai_so",
        "section_title",
        "page_number",
        "quoted_text",
    }


def test_source_citation_figure_includes_image_path_and_caption() -> None:
    fig_chunk = DocumentChunk(
        chunk_id="sgk_b21_p0108_fig21_1",
        content="[SGK | Bài 21 | Trang 108] Hình 21.1. Sơ đồ khối của câu lệnh lặp while\nMô tả...",
        metadata=ChunkMetadata(
            doc_type="sgk",
            doc_name="SGK Tin học 10 KNTT",
            bai_so=21,
            ten_bai="Câu lệnh lặp While",
            muc="1. Lệnh lặp while",
            page_number=108,
            loai_noi_dung="ly_thuyet",
            modality="figure",
            figure_id="fig21_1",
            image_path="data/processed/figures/sgk_b21_p0108_fig21_1.png",
            figure_caption="Hình 21.1. Sơ đồ khối của câu lệnh lặp while",
        ),
    )
    citation = fig_chunk.to_source_citation()
    assert citation.quoted_text == "Hình 21.1. Sơ đồ khối của câu lệnh lặp while"
    assert citation.image_path == "data/processed/figures/sgk_b21_p0108_fig21_1.png"
    assert citation.figure_caption == "Hình 21.1. Sơ đồ khối của câu lệnh lặp while"
    dumped = citation.model_dump()
    assert dumped["image_path"] == "data/processed/figures/sgk_b21_p0108_fig21_1.png"
    assert dumped["figure_caption"] == "Hình 21.1. Sơ đồ khối của câu lệnh lặp while"
    # Round-trip validation preserves all fields
    reloaded = SourceCitation.model_validate(dumped)
    assert reloaded == citation


def test_grouped_mode_keeps_example_prompt_code_and_explanation_in_one_chunk(
    taxonomy: TaxonomyRepository,
) -> None:
    markdown = """# BÀI 21: CÂU LỆNH LẶP WHILE

## 1. Lệnh lặp while

Ví dụ 1: Viết chương trình tính tổng các số nguyên từ 1 đến n bằng câu lệnh lặp while.

```python
n = int(input("Nhập n: "))
s = 0
k = 1
while k <= n:
    s = s + k
    k = k + 1
print("Tổng =", s)
```

Giải thích: Biến k khởi tạo bằng 1, sau mỗi vòng lặp tăng thêm 1 cho đến khi k > n thì dừng.
"""
    page = ParsedPage(
        doc_type="sgk",
        doc_name="SGK Tin học 10 KNTT",
        page_number=108,
        markdown_content=markdown,
        bai_so=21,
        ten_bai="Câu lệnh lặp While",
    )

    # Legacy mode (default False) splits prompt / code / explanation into 3 chunks
    legacy_chunker = HierarchicalCurriculumChunker(
        taxonomy_provider=taxonomy, max_chunk_size=300
    )
    legacy_chunks = legacy_chunker.chunk_pages([page])
    assert len(legacy_chunks) == 3

    # Grouped mode (opt-in True) keeps prompt + code + explanation in 1 atomic chunk
    grouped_chunker = HierarchicalCurriculumChunker(
        taxonomy_provider=taxonomy,
        max_chunk_size=300,
        group_examples_atomically=True,
    )
    grouped_chunks = grouped_chunker.chunk_pages([page])
    assert len(grouped_chunks) == 1
    chunk = grouped_chunks[0]
    assert "Ví dụ 1:" in chunk.content
    assert "while k <= n:" in chunk.content
    assert "Giải thích:" in chunk.content
    assert chunk.metadata.loai_noi_dung == "vi_du"


def test_grouped_mode_separates_distinct_examples_and_preserves_tables(
    taxonomy: TaxonomyRepository,
) -> None:
    markdown = """# BÀI 19: CÂU LỆNH RẼ NHÁNH IF

## 1. Biểu thức lôgic

Hoạt động 1: Quan sát bảng toán tử so sánh dưới đây.

| Toán tử | Ý nghĩa |
|---|---|
| == | Bằng nhau |
| != | Khác nhau |

Nhận xét: Kết quả của biểu thức so sánh luôn có kiểu bool (True hoặc False).

Ví dụ 2: Kiểm tra số chẵn lẻ bằng câu lệnh if.

```python
n = int(input())
if n % 2 == 0:
    print("Chẵn")
```

Kết quả in ra Chẵn khi n chia hết cho 2.
"""
    page = ParsedPage(
        doc_type="sgk",
        doc_name="SGK Tin học 10 KNTT",
        page_number=100,
        markdown_content=markdown,
        bai_so=19,
        ten_bai="Câu lệnh rẽ nhánh If",
    )

    chunker = HierarchicalCurriculumChunker(
        config=RAGConfig(group_examples_atomically=True),
        taxonomy_provider=taxonomy,
        max_chunk_size=300,
    )
    chunks = chunker.chunk_pages([page])
    assert len(chunks) == 2

    assert "Hoạt động 1:" in chunks[0].content
    assert "| == | Bằng nhau |" in chunks[0].content
    assert "Nhận xét:" in chunks[0].content

    assert "Ví dụ 2:" in chunks[1].content
    assert "if n % 2 == 0:" in chunks[1].content
    assert "Kết quả in ra Chẵn" in chunks[1].content
    assert chunks[1].metadata.loai_noi_dung == "vi_du"


def test_grouped_mode_preserves_inline_example_headings_and_trailing_theory_box(
    taxonomy: TaxonomyRepository,
) -> None:
    markdown = """# BÀI 26: HÀM TRONG PYTHON

## 2. Thiết lập các hàm tự định nghĩa

Ngoài các hàm thiết kế sẵn, Python còn cho phép người dùng tự thiết lập các hàm của riêng mình.

## Hoạt động 2 Cách thiết lập hàm trong Python

## Ví dụ 1. Cách viết hàm có trả lại giá trị.

```pycon
>>> def inc(n):
    return n + 1
>>> inc(3)
4
```

Tên hàm: inc.

Tham số hàm: số n.

Giá trị trả lại: số n + 1.

Hàm trong Python được định nghĩa bằng từ khoá def, theo sau là tên hàm. Khối lệnh mô tả hàm được viết sau dấu hai chấm và viết lùi vào, thẳng hàng. Hàm có thể có hoặc không có giá trị trả lại sau từ khoá return.
"""
    page = ParsedPage(
        doc_type="sgk",
        doc_name="SGK Tin học 10 KNTT",
        page_number=128,
        markdown_content=markdown,
        bai_so=26,
        ten_bai="Hàm trong Python",
    )

    chunker = HierarchicalCurriculumChunker(
        config=RAGConfig(group_examples_atomically=True),
        taxonomy_provider=taxonomy,
        max_chunk_size=300,
    )
    chunks = chunker.chunk_pages([page])

    types = [c.metadata.loai_noi_dung for c in chunks]
    assert "ly_thuyet" in types
    assert "vi_du" in types

    ex_chunk = next(c for c in chunks if c.metadata.loai_noi_dung == "vi_du")
    assert "Ví dụ 1. Cách viết hàm có trả lại giá trị." in ex_chunk.content
    assert ">>> def inc(n):" in ex_chunk.content
    assert "Giá trị trả lại: số n + 1." in ex_chunk.content

    theory_box = chunks[-1]
    assert theory_box.metadata.loai_noi_dung == "ly_thuyet"
    assert "Hàm trong Python được định nghĩa bằng từ khoá def" in theory_box.content

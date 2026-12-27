"""Baseline environment and workspace layout smoke tests"""

import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_python_version_supported() -> None:
    """Ensure Python runtime is 3.11 or newer."""
    assert sys.version_info >= (3, 11)


def test_core_packages_importable() -> None:
    """Verify core dependencies required for EduPlan AI v2 are importable."""
    for pkg in ("pydantic", "pytest", "pypdf", "fastapi", "langgraph", "langchain", "rank_bm25"):
        module = importlib.import_module(pkg)
        assert module is not None


def test_rag_workspace_structure() -> None:
    """Verify required committed v2 corpus directories and files exist."""
    required_dirs = [
        PROJECT_ROOT / "data" / "processed",
        PROJECT_ROOT / "data" / "processed" / "figures",
        PROJECT_ROOT / "src" / "rag",
        PROJECT_ROOT / "tests" / "rag",
    ]
    for directory in required_dirs:
        assert directory.is_dir(), f"Missing required directory: {directory}"

    required_files = [
        PROJECT_ROOT / "data" / "processed" / "chunks_grouped.jsonl",
        PROJECT_ROOT / "data" / "processed" / "figure_chunks.jsonl",
        PROJECT_ROOT / "data" / "yccd_taxonomy.json",
        PROJECT_ROOT / "data" / "syllabus_rules.json",
    ]
    for path in required_files:
        assert path.is_file(), f"Missing required corpus file: {path}"

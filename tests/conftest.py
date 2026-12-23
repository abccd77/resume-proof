from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def examples(repo_root: Path) -> Path:
    gen = repo_root / "examples" / "generate_examples.py"
    pdf = repo_root / "examples" / "en" / "original.pdf"
    if not pdf.exists():
        import runpy

        runpy.run_path(str(gen), run_name="__main__")
    return repo_root / "examples"

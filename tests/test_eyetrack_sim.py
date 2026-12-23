from __future__ import annotations

from pathlib import Path

from resume_proof.extract import extract
from resume_proof.eyetrack_sim import compute_attention, simulate_file


def test_attention_is_deterministic(examples: Path):
    extracted = extract(examples / "en" / "original.md")
    a = compute_attention(extracted)
    b = compute_attention(extracted)
    assert a["grid"] == b["grid"]
    assert a["attention_score"] == b["attention_score"]


def test_top_third_gets_more_mass_than_bottom(examples: Path):
    extracted = extract(examples / "en" / "original.md")
    att = compute_attention(extracted)
    grid = att["grid"]
    rows = att["rows"]
    cols = att["cols"]
    top = sum(grid[r][c] for r in range(rows // 3) for c in range(cols))
    bottom = sum(grid[r][c] for r in range(2 * rows // 3, rows) for c in range(cols))
    assert top > bottom
    assert att["top_share"] > 0.33


def test_heatmap_png_written(examples: Path, tmp_path: Path):
    out = tmp_path / "eyetrack.png"
    result = simulate_file(examples / "en" / "original.pdf", out)
    assert out.exists()
    assert out.stat().st_size > 1000
    assert "heuristic" in result["disclaimer"].lower() or "Not an eye-tracker" in result["disclaimer"]


def test_zh_heatmap(examples: Path, tmp_path: Path):
    out = tmp_path / "zh-eyetrack.png"
    simulate_file(examples / "zh" / "original.md", out)
    assert out.exists()

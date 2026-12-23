from __future__ import annotations

from pathlib import Path

from resume_proof.extract import extract


def test_extract_markdown_blocks(examples: Path):
    result = extract(examples / "en" / "original.md")
    assert result["format"] == "md"
    assert result["blocks"]
    block = result["blocks"][0]
    for key in ("text", "x0", "y0", "x1", "y1", "font_size", "bold", "page"):
        assert key in block
    assert "Alex Chen" in result["text"]
    assert block["x1"] > block["x0"]
    assert block["y1"] > block["y0"]


def test_extract_pdf_has_font_and_bbox(examples: Path):
    result = extract(examples / "en" / "original.pdf")
    assert result["format"] == "pdf"
    assert result["char_count"] > 40
    assert any(b["font_size"] >= 11 for b in result["blocks"])
    assert any(b["bold"] for b in result["blocks"])
    assert all(b["page"] == 1 for b in result["blocks"])


def test_extract_docx(examples: Path):
    result = extract(examples / "en" / "original.docx")
    assert result["format"] == "docx"
    assert "Northstar Tech" in result["text"]
    assert result["blocks"][0]["source"] == "docx"


def test_extract_zh_markdown(examples: Path):
    result = extract(examples / "zh" / "original.md")
    assert "陈同学" in result["text"]
    assert "负责" in result["text"]


def test_two_column_markup(examples: Path):
    result = extract(examples / "en" / "fabricated.md")
    assert result["meta"]["two_column_markup"] is True
    xs = {round(b["x0"]) for b in result["blocks"]}
    assert len(xs) >= 2

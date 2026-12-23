from __future__ import annotations

from pathlib import Path

from resume_proof.jd_match import match_files, match_texts, tokenize


def test_tokenize_bilingual():
    tokens = tokenize("Python 看板 SQL")
    assert "python" in tokens
    assert "sql" in tokens
    assert any("看" in t or "看板" in t for t in tokens)


def test_missing_python_on_original(examples: Path):
    result = match_files(examples / "en" / "original.md", examples / "en" / "jd.md")
    missing = " ".join(result["missing_critical"]).lower()
    assert "python" in missing
    assert result["coverage_score"] < 100


def test_clean_covers_required(examples: Path):
    result = match_files(examples / "en" / "clean.md", examples / "en" / "jd.md")
    assert result["coverage_score"] >= 80
    assert not any(s.lower() == "python" for s in result["missing_critical"])


def test_zh_coverage(examples: Path):
    original = match_files(examples / "zh" / "original.md", examples / "zh" / "jd.md")
    clean = match_files(examples / "zh" / "clean.md", examples / "zh" / "jd.md")
    assert clean["coverage_score"] >= original["coverage_score"]
    assert any("python" in s.lower() or s.lower() == "python" for s in original["missing_critical"])


def test_honest_no_invented_match():
    resume = "Alex Chen uses spreadsheets"
    jd = "## Required\n- SQL\n- Python\n"
    result = match_texts(resume, jd)
    assert result["matched"] == []
    assert result["coverage_score"] == 0

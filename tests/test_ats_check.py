from __future__ import annotations

from pathlib import Path

from resume_proof.ats_check import check_file
from resume_proof.extract import extract
from resume_proof.ats_check import check_extracted


def test_two_column_pdf_scramble(examples: Path):
    result = check_file(examples / "en" / "two_column.pdf")
    ids = {f["id"] for f in result["findings"]}
    assert "multi_column" in ids
    assert result["scrambled"] is True
    assert result["ats_reads"] != result["human_reads"]
    # Naive order should mention a right-column skill near experience lines.
    assert "SKILLS" in result["ats_reads"] or "SQL" in result["ats_reads"]


def test_image_only_pdf(examples: Path):
    result = check_file(examples / "en" / "image_only.pdf")
    ids = {f["id"] for f in result["findings"]}
    assert "image_only_pdf" in ids
    assert result["ats_score"] < 90


def test_header_trap_pdf(examples: Path):
    result = check_file(examples / "en" / "header_trap.pdf")
    ids = {f["id"] for f in result["findings"]}
    assert "header_footer_contact" in ids


def test_missing_email_markdown(tmp_path: Path):
    path = tmp_path / "no_contact.md"
    path.write_text("# Alex Chen\n\n## EXPERIENCE\n- Delivered weekly reporting\n", encoding="utf-8")
    result = check_file(path)
    ids = {f["id"] for f in result["findings"]}
    assert "missing_email" in ids


def test_clean_single_column_pdf_has_contact(examples: Path):
    result = check_file(examples / "en" / "original.pdf")
    assert result["emails"]
    assert "alex.chen@example.com" in result["emails"][0]
    ids = {f["id"] for f in result["findings"]}
    assert "image_only_pdf" not in ids
    assert "missing_email" not in ids


def test_nonstandard_header_on_fabricated_md(examples: Path):
    extracted = extract(examples / "en" / "fabricated.md")
    result = check_extracted(extracted)
    ids = {f["id"] for f in result["findings"]}
    assert "multi_column" in ids
    assert "nonstandard_headers" in ids or "MY JOURNEY" in result.get("headers_seen", [])


def test_docx_header_trap(examples: Path):
    result = check_file(examples / "en" / "header_trap.docx")
    ids = {f["id"] for f in result["findings"]}
    assert "header_footer_contact" in ids

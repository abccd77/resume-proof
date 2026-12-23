#!/usr/bin/env python3
"""Deterministically generate fictional PDF/DOCX example files. Zero network."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resume_proof.common import load_font
from resume_proof.pdf_write import write_text_pdf

EX = Path(__file__).resolve().parent


def _docx_from_markdown(md_path: Path, docx_path: Path, header: str | None = None) -> None:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    if header:
        section = doc.sections[0]
        section.header.paragraphs[0].text = header
    for raw in md_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line == "<<<COL>>>":
            continue
        if line.startswith("# "):
            p = doc.add_heading(line[2:], level=0)
        elif line.startswith("## "):
            p = doc.add_heading(line[3:], level=1)
        elif line.startswith("- "):
            p = doc.add_paragraph(line[2:], style="List Bullet")
        else:
            p = doc.add_paragraph(line)
        for run in p.runs:
            run.font.size = Pt(11)
            run.font.name = "Calibri"
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))


def _en_single_column_pdf(path: Path) -> None:
    items = [
        {"text": "Alex Chen", "x": 72, "y": 56, "size": 20, "bold": True},
        {"text": "alex.chen@example.com | 555-0100 | Example City", "x": 72, "y": 84, "size": 11},
        {"text": "EXPERIENCE", "x": 72, "y": 120, "size": 13, "bold": True},
        {"text": "Northstar Tech - Analyst", "x": 72, "y": 142, "size": 11, "bold": True},
        {"text": "Responsible for weekly reporting for 4 stakeholders", "x": 84, "y": 162, "size": 11},
        {"text": "Helped maintain dashboards for the analytics team", "x": 84, "y": 180, "size": 11},
        {"text": "Worked on cleanup of 1200 duplicate records", "x": 84, "y": 198, "size": 11},
        {"text": "EDUCATION", "x": 72, "y": 236, "size": 13, "bold": True},
        {"text": "Example University - B.S. Example Studies", "x": 72, "y": 258, "size": 11},
        {"text": "SKILLS", "x": 72, "y": 296, "size": 13, "bold": True},
        {"text": "SQL, spreadsheets, stakeholder notes", "x": 72, "y": 318, "size": 11},
    ]
    write_text_pdf(path, items)


def _en_two_column_pdf(path: Path) -> None:
    items = [
        {"text": "Alex Chen", "x": 48, "y": 48, "size": 20, "bold": True},
        {"text": "alex.chen@example.com | 555-0100", "x": 48, "y": 76, "size": 11},
        {"text": "EXPERIENCE", "x": 48, "y": 116, "size": 13, "bold": True},
        {"text": "Northstar Tech - Analyst", "x": 48, "y": 140, "size": 11, "bold": True},
        {"text": "Responsible for weekly reporting", "x": 48, "y": 162, "size": 11},
        {"text": "Helped maintain dashboards", "x": 48, "y": 182, "size": 11},
        {"text": "Worked on cleanup of 1200 records", "x": 48, "y": 202, "size": 11},
        {"text": "EDUCATION", "x": 48, "y": 240, "size": 13, "bold": True},
        {"text": "Example University", "x": 48, "y": 262, "size": 11},
        {"text": "SKILLS", "x": 340, "y": 116, "size": 13, "bold": True},
        {"text": "SQL", "x": 340, "y": 140, "size": 11},
        {"text": "Spreadsheets", "x": 340, "y": 160, "size": 11},
        {"text": "Stakeholder notes", "x": 340, "y": 180, "size": 11},
        {"text": "Dashboard upkeep", "x": 340, "y": 200, "size": 11},
        {"text": "Sample warehouse hygiene", "x": 340, "y": 220, "size": 11},
    ]
    write_text_pdf(path, items)


def _header_trap_pdf(path: Path) -> None:
    items = [
        {"text": "alex.chen@example.com | 555-0100", "x": 72, "y": 24, "size": 9},
        {"text": "Alex Chen", "x": 72, "y": 80, "size": 20, "bold": True},
        {"text": "EXPERIENCE", "x": 72, "y": 120, "size": 13, "bold": True},
        {"text": "Northstar Tech - Analyst", "x": 72, "y": 144, "size": 11},
        {"text": "Delivered weekly reporting for 4 stakeholders", "x": 72, "y": 164, "size": 11},
        {"text": "EDUCATION", "x": 72, "y": 204, "size": 13, "bold": True},
        {"text": "Example University", "x": 72, "y": 226, "size": 11},
    ]
    write_text_pdf(path, items)


def _image_only_pdf(path: Path) -> None:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (612, 792), "white")
    draw = ImageDraw.Draw(img)
    font = load_font(22, bold=True, cjk=False)
    draw.text((72, 80), "Alex Chen", font=font, fill="black")
    draw.text((72, 120), "Image-only fictional resume page", font=load_font(14), fill="black")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PDF")


def main() -> int:
    _docx_from_markdown(EX / "en" / "original.md", EX / "en" / "original.docx")
    _docx_from_markdown(EX / "en" / "clean.md", EX / "en" / "clean.docx")
    _docx_from_markdown(
        EX / "en" / "original.md",
        EX / "en" / "header_trap.docx",
        header="alex.chen@example.com | 555-0100",
    )
    _docx_from_markdown(EX / "zh" / "original.md", EX / "zh" / "original.docx")
    _docx_from_markdown(EX / "zh" / "clean.md", EX / "zh" / "clean.docx")
    _en_single_column_pdf(EX / "en" / "original.pdf")
    _en_two_column_pdf(EX / "en" / "two_column.pdf")
    _header_trap_pdf(EX / "en" / "header_trap.pdf")
    _image_only_pdf(EX / "en" / "image_only.pdf")
    print("generated fictional PDF/DOCX examples")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

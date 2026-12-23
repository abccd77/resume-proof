"""Extract text blocks with bounding boxes from PDF, DOCX, or plain text."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from resume_proof.common import looks_like_header, normalize_ws, write_json

PAGE_W = 612.0
PAGE_H = 792.0
MARGIN = 72.0


def _block(
    text: str,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    font_size: float,
    bold: bool,
    page: int,
    source: str,
    kind: str = "text",
) -> dict[str, Any]:
    return {
        "text": text,
        "x0": round(float(x0), 2),
        "y0": round(float(y0), 2),
        "x1": round(float(x1), 2),
        "y1": round(float(y1), 2),
        "font_size": round(float(font_size), 2),
        "bold": bool(bold),
        "page": int(page),
        "source": source,
        "kind": kind,
    }


def _group_words_into_lines(words: list[dict[str, Any]], y_tol: float = 3.0) -> list[list[dict[str, Any]]]:
    if not words:
        return []
    ordered = sorted(words, key=lambda w: (round(float(w.get("top", 0)), 1), float(w.get("x0", 0))))
    lines: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = [ordered[0]]
    current_top = float(ordered[0].get("top", 0))
    for word in ordered[1:]:
        top = float(word.get("top", 0))
        if abs(top - current_top) <= y_tol:
            current.append(word)
        else:
            lines.append(sorted(current, key=lambda w: float(w.get("x0", 0))))
            current = [word]
            current_top = top
    lines.append(sorted(current, key=lambda w: float(w.get("x0", 0))))
    return lines


def _split_line_by_gap(line: list[dict[str, Any]], gap: float = 28.0) -> list[list[dict[str, Any]]]:
    if not line:
        return []
    chunks: list[list[dict[str, Any]]] = [[line[0]]]
    for word in line[1:]:
        prev = chunks[-1][-1]
        if float(word.get("x0", 0)) - float(prev.get("x1", 0)) >= gap:
            chunks.append([word])
        else:
            chunks[-1].append(word)
    return chunks


def extract_pdf(path: Path) -> dict[str, Any]:
    import pdfplumber

    blocks: list[dict[str, Any]] = []
    pages_meta: list[dict[str, Any]] = []
    tables_found = 0
    drawings = 0
    images = 0
    with pdfplumber.open(str(path)) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            width = float(page.width or PAGE_W)
            height = float(page.height or PAGE_H)
            pages_meta.append({"page": page_index, "width": width, "height": height})
            images += len(page.images or [])
            drawings += len(page.lines or []) + len(page.rects or [])
            try:
                tables = page.extract_tables() or []
            except Exception:
                tables = []
            tables_found += len([t for t in tables if t])
            words = page.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False) or []
            if not words:
                chars = page.chars or []
                words = [
                    {
                        "text": c.get("text", ""),
                        "x0": c.get("x0", 0),
                        "x1": c.get("x1", 0),
                        "top": c.get("top", 0),
                        "bottom": c.get("bottom", 0),
                        "fontname": c.get("fontname", ""),
                        "size": c.get("size", 11),
                    }
                    for c in chars
                    if str(c.get("text", "")).strip()
                ]
            for line in _group_words_into_lines(words):
                for chunk in _split_line_by_gap(line):
                    text = normalize_ws(" ".join(str(w.get("text", "")) for w in chunk))
                    if not text:
                        continue
                    fontname = str(chunk[0].get("fontname") or "")
                    size = float(chunk[0].get("size") or 11)
                    bold = "bold" in fontname.lower() or "black" in fontname.lower()
                    blocks.append(
                        _block(
                            text=text,
                            x0=min(float(w.get("x0", 0)) for w in chunk),
                            y0=min(float(w.get("top", 0)) for w in chunk),
                            x1=max(float(w.get("x1", 0)) for w in chunk),
                            y1=max(float(w.get("bottom", 0)) for w in chunk),
                            font_size=size,
                            bold=bold,
                            page=page_index,
                            source="pdf",
                        )
                    )
            for table in tables:
                for row in table or []:
                    for cell in row or []:
                        cell_text = normalize_ws(str(cell or ""))
                        if cell_text:
                            blocks.append(
                                _block(
                                    text=cell_text,
                                    x0=MARGIN,
                                    y0=MARGIN,
                                    x1=width - MARGIN,
                                    y1=MARGIN + 12,
                                    font_size=10,
                                    bold=False,
                                    page=page_index,
                                    source="pdf",
                                    kind="table",
                                )
                            )
    text = "\n".join(b["text"] for b in blocks if b["kind"] != "table")
    image_only = (not text.strip()) and (images > 0 or len(pages_meta) > 0)
    if not text.strip() and images == 0 and drawings == 0:
        image_only = True
    return {
        "path": str(path),
        "format": "pdf",
        "pages": pages_meta,
        "blocks": blocks,
        "text": text,
        "meta": {
            "tables": tables_found,
            "images": images,
            "drawings": drawings,
            "image_only": bool(image_only and len(text.strip()) <= 12),
            "headers": [],
            "footers": [],
            "textboxes": 0,
        },
    }


def _docx_run_info(paragraph) -> tuple[float, bool]:
    size = 11.0
    bold = False
    for run in paragraph.runs:
        if run.font.size is not None:
            size = float(run.font.size.pt)
        if run.bold:
            bold = True
        if run.font.bold:
            bold = True
    style_name = (paragraph.style.name or "") if paragraph.style is not None else ""
    if style_name.lower().startswith("heading") or style_name.lower() in {"title"}:
        bold = True
        size = max(size, 14.0 if "1" in style_name or style_name.lower() == "title" else 12.0)
    return size, bold


def _estimate_wrap(text: str, font_size: float, width: float) -> int:
    avg = max(font_size * 0.58, 5.0)
    chars_per_line = max(int(width / avg), 8)
    if not text:
        return 1
    return max(1, (len(text) + chars_per_line - 1) // chars_per_line)


def extract_docx(path: Path) -> dict[str, Any]:
    from docx import Document
    from docx.oxml.ns import qn

    doc = Document(str(path))
    blocks: list[dict[str, Any]] = []
    headers: list[str] = []
    footers: list[str] = []
    textboxes = 0
    tables_found = len(doc.tables)
    y = MARGIN
    page = 1
    usable_w = PAGE_W - 2 * MARGIN

    def new_page() -> None:
        nonlocal y, page
        page += 1
        y = MARGIN

    for section in doc.sections:
        for p in section.header.paragraphs:
            t = normalize_ws(p.text)
            if t:
                headers.append(t)
                blocks.append(
                    _block(t, MARGIN, 28, PAGE_W - MARGIN, 44, 9, False, 1, "docx", "header")
                )
        for p in section.footer.paragraphs:
            t = normalize_ws(p.text)
            if t:
                footers.append(t)
                blocks.append(
                    _block(
                        t,
                        MARGIN,
                        PAGE_H - 40,
                        PAGE_W - MARGIN,
                        PAGE_H - 24,
                        9,
                        False,
                        1,
                        "docx",
                        "footer",
                    )
                )

    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag
        if tag == qn("w:p"):
            texts = [node.text or "" for node in child.iter(qn("w:t"))]
            text = normalize_ws("".join(texts))
            # map back to paragraph object when possible
            size, bold = 11.0, False
            for p in doc.paragraphs:
                if normalize_ws(p.text) == text and text:
                    size, bold = _docx_run_info(p)
                    break
            if looks_like_header(text):
                bold = True
                size = max(size, 13.0)
            if not text:
                y += 8
                continue
            lines = _estimate_wrap(text, size, usable_w)
            height = lines * size * 1.35
            if y + height > PAGE_H - MARGIN:
                new_page()
            blocks.append(
                _block(text, MARGIN, y, MARGIN + usable_w, y + height, size, bold, page, "docx")
            )
            y += height + 4
        elif tag == qn("w:tbl"):
            rows = child.findall(qn("w:tr"))
            col_count = 1
            if rows:
                col_count = max(len(rows[0].findall(qn("w:tc"))), 1)
            col_w = usable_w / col_count
            for tr in rows:
                cells = tr.findall(qn("w:tc"))
                row_h = 16.0
                if y + row_h > PAGE_H - MARGIN:
                    new_page()
                for i, tc in enumerate(cells):
                    cell_text = normalize_ws("".join(n.text or "" for n in tc.iter(qn("w:t"))))
                    if not cell_text:
                        continue
                    x0 = MARGIN + i * col_w
                    blocks.append(
                        _block(
                            cell_text,
                            x0,
                            y,
                            x0 + col_w - 6,
                            y + row_h,
                            10,
                            False,
                            page,
                            "docx",
                            "table",
                        )
                    )
                y += row_h + 2
            y += 8

    xml = doc.element.xml
    textboxes = xml.count("w:txbxContent") + xml.count("v:textbox")

    text_blocks = [b for b in blocks if b["kind"] in {"text", "header", "footer"}]
    text = "\n".join(b["text"] for b in text_blocks)
    pages_meta = [{"page": i, "width": PAGE_W, "height": PAGE_H} for i in range(1, page + 1)]
    return {
        "path": str(path),
        "format": "docx",
        "pages": pages_meta,
        "blocks": blocks,
        "text": text,
        "meta": {
            "tables": tables_found,
            "images": 0,
            "drawings": 0,
            "image_only": False,
            "headers": headers,
            "footers": footers,
            "textboxes": textboxes,
        },
    }


def extract_text(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    blocks: list[dict[str, Any]] = []
    y = MARGIN
    page = 1
    usable_w = PAGE_W - 2 * MARGIN
    two_col = "<<<COL>>>" in raw
    left_lines: list[str] = []
    right_lines: list[str] = []
    if two_col:
        left, _, right = raw.partition("<<<COL>>>")
        left_lines = left.splitlines()
        right_lines = right.splitlines()
    lines = raw.splitlines() if not two_col else []

    def emit(text: str, x0: float, x1: float, size: float, bold: bool) -> None:
        nonlocal y, page
        lines = _estimate_wrap(text, size, max(x1 - x0, 40))
        height = lines * size * 1.35
        if y + height > PAGE_H - MARGIN:
            page += 1
            y = MARGIN
        blocks.append(_block(text, x0, y, x1, y + height, size, bold, page, "text"))
        y += height + 3

    if two_col:
        y_left = MARGIN
        y_right = MARGIN
        col_w = (usable_w - 24) / 2
        max_rows = max(len(left_lines), len(right_lines))
        for i in range(max_rows):
            if i < len(left_lines) and left_lines[i].strip():
                text = normalize_ws(left_lines[i].lstrip("#").strip())
                bold = left_lines[i].strip().startswith("#") or looks_like_header(text)
                size = 16 if left_lines[i].startswith("# ") else (13 if bold else 11)
                nlines = _estimate_wrap(text, size, col_w)
                height = nlines * size * 1.35
                blocks.append(
                    _block(text, MARGIN, y_left, MARGIN + col_w, y_left + height, size, bold, 1, "text")
                )
                y_left += height + 4
            if i < len(right_lines) and right_lines[i].strip():
                text = normalize_ws(right_lines[i].lstrip("#").strip())
                bold = right_lines[i].strip().startswith("#") or looks_like_header(text)
                size = 13 if bold else 11
                x0 = MARGIN + col_w + 24
                nlines = _estimate_wrap(text, size, col_w)
                height = nlines * size * 1.35
                blocks.append(
                    _block(text, x0, y_right, x0 + col_w, y_right + height, size, bold, 1, "text")
                )
                y_right += height + 4
        page = 1
    else:
        for raw_line in lines:
            stripped = raw_line.strip()
            if not stripped:
                y += 8
                continue
            bold = False
            size = 11.0
            text = stripped
            if stripped.startswith("# "):
                text = stripped[2:].strip()
                size, bold = 18.0, True
            elif stripped.startswith("## "):
                text = stripped[3:].strip()
                size, bold = 13.0, True
            elif stripped.startswith("### "):
                text = stripped[4:].strip()
                size, bold = 12.0, True
            elif looks_like_header(stripped.rstrip(":：")):
                size, bold = 13.0, True
            emit(normalize_ws(text), MARGIN, MARGIN + usable_w, size, bold)

    text = "\n".join(b["text"] for b in blocks)
    pages_meta = [{"page": i, "width": PAGE_W, "height": PAGE_H} for i in range(1, page + 1)]
    return {
        "path": str(path),
        "format": path.suffix.lower().lstrip(".") or "txt",
        "pages": pages_meta or [{"page": 1, "width": PAGE_W, "height": PAGE_H}],
        "blocks": blocks,
        "text": text,
        "meta": {
            "tables": 0,
            "images": 0,
            "drawings": 0,
            "image_only": False,
            "headers": [],
            "footers": [],
            "textboxes": 0,
            "two_column_markup": two_col,
        },
    }


def extract(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        result = extract_pdf(path)
    elif suffix == ".docx":
        result = extract_docx(path)
    elif suffix in {".txt", ".md", ".markdown", ""}:
        result = extract_text(path)
    else:
        # last resort: try text
        result = extract_text(path)
    result["block_count"] = len(result["blocks"])
    result["char_count"] = len(result.get("text") or "")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract resume text blocks with bounding boxes.")
    parser.add_argument("path", help="PDF, DOCX, TXT, or Markdown resume")
    parser.add_argument("--out", help="Write JSON to this path")
    args = parser.parse_args(argv)
    payload = extract(args.path)
    if args.out:
        write_json(args.out, payload)
    else:
        json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

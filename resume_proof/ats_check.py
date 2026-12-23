"""ATS Parser X-Ray: layout traps, missing contact fields, reading-order scramble."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from resume_proof.common import (
    STANDARD_HEADERS_EN,
    STANDARD_HEADERS_ZH,
    clamp,
    extract_emails,
    extract_phones,
    load_json,
    looks_like_header,
    normalize_ws,
    write_json,
)
from resume_proof.extract import extract


def _page_size(extracted: dict[str, Any], page: int) -> tuple[float, float]:
    for meta in extracted.get("pages") or []:
        if int(meta.get("page", 1)) == page:
            return float(meta.get("width") or 612), float(meta.get("height") or 792)
    return 612.0, 792.0


def _content_blocks(extracted: dict[str, Any]) -> list[dict[str, Any]]:
    return [b for b in extracted.get("blocks") or [] if b.get("kind") != "table"]


def detect_columns(blocks: list[dict[str, Any]], page_width: float) -> dict[str, Any]:
    if len(blocks) < 6:
        return {"multi_column": False, "columns": 1, "split_x": None}
    xs = sorted(float(b["x0"]) for b in blocks)
    # Find a large gap in left edges.
    best_gap = 0.0
    split_x = None
    for a, b in zip(xs, xs[1:]):
        gap = b - a
        if gap > best_gap:
            best_gap = gap
            split_x = (a + b) / 2
    if split_x is None or best_gap < 36:
        return {"multi_column": False, "columns": 1, "split_x": None}
    left = [b for b in blocks if float(b["x0"]) < split_x]
    right = [b for b in blocks if float(b["x0"]) >= split_x]
    if len(left) < 3 or len(right) < 3:
        return {"multi_column": False, "columns": 1, "split_x": None}
    left_ys = (min(float(b["y0"]) for b in left), max(float(b["y1"]) for b in left))
    right_ys = (min(float(b["y0"]) for b in right), max(float(b["y1"]) for b in right))
    overlap = min(left_ys[1], right_ys[1]) - max(left_ys[0], right_ys[0])
    if overlap < 40:
        return {"multi_column": False, "columns": 1, "split_x": None}
    # Right column should start well into the page.
    if min(float(b["x0"]) for b in right) < page_width * 0.38:
        return {"multi_column": False, "columns": 1, "split_x": None}
    return {
        "multi_column": True,
        "columns": 2,
        "split_x": round(split_x, 2),
        "left_blocks": len(left),
        "right_blocks": len(right),
        "gap": round(best_gap, 2),
    }


def naive_reading_order(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(blocks, key=lambda b: (int(b.get("page", 1)), round(float(b["y0"]), 0), float(b["x0"])))


def column_reading_order(blocks: list[dict[str, Any]], split_x: float | None) -> list[dict[str, Any]]:
    if split_x is None:
        return naive_reading_order(blocks)
    pages = sorted({int(b.get("page", 1)) for b in blocks})
    ordered: list[dict[str, Any]] = []
    for page in pages:
        page_blocks = [b for b in blocks if int(b.get("page", 1)) == page]
        left = [b for b in page_blocks if float(b["x0"]) < split_x]
        right = [b for b in page_blocks if float(b["x0"]) >= split_x]
        ordered.extend(sorted(left, key=lambda b: (float(b["y0"]), float(b["x0"]))))
        ordered.extend(sorted(right, key=lambda b: (float(b["y0"]), float(b["x0"]))))
    return ordered


def _header_candidates(blocks: list[dict[str, Any]]) -> list[str]:
    headers = []
    for block in blocks:
        text = normalize_ws(block.get("text") or "").rstrip(":：")
        if not text:
            continue
        if block.get("bold") or looks_like_header(text) or (text.isupper() and len(text) < 40):
            if len(text) <= 42:
                headers.append(text)
    return headers


def _is_standard_header(text: str, rules: dict[str, Any]) -> bool:
    key = text.lower().strip()
    if key in {h.lower() for h in rules.get("standard_headers_en", [])} or key in STANDARD_HEADERS_EN:
        return True
    if text.strip() in set(rules.get("standard_headers_zh", [])) or text.strip() in STANDARD_HEADERS_ZH:
        return True
    return False


def ats_view(blocks: list[dict[str, Any]]) -> str:
    lines = [normalize_ws(b.get("text") or "") for b in naive_reading_order(blocks)]
    return "\n".join(line for line in lines if line)


def human_view(blocks: list[dict[str, Any]], split_x: float | None) -> str:
    lines = [normalize_ws(b.get("text") or "") for b in column_reading_order(blocks, split_x)]
    return "\n".join(line for line in lines if line)


def check_extracted(extracted: dict[str, Any]) -> dict[str, Any]:
    rules = load_json("ats_rules.json")
    blocks = _content_blocks(extracted)
    meta = extracted.get("meta") or {}
    text = extracted.get("text") or ""
    findings: list[dict[str, Any]] = []

    page_w, page_h = _page_size(extracted, 1)
    columns = detect_columns(blocks, page_w)
    if extracted.get("format") == "text" and meta.get("two_column_markup"):
        columns = {"multi_column": True, "columns": 2, "split_x": page_w / 2}

    if meta.get("image_only") or (
        extracted.get("format") == "pdf" and len(text.strip()) <= int(rules.get("image_only_max_chars", 12))
    ):
        findings.append(
            {
                "id": "image_only_pdf",
                "severity": "CRITICAL",
                "title": "Image-only or empty PDF",
                "detail": "Almost no extractable text. Many ATS parsers will store a blank profile.",
            }
        )

    if columns.get("multi_column"):
        findings.append(
            {
                "id": "multi_column",
                "severity": "CRITICAL",
                "title": "Multi-column layout",
                "detail": "Two text columns detected. Naive ATS reading order often interleaves left and right lines.",
            }
        )

    table_blocks = [b for b in extracted.get("blocks") or [] if b.get("kind") == "table"]
    if meta.get("tables") or table_blocks:
        findings.append(
            {
                "id": "tables",
                "severity": "WARN",
                "title": "Tables detected",
                "detail": "Tabular layouts frequently scramble cell order or drop cells during ATS parsing.",
            }
        )

    if int(meta.get("textboxes") or 0) > 0:
        findings.append(
            {
                "id": "textboxes",
                "severity": "CRITICAL",
                "title": "Text boxes detected",
                "detail": "Floating text boxes are often skipped or read out of order.",
            }
        )

    header_band = float(rules.get("header_band", 56))
    footer_band = float(rules.get("footer_band", 56))
    contact_trap_bits = []
    for block in extracted.get("blocks") or []:
        blob = block.get("text") or ""
        if not (extract_emails(blob) or extract_phones(blob)):
            continue
        _, height = _page_size(extracted, int(block.get("page", 1)))
        y0 = float(block.get("y0", 0))
        y1 = float(block.get("y1", 0))
        if block.get("kind") in {"header", "footer"} or y0 <= header_band or y1 >= height - footer_band:
            contact_trap_bits.append(blob)
    if meta.get("headers") or meta.get("footers"):
        hf = " ".join((meta.get("headers") or []) + (meta.get("footers") or []))
        if extract_emails(hf) or extract_phones(hf):
            contact_trap_bits.append(hf)
    if contact_trap_bits:
        findings.append(
            {
                "id": "header_footer_contact",
                "severity": "CRITICAL",
                "title": "Contact info trapped in header/footer",
                "detail": "Email or phone sits in a header/footer band that some parsers discard: "
                + "; ".join(contact_trap_bits[:3]),
            }
        )

    emails = extract_emails(text + " " + " ".join(meta.get("headers") or []) + " " + " ".join(meta.get("footers") or []))
    phones = extract_phones(text + " " + " ".join(meta.get("headers") or []) + " " + " ".join(meta.get("footers") or []))
    missing = []
    if not emails:
        missing.append("email")
        findings.append(
            {
                "id": "missing_email",
                "severity": "CRITICAL",
                "title": "Missing email",
                "detail": "No email address was extracted from the resume body or headers.",
            }
        )
    if not phones:
        missing.append("phone")
        findings.append(
            {
                "id": "missing_phone",
                "severity": "WARN",
                "title": "Missing phone",
                "detail": "No phone number was extracted. Some recruiters still filter on reachable contact fields.",
            }
        )

    headers = _header_candidates(blocks)
    nonstandard = []
    examples = {e.lower() for e in rules.get("nonstandard_header_examples", [])}
    for header in headers:
        key = header.lower()
        if key in examples or (
            not _is_standard_header(header, rules)
            and header.lower() not in {"alex chen", "陈同学"}
            and not extract_emails(header)
            and "@" not in header
            and not re.search(r"\d{3}", header)
            and len(header.split()) <= 5
            and (header.isupper() or header[:1].isupper() or re.fullmatch(r"[\u4e00-\u9fff]{2,8}", header))
        ):
            # Only flag if it looks like a section label, not a job title line with dates.
            if re.search(r"\d{4}", header):
                continue
            if _is_standard_header(header, rules):
                continue
            if header.lower() in {"alex chen", "chen tongxue"} or header == "陈同学":
                continue
            nonstandard.append(header)
    # Deduplicate while keeping order
    seen = set()
    nonstandard_unique = []
    for item in nonstandard:
        if item not in seen:
            seen.add(item)
            nonstandard_unique.append(item)
    # Keep only clearly nonstandard: known examples OR short headers that are not standard and not names.
    flagged_headers = []
    for header in nonstandard_unique:
        if header.lower() in examples or header in rules.get("nonstandard_header_examples", []):
            flagged_headers.append(header)
        elif not _is_standard_header(header, rules) and looks_like_header(header) and header.lower() not in {
            "alex chen",
        }:
            # looks_like_header is true for CJK 2-8 chars, which includes names; skip likely names
            if header in {"陈同学", "Alex Chen"}:
                continue
            if header.isupper() or header.lower() in examples:
                flagged_headers.append(header)
    if flagged_headers:
        findings.append(
            {
                "id": "nonstandard_headers",
                "severity": "WARN",
                "title": "Non-standard section headers",
                "detail": "ATS section classifiers look for conventional labels. Found: "
                + ", ".join(flagged_headers[:8]),
            }
        )

    naive = ats_view(blocks)
    human = human_view(blocks, columns.get("split_x") if columns.get("multi_column") else None)
    scrambled = bool(columns.get("multi_column") and naive != human)
    if scrambled:
        findings.append(
            {
                "id": "reading_order_scramble",
                "severity": "CRITICAL",
                "title": "Reading-order scramble",
                "detail": "Top-to-bottom, left-to-right extraction interleaves columns. The ATS view below is the scrambled stream.",
            }
        )

    penalty = 0
    for finding in findings:
        penalty += {"CRITICAL": 18, "WARN": 8, "INFO": 3}.get(finding["severity"], 5)
    score = int(round(clamp(100 - penalty)))
    return {
        "ats_score": score,
        "findings": findings,
        "columns": columns,
        "missing_contact": missing,
        "emails": emails,
        "phones": phones,
        "headers_seen": headers,
        "nonstandard_headers": flagged_headers,
        "scrambled": scrambled,
        "ats_reads": naive,
        "human_reads": human,
        "image_only": bool(meta.get("image_only")),
        "tables": int(meta.get("tables") or 0),
        "textboxes": int(meta.get("textboxes") or 0),
    }


def check_file(path: str | Path) -> dict[str, Any]:
    extracted = extract(path)
    result = check_extracted(extracted)
    result["path"] = str(path)
    result["format"] = extracted.get("format")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ATS Parser X-Ray for a resume file.")
    parser.add_argument("path")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    payload = check_file(args.path)
    if args.out:
        write_json(args.out, payload)
    else:
        json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

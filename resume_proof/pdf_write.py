"""Minimal deterministic PDF writer for fictional text examples. No extra deps."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def write_text_pdf(
    path: str | Path,
    items: Iterable[dict],
    width: float = 612,
    height: float = 792,
) -> Path:
    """Write a single-page Helvetica PDF.

    Each item: text, x, y (from top), size, bold (optional).
    Latin-only: standard PDF fonts cannot encode CJK.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    commands = ["BT"]
    for item in items:
        text = str(item.get("text") or "")
        if not text:
            continue
        size = float(item.get("size") or 11)
        x = float(item.get("x") or 72)
        y_top = float(item.get("y") or 72)
        pdf_y = height - y_top - size
        font = "F2" if item.get("bold") else "F1"
        commands.append(f"/{font} {size:.2f} Tf")
        commands.append(f"1 0 0 1 {x:.2f} {pdf_y:.2f} Tm")
        commands.append(f"({_escape(text)}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1", errors="replace")

    objects = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width:.2f} {height:.2f}] "
            f"/Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>"
        ).encode("ascii")
    )
    objects.append(
        b"<< /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"\nendstream"
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(bytes(out))
    return path

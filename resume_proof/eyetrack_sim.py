"""Recruiter 6-second attention heatmap simulator (visual-hierarchy heuristic)."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from resume_proof.common import (
    ensure_dir,
    has_cjk,
    load_font,
    text_width,
    wrap_text,
    write_json,
)
from resume_proof.extract import extract

GRID_COLS = 36
GRID_ROWS = 48
QUANT_RE = re.compile(r"\d|%|百分")


def _page_dims(extracted: dict[str, Any]) -> tuple[float, float]:
    pages = extracted.get("pages") or [{"width": 612, "height": 792}]
    return float(pages[0].get("width") or 612), float(pages[0].get("height") or 792)


def _f_pattern_weight(nx: float, ny: float) -> float:
    # nx, ny in 0..1, origin top-left
    top_bar = math.exp(-((ny - 0.08) ** 2) / 0.012) * (1.05 - 0.35 * nx)
    left_stem = math.exp(-((nx - 0.12) ** 2) / 0.02) * (1.0 - 0.55 * ny)
    mid_bar = math.exp(-((ny - 0.32) ** 2) / 0.018) * (0.85 - 0.45 * nx)
    top_third = 1.15 if ny <= 0.33 else (0.78 if ny <= 0.66 else 0.42)
    return max(0.08, (0.55 * top_bar + 0.45 * left_stem + 0.35 * mid_bar) * top_third)


def compute_attention(extracted: dict[str, Any]) -> dict[str, Any]:
    page_w, page_h = _page_dims(extracted)
    blocks = [b for b in extracted.get("blocks") or [] if int(b.get("page", 1)) == 1]
    grid = [[0.0 for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
    skip = [[0.0 for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]

    sizes = [float(b.get("font_size") or 11) for b in blocks] or [11]
    max_size = max(sizes)
    min_size = min(sizes)

    for row in range(GRID_ROWS):
        for col in range(GRID_COLS):
            nx = (col + 0.5) / GRID_COLS
            ny = (row + 0.5) / GRID_ROWS
            grid[row][col] = 0.12 * _f_pattern_weight(nx, ny)

    quantified_cells = 0
    wall_penalty_cells = 0
    for block in blocks:
        x0 = float(block["x0"]) / page_w
        x1 = float(block["x1"]) / page_w
        y0 = float(block["y0"]) / page_h
        y1 = float(block["y1"]) / page_h
        size = float(block.get("font_size") or 11)
        bold = bool(block.get("bold"))
        text = block.get("text") or ""
        size_norm = 0.7 + 0.6 * ((size - min_size) / max(max_size - min_size, 1e-6))
        contrast = 1.25 if bold else 1.0
        quant = 1.35 if QUANT_RE.search(text) else 1.0
        density = 1.0
        line_len = max(x1 - x0, 0.01)
        if len(text) > 90 and line_len > 0.7:
            density *= 0.62  # wall-of-text penalty
            wall_penalty_cells += 1
        if QUANT_RE.search(text):
            quantified_cells += 1
        weight = size_norm * contrast * quant * density
        c0 = max(0, min(GRID_COLS - 1, int(x0 * GRID_COLS)))
        c1 = max(0, min(GRID_COLS - 1, int(math.ceil(x1 * GRID_COLS))))
        r0 = max(0, min(GRID_ROWS - 1, int(y0 * GRID_ROWS)))
        r1 = max(0, min(GRID_ROWS - 1, int(math.ceil(y1 * GRID_ROWS))))
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                nx = (c + 0.5) / GRID_COLS
                ny = (r + 0.5) / GRID_ROWS
                grid[r][c] += weight * _f_pattern_weight(nx, ny)

    # Whitespace: cells far from any block get skip mass.
    occupied = [[False] * GRID_COLS for _ in range(GRID_ROWS)]
    for block in blocks:
        c0 = max(0, min(GRID_COLS - 1, int(float(block["x0"]) / page_w * GRID_COLS)))
        c1 = max(0, min(GRID_COLS - 1, int(math.ceil(float(block["x1"]) / page_w * GRID_COLS))))
        r0 = max(0, min(GRID_ROWS - 1, int(float(block["y0"]) / page_h * GRID_ROWS)))
        r1 = max(0, min(GRID_ROWS - 1, int(math.ceil(float(block["y1"]) / page_h * GRID_ROWS))))
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                occupied[r][c] = True
    empty = 0
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            if not occupied[r][c]:
                empty += 1
                skip[r][c] = 0.55 + 0.45 * ((r + 0.5) / GRID_ROWS)
                grid[r][c] *= 0.35

    flat = [v for row in grid for v in row]
    peak = max(flat) if flat else 1.0
    if peak <= 0:
        peak = 1.0
    norm = [[round(v / peak, 4) for v in row] for row in grid]

    top_mass = sum(norm[r][c] for r in range(GRID_ROWS // 3) for c in range(GRID_COLS))
    total_mass = sum(v for row in norm for v in row) or 1.0
    top_share = top_mass / total_mass
    whitespace_ratio = empty / (GRID_ROWS * GRID_COLS)
    # Balance: too little whitespace looks cramped; too much looks sparse.
    whitespace_balance = 1.0 - min(abs(whitespace_ratio - 0.42) / 0.42, 1.0)
    attention_score = int(
        round(
            max(
                0,
                min(
                    100,
                    38
                    + 42 * top_share
                    + 12 * whitespace_balance
                    + min(quantified_cells, 6) * 2
                    - wall_penalty_cells * 3,
                ),
            )
        )
    )
    return {
        "grid": norm,
        "skip": skip,
        "cols": GRID_COLS,
        "rows": GRID_ROWS,
        "top_share": round(top_share, 4),
        "whitespace_ratio": round(whitespace_ratio, 4),
        "quantified_blocks": quantified_cells,
        "wall_of_text_blocks": wall_penalty_cells,
        "attention_score": attention_score,
        "disclaimer": (
            "Heuristic visual-hierarchy simulation of a 6-second recruiter scan. "
            "Not an eye-tracker recording."
        ),
    }


def render_resume_page(extracted: dict[str, Any], scale: float = 1.35):
    from PIL import Image, ImageDraw

    page_w, page_h = _page_dims(extracted)
    width = int(page_w * scale)
    height = int(page_h * scale)
    img = Image.new("RGB", (width, height), "#f7f1e6")
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width - 1, height - 1], outline="#d9cbb3", width=2)
    blocks = [b for b in extracted.get("blocks") or [] if int(b.get("page", 1)) == 1]
    for block in blocks:
        text = block.get("text") or ""
        size = max(10, int(float(block.get("font_size") or 11) * scale * 0.92))
        cjk = has_cjk(text)
        font = load_font(size, bold=bool(block.get("bold")), cjk=cjk)
        x = int(float(block["x0"]) * scale)
        y = int(float(block["y0"]) * scale)
        max_w = max(20, int((float(block["x1"]) - float(block["x0"])) * scale) + 8)
        fill = "#1b1a17" if not block.get("bold") else "#11100e"
        if block.get("kind") in {"header", "footer"}:
            fill = "#6b6256"
        if text_width(draw, text, font) <= max_w:
            lines = [text]
        else:
            lines = wrap_text(draw, text, font, max_w)
        for i, line in enumerate(lines[:5]):
            draw.text((x, y + i * int(size * 1.22)), line, font=font, fill=fill)
    return img


def _heat_color(value: float) -> tuple[int, int, int, int]:
    v = max(0.0, min(1.0, value))
    if v < 0.16:
        return (70, 110, 180, int(18 + 30 * v))
    if v < 0.45:
        t = (v - 0.16) / 0.29
        return (int(70 + 160 * t), int(130 + 40 * t), int(170 - 110 * t), int(55 + 50 * t))
    t = (v - 0.45) / 0.55
    return (int(230 + 25 * t), int(150 - 110 * t), int(40 - 20 * t), int(80 + 70 * t))


def draw_heatmap_legend(page_img):
    from PIL import ImageDraw

    legend = ImageDraw.Draw(page_img)
    font = load_font(14, bold=True, cjk=True)
    legend.rectangle([12, page_img.size[1] - 36, 250, page_img.size[1] - 10], fill="#111111")
    legend.text((18, page_img.size[1] - 32), "6s scan  skip → land", font=font, fill="#f4efe6")
    return page_img


def overlay_heatmap(page_img, attention: dict[str, Any], legend: bool = True):
    from PIL import Image, ImageDraw

    base = page_img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    cols = int(attention["cols"])
    rows = int(attention["rows"])
    grid = attention["grid"]
    cw = base.size[0] / cols
    ch = base.size[1] / rows
    for r in range(rows):
        for c in range(cols):
            value = float(grid[r][c])
            if value < 0.12:
                continue
            color = _heat_color(value)
            x0 = int(c * cw)
            y0 = int(r * ch)
            x1 = int((c + 1) * cw) + 1
            y1 = int((r + 1) * ch) + 1
            draw.rectangle([x0, y0, x1, y1], fill=color)
    blended = Image.alpha_composite(base, overlay).convert("RGB")
    if legend:
        draw_heatmap_legend(blended)
    return blended


def render_heatmap(extracted: dict[str, Any], out_path: str | Path) -> dict[str, Any]:
    attention = compute_attention(extracted)
    page = render_resume_page(extracted)
    heat = overlay_heatmap(page, attention)
    out_path = Path(out_path)
    ensure_dir(out_path.parent)
    heat.save(out_path, "PNG")
    attention["image"] = str(out_path)
    attention["page_size"] = list(page.size)
    return attention


def simulate_file(path: str | Path, out_png: str | Path) -> dict[str, Any]:
    extracted = extract(path)
    result = render_heatmap(extracted, out_png)
    result["path"] = str(path)
    # grid is large; keep it for determinism tests but callers may drop it
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulate a 6-second recruiter attention heatmap.")
    parser.add_argument("path")
    parser.add_argument("--out", default="eyetrack.png")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)
    payload = simulate_file(args.path, args.out)
    slim = {k: v for k, v in payload.items() if k != "grid"}
    slim["grid_preview"] = payload["grid"][:3]
    if args.json_out:
        write_json(args.json_out, payload)
    json.dump(slim, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

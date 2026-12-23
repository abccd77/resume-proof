from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from resume_proof.common import cjk_font_available, load_font, font_supports_cjk, text_width, wrap_text
from resume_proof.render_review import audit, render_demo_gif


def test_cjk_font_renders_han():
    assert cjk_font_available()
    font = load_font(24, cjk=True)
    assert font_supports_cjk(font)


def test_audit_en_writes_artifacts(examples: Path, tmp_path: Path):
    report = audit(
        examples / "en" / "fabricated.md",
        original=examples / "en" / "original.md",
        jd=examples / "en" / "jd.md",
        clean=examples / "en" / "clean.md",
        out_dir=tmp_path,
        lang_hint="en",
    )
    assert 0 <= report["overall_score"] <= 100
    assert report["clean_overall_score"] > report["overall_score"]
    for name in (
        "report.json",
        "report.html",
        "roast-card.png",
        "before_after.png",
        "eyetrack_before_after.png",
        "eyetrack.png",
    ):
        path = tmp_path / name
        assert path.exists(), name
        assert path.stat().st_size > 50
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "cdn." not in html.lower()
    assert "https://" not in html
    assert "AI Fabrication Diff" in html
    payload = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert payload["fabrication"]["truthfulness_score"] < 90
    assert any("37%" in f["claim"] for f in payload["fabrication"]["findings"])


def test_audit_zh_writes_artifacts(examples: Path, tmp_path: Path):
    report = audit(
        examples / "zh" / "fabricated.md",
        original=examples / "zh" / "original.md",
        jd=examples / "zh" / "jd.md",
        clean=examples / "zh" / "clean.md",
        out_dir=tmp_path,
        lang_hint="zh",
    )
    assert report["lang"] == "zh"
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "cdn." not in html.lower()
    assert (tmp_path / "roast-card.png").exists()


def test_cjk_and_english_wrap_fit_width():
    img = Image.new("RGB", (400, 80), "white")
    draw = ImageDraw.Draw(img)
    font = load_font(15, cjk=True)
    samples = [
        "[WARN] 带领 12 人团队服务示例资本 — invented",
        "[CRITICAL] Spearheaded a synergy program and increased revenue 37% — invented",
        "NorthstarTechAnalyticsRockstarWithoutSpaces",
    ]
    max_width = 220
    for sample in samples:
        lines = wrap_text(draw, sample, font, max_width)
        assert lines
        compact_src = sample.replace(" ", "")
        compact_out = "".join(lines).replace(" ", "")
        assert compact_src == compact_out
        for line in lines:
            assert text_width(draw, line, font) <= max_width


def test_zh_roast_card_keeps_full_red_pen_phrase(examples: Path, tmp_path: Path):
    report = audit(
        examples / "zh" / "fabricated.md",
        original=examples / "zh" / "original.md",
        jd=examples / "zh" / "jd.md",
        clean=examples / "zh" / "clean.md",
        out_dir=tmp_path,
        lang_hint="zh",
    )
    findings = (report.get("fabrication") or {}).get("findings") or []
    blob = " ".join(
        f"{f.get('claim', '')} {f.get('context', '')} {f.get('detail', '')}" for f in findings
    )
    assert not any(f.get("claim") == "人团队服务示例资本" for f in findings)
    assert "示例资本" in blob
    assert any("带领 12 人团队服务示例资本" in (f.get("context") or "") for f in findings)
    card = Image.open(tmp_path / "roast-card.png")
    assert card.size[0] == 1080
    assert card.size[1] >= 1200


def test_before_after_height_is_tight(examples: Path, tmp_path: Path):
    audit(
        examples / "en" / "fabricated.md",
        original=examples / "en" / "original.md",
        jd=examples / "en" / "jd.md",
        clean=examples / "en" / "clean.md",
        out_dir=tmp_path / "en",
        lang_hint="en",
    )
    audit(
        examples / "zh" / "fabricated.md",
        original=examples / "zh" / "original.md",
        jd=examples / "zh" / "jd.md",
        clean=examples / "zh" / "clean.md",
        out_dir=tmp_path / "zh",
        lang_hint="zh",
    )
    for folder in (tmp_path / "en", tmp_path / "zh"):
        image = Image.open(folder / "before_after.png")
        width, height = image.size
        assert width == 1600
        # Cropped resume pages should sit well below the old 1040px letter-page canvas.
        assert 360 <= height <= 820
        # Bottom padding strip should stay small: last rows are canvas, not a giant empty page.
        pixels = image.load()
        canvas = pixels[8, height - 8]
        page_row = None
        for y in range(height - 1, 120, -1):
            if pixels[80, y] != canvas or pixels[900, y] != canvas:
                page_row = y
                break
        assert page_row is not None
        assert height - page_row <= 40
        eye = Image.open(folder / "eyetrack_before_after.png")
        assert eye.size[0] == 1600
        assert eye.size[1] <= 860


def test_demo_gif(examples: Path, tmp_path: Path):
    gif = tmp_path / "demo.gif"
    render_demo_gif(
        examples / "en" / "original.md",
        examples / "en" / "fabricated.md",
        examples / "en" / "clean.md",
        examples / "en" / "jd.md",
        gif,
        tmp_path / "work",
    )
    assert gif.exists()
    assert gif.stat().st_size > 5000

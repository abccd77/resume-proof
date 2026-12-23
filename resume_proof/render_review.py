"""One-command visual proof suite: JSON, HTML, PNG scorecards, heatmap, demo GIF."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

from resume_proof.ats_check import check_extracted
from resume_proof.bullet_lint import lint_text
from resume_proof.common import (
    REPO_ROOT,
    clamp,
    ensure_dir,
    has_cjk,
    load_font,
    text_width,
    wrap_text,
    write_json,
)
from resume_proof.extract import extract
from resume_proof.eyetrack_sim import (
    compute_attention,
    draw_heatmap_legend,
    overlay_heatmap,
    render_heatmap,
    render_resume_page,
)
from resume_proof.fabrication_guard import compare_texts
from resume_proof.jd_match import match_texts


def _load_text(path: str | Path | None) -> str:
    if not path:
        return ""
    path = Path(path)
    if path.suffix.lower() in {".pdf", ".docx"}:
        return extract(path).get("text") or ""
    return path.read_text(encoding="utf-8")


def overall_score(
    ats: dict[str, Any],
    bullets: dict[str, Any],
    eye: dict[str, Any],
    fab: dict[str, Any] | None,
    jd: dict[str, Any] | None,
) -> int:
    parts = [
        (0.28, float(ats.get("ats_score") or 0)),
        (0.22, float(bullets.get("bullet_score") or 0)),
        (0.15, float(eye.get("attention_score") or 0)),
    ]
    if fab is not None:
        parts.append((0.23, float(fab.get("truthfulness_score") or 0)))
    if jd is not None:
        parts.append((0.12, float(jd.get("coverage_score") or 0)))
    weight = sum(w for w, _ in parts) or 1.0
    score = sum(w * v for w, v in parts) / weight
    return int(round(clamp(score)))


def top_reject_triggers(report: dict[str, Any]) -> list[str]:
    triggers: list[str] = []
    fab = report.get("fabrication") or {}
    for finding in fab.get("findings") or []:
        if finding.get("severity") == "CRITICAL":
            triggers.append(f"Invented claim: {finding.get('claim')}")
    ats = report.get("ats") or {}
    for finding in ats.get("findings") or []:
        if finding.get("severity") == "CRITICAL":
            triggers.append(finding.get("title") or finding.get("id"))
    bullets = report.get("bullets") or {}
    if bullets.get("weak_opener_count"):
        triggers.append(f"{bullets['weak_opener_count']} weak bullet openers")
    jd = report.get("jd_match") or {}
    missing = jd.get("missing_critical") or []
    if missing:
        triggers.append("JD gap: " + ", ".join(missing[:3]))
    # unique preserve order
    out: list[str] = []
    for item in triggers:
        if item and item not in out:
            out.append(item)
    return out[:3] or ["No auto-reject trigger fired"]


def audit(
    resume: str | Path,
    original: str | Path | None = None,
    jd: str | Path | None = None,
    clean: str | Path | None = None,
    out_dir: str | Path = "out",
    lang_hint: str | None = None,
) -> dict[str, Any]:
    out_dir = ensure_dir(out_dir)
    extracted = extract(resume)
    resume_text = extracted.get("text") or _load_text(resume)
    ats = check_extracted(extracted)
    bullets = lint_text(resume_text)
    eye_path = Path(out_dir) / "eyetrack.png"
    eye = render_heatmap(extracted, eye_path)
    eye_slim = {k: v for k, v in eye.items() if k not in {"grid", "skip"}}

    fab = None
    if original:
        fab = compare_texts(_load_text(original), resume_text)
        fab["original_path"] = str(original)
        fab["rewrite_path"] = str(resume)

    jd_result = None
    if jd:
        jd_result = match_texts(resume_text, _load_text(jd))
        jd_result["jd_path"] = str(jd)

    score = overall_score(ats, bullets, eye, fab, jd_result)
    report: dict[str, Any] = {
        "product": "resume-proof",
        "resume": str(resume),
        "original": str(original) if original else None,
        "clean": str(clean) if clean else None,
        "jd": str(jd) if jd else None,
        "lang": lang_hint or ("zh" if has_cjk(resume_text) else "en"),
        "overall_score": score,
        "ats": ats,
        "bullets": bullets,
        "eyetrack": eye_slim,
        "fabrication": fab,
        "jd_match": jd_result,
        "zero_api": True,
        "privacy": "Local CPU only. Sample identities in this repo are fictional.",
        "heatmap_disclaimer": eye_slim.get("disclaimer"),
    }
    report["top_reject_triggers"] = top_reject_triggers(report)

    clean_report = None
    if clean:
        clean_extracted = extract(clean)
        clean_text = clean_extracted.get("text") or _load_text(clean)
        clean_ats = check_extracted(clean_extracted)
        clean_bullets = lint_text(clean_text)
        clean_eye = compute_attention(clean_extracted)
        clean_fab = compare_texts(_load_text(original), clean_text) if original else None
        clean_jd = match_texts(clean_text, _load_text(jd)) if jd else None
        clean_score = overall_score(clean_ats, clean_bullets, clean_eye, clean_fab, clean_jd)
        clean_report = {
            "overall_score": clean_score,
            "ats": clean_ats,
            "bullets": clean_bullets,
            "eyetrack": {k: v for k, v in clean_eye.items() if k not in {"grid", "skip"}},
            "fabrication": clean_fab,
            "jd_match": clean_jd,
            "text": clean_text,
            "extracted": clean_extracted,
        }
        report["clean_overall_score"] = clean_score
        report["score_jump"] = f"{score}/100 → {clean_score}/100"

    artifacts = render_artifacts(report, extracted, clean_report, out_dir)
    report["artifacts"] = artifacts
    write_json(Path(out_dir) / "report.json", _json_safe(report))
    return report


def _json_safe(report: dict[str, Any]) -> dict[str, Any]:
    payload = json.loads(json.dumps(report, default=str))
    return payload


def _draw_gauge(draw, cx: int, cy: int, radius: int, score: int, dark: bool) -> None:
    bg = "#2a2d36" if dark else "#e6dccb"
    fg = "#ff4d4d" if score < 60 else ("#f0b429" if score < 80 else "#3dd68c")
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], outline=bg, width=16)
    # pieslice uses degrees; start at -90 for top
    extent = int(360 * max(0, min(score, 100)) / 100)
    draw.arc(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        start=-90,
        end=-90 + extent,
        fill=fg,
        width=16,
    )
    font = load_font(42, bold=True, cjk=False)
    label = f"{score}"
    tw = text_width(draw, label, font)
    draw.text((cx - tw / 2, cy - 28), label, font=font, fill="#f6f1e8" if dark else "#1b1a17")
    sub = load_font(14, bold=True, cjk=True)
    caption = "/ 100"
    cw = text_width(draw, caption, sub)
    draw.text((cx - cw / 2, cy + 18), caption, font=sub, fill="#b9b1a4" if dark else "#5c564c")


def _finding_note(finding: dict[str, Any]) -> str:
    claim = str(finding.get("claim") or "").strip()
    context = str(finding.get("context") or "").strip()
    reason = str(finding.get("reason") or "").strip()
    severity = str(finding.get("severity") or "").strip()
    # Prefer the full source phrase so CJK notes are not reduced to a mid-span fragment.
    label = context if context and (not claim or claim in context) else (claim or context)
    return f"[{severity}] {label} — {reason}".strip(" —")


def render_roast_card(report: dict[str, Any], out_path: Path, dark: bool = True) -> Path:
    from PIL import Image, ImageDraw

    w = 1080
    bg = "#101218" if dark else "#f4efe6"
    fg = "#f6f1e8" if dark else "#1b1a17"
    muted = "#b9b1a4" if dark else "#5c564c"
    card = "#1a1d27" if dark else "#fffaf2"
    accent = "#ff4d4d"
    title_font = load_font(42, bold=True, cjk=True)
    h2 = load_font(22, bold=True, cjk=True)
    body = load_font(18, bold=False, cjk=True)
    small = load_font(15, bold=False, cjk=True)

    # Measure wrapped red-pen notes before allocating the canvas.
    probe = Image.new("RGB", (w, 64), bg)
    probe_draw = ImageDraw.Draw(probe)
    fab = report.get("fabrication") or {}
    findings = sorted(
        fab.get("findings") or [],
        key=lambda f: 0 if f.get("severity") == "CRITICAL" else 1,
    )[:6]
    note_width = 944
    note_line_h = 22
    wrapped_notes: list[tuple[str, list[str]]] = []
    if not findings:
        wrapped_notes.append(("#3dd68c", ["No invented claims flagged."]))
    for finding in findings:
        color = accent if finding.get("severity") == "CRITICAL" else "#f0b429"
        wrapped_notes.append((color, wrap_text(probe_draw, _finding_note(finding), small, note_width)))
    notes_h = 18 + sum(max(1, len(lines)) * note_line_h + 10 for _, lines in wrapped_notes) + 8

    trigger_width = 944
    trigger_line_h = 24
    wrapped_triggers = [
        wrap_text(probe_draw, f"{i}. {trigger}", body, trigger_width)
        for i, trigger in enumerate(report.get("top_reject_triggers") or [], start=1)
    ]
    trigger_heights = [max(64, 20 + len(lines) * trigger_line_h) for lines in wrapped_triggers]

    ats_text = (report.get("ats") or {}).get("ats_reads") or ""
    ats_width = 944
    ats_line_h = 24
    ats_lines: list[str] = []
    for raw in ats_text.splitlines()[:8]:
        ats_lines.extend(wrap_text(probe_draw, raw, small, ats_width)[:2])
        if len(ats_lines) >= 8:
            ats_lines = ats_lines[:8]
            break
    ats_box_h = max(220, 28 + max(1, len(ats_lines)) * ats_line_h)

    missing = ", ".join(((report.get("jd_match") or {}).get("missing_critical") or [])[:6]) or "none"
    missing_lines = wrap_text(probe_draw, f"Missing: {missing}", small, 984)

    y = 250 + 40 + sum(h + 12 for h in trigger_heights) + 10 + 36 + ats_box_h + 24
    y += 36 + 44 + 16 + len(missing_lines) * 22 + 26
    y += 36 + notes_h + 28
    footer_h = 56
    h = y + footer_h

    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    draw.text((48, 36), "RESUME PROOF", font=title_font, fill=fg)
    tag = "Catch fabricated numbers · ATS scramble · 6-second blind spots"
    draw.text((48, 92), tag, font=small, fill=muted)
    zh = "投递前 X 光体检 · 纯本地 · 中英双语 · 零 API"
    draw.text((48, 116), zh, font=small, fill=muted)

    _draw_gauge(draw, 860, 150, 92, int(report.get("overall_score") or 0), dark)

    truth = fab.get("truthfulness_score")
    badge = f"TRUTH {truth if truth is not None else 'n/a'}"
    draw.rounded_rectangle([48, 160, 280, 214], radius=12, fill=card)
    draw.text((64, 174), badge, font=h2, fill="#3dd68c" if (truth or 0) >= 85 else accent)

    y = 250
    draw.text((48, y), "TOP 3 AUTO-REJECT TRIGGERS", font=h2, fill=accent)
    y += 40
    for lines, box_h in zip(wrapped_triggers, trigger_heights):
        draw.rounded_rectangle([48, y, 1032, y + box_h], radius=10, fill=card)
        yy = y + 16
        for line in lines:
            draw.text((68, yy), line, font=body, fill=fg)
            yy += trigger_line_h
        y += box_h + 12

    y += 10
    draw.text((48, y), "ATS X-RAY  ·  WHAT THE PARSER ACTUALLY READS", font=h2, fill=fg)
    y += 36
    draw.rounded_rectangle([48, y, 1032, y + ats_box_h], radius=10, fill=card)
    yy = y + 16
    for line in ats_lines:
        draw.text((68, yy), line, font=small, fill=muted)
        yy += ats_line_h
    y += ats_box_h + 24

    draw.text((48, y), "JD COVERAGE", font=h2, fill=fg)
    y += 36
    jd = report.get("jd_match") or {}
    cov = int(jd.get("coverage_score") or 0)
    draw.rounded_rectangle([48, y, 1032, y + 28], radius=8, fill=card)
    fill_w = int(984 * cov / 100)
    draw.rounded_rectangle([48, y, 48 + max(fill_w, 8), y + 28], radius=8, fill="#3d8bfd")
    draw.text((60, y + 4), f"{cov}% matched", font=small, fill=fg)
    y += 44
    for line in missing_lines:
        draw.text((48, y), line, font=small, fill=muted)
        y += 22
    y += 26

    draw.text((48, y), "RED-PEN FABRICATION DIFF", font=h2, fill=accent)
    y += 36
    box_top = y
    draw.rounded_rectangle([48, box_top, 1032, box_top + notes_h], radius=10, fill=card)
    yy = box_top + 18
    for color, lines in wrapped_notes:
        for line in lines:
            draw.text((68, yy), line, font=small, fill=color)
            yy += note_line_h
        yy += 10
    y = box_top + notes_h + 28
    draw.text(
        (48, y),
        "Heatmap = visual-hierarchy heuristic, not an eye-tracker recording. Fictional samples only.",
        font=small,
        fill=muted,
    )
    img.save(out_path, "PNG")
    return out_path


def _content_bottom(extracted: dict[str, Any], scale: float, page_h: int, pad: int = 36) -> int:
    blocks = [b for b in extracted.get("blocks") or [] if int(b.get("page", 1)) == 1]
    if not blocks:
        return page_h
    max_y1 = max(float(b.get("y1") or 0) for b in blocks)
    # render_resume_page may wrap a block onto extra lines below y1
    extra = 0
    for block in blocks:
        size = max(10, int(float(block.get("font_size") or 11) * scale * 0.92))
        extra = max(extra, int(size * 1.22))
    return min(page_h, max(pad * 2, int(max_y1 * scale) + extra + pad))


def crop_resume_page(page, extracted: dict[str, Any], scale: float, pad: int = 36, min_h: int | None = None):
    from PIL import Image, ImageDraw

    crop_h = _content_bottom(extracted, scale, page.size[1], pad=pad)
    if min_h:
        crop_h = max(crop_h, min_h)
    crop_h = min(page.size[1], crop_h)
    cropped = page.crop((0, 0, page.size[0], crop_h))
    if cropped.size[1] < crop_h:
        canvas = Image.new("RGB", (page.size[0], crop_h), "#f7f1e6")
        canvas.paste(cropped, (0, 0))
        cropped = canvas
    draw = ImageDraw.Draw(cropped)
    draw.rectangle([0, 0, cropped.size[0] - 1, cropped.size[1] - 1], outline="#d9cbb3", width=2)
    return cropped


def _pair_crop_height(left_extracted, right_extracted, left_page, right_page, scale: float, pad: int) -> int:
    return max(
        _content_bottom(left_extracted, scale, left_page.size[1], pad=pad),
        _content_bottom(right_extracted, scale, right_page.size[1], pad=pad),
    )


def _paste_page(canvas, page, xy: tuple[int, int], max_w: int) -> int:
    ratio = max_w / page.size[0]
    new_size = (max_w, max(1, int(page.size[1] * ratio)))
    canvas.paste(page.resize(new_size), xy)
    return new_size[1]


def _compose_pair(
    left,
    right,
    title: str,
    left_caption: str,
    right_caption: str,
    left_color: str,
    right_color: str,
    out_path: Path,
    title_size: int = 32,
    caption_size: int = 20,
) -> Path:
    from PIL import Image, ImageDraw

    canvas_w = 1600
    margin = 40
    gap = 40
    col_w = (canvas_w - margin * 2 - gap) // 2
    header_h = 110
    footer_pad = 28
    left_h = int(left.size[1] * (col_w / left.size[0]))
    right_h = int(right.size[1] * (col_w / right.size[0]))
    canvas_h = header_h + max(left_h, right_h) + footer_pad
    img = Image.new("RGB", (canvas_w, canvas_h), "#0f1116")
    draw = ImageDraw.Draw(img)
    title_font = load_font(title_size, bold=True, cjk=True)
    body = load_font(caption_size, bold=True, cjk=True)
    draw.text((margin, 24), title, font=title_font, fill="#f6f1e8")
    caption_y = 70 if title_size >= 32 else 68
    draw.text((margin, caption_y), left_caption, font=body, fill=left_color)
    draw.text((margin + col_w + gap, caption_y), right_caption, font=body, fill=right_color)
    _paste_page(img, left, (margin, header_h), col_w)
    _paste_page(img, right, (margin + col_w + gap, header_h), col_w)
    img.save(out_path, "PNG")
    return out_path


def render_before_after(
    before_extracted: dict[str, Any],
    after_extracted: dict[str, Any],
    before_score: int,
    after_score: int,
    out_path: Path,
    title: str = "BEFORE / AFTER",
) -> Path:
    scale = 1.15
    before_page = render_resume_page(before_extracted, scale=scale)
    after_page = render_resume_page(after_extracted, scale=scale)
    pair_h = _pair_crop_height(before_extracted, after_extracted, before_page, after_page, scale, pad=28)
    before = crop_resume_page(before_page, before_extracted, scale, pad=28, min_h=pair_h)
    after = crop_resume_page(after_page, after_extracted, scale, pad=28, min_h=pair_h)
    return _compose_pair(
        before,
        after,
        title,
        f"Broken / fabricated draft   {before_score}/100",
        f"Clean verified draft   {after_score}/100",
        "#ff4d4d",
        "#3dd68c",
        out_path,
    )


def render_eyetrack_before_after(
    before_extracted: dict[str, Any],
    after_extracted: dict[str, Any],
    out_path: Path,
) -> Path:
    scale = 1.15
    b_page = render_resume_page(before_extracted, scale=scale)
    a_page = render_resume_page(after_extracted, scale=scale)
    b_heat = overlay_heatmap(b_page, compute_attention(before_extracted), legend=False)
    a_heat = overlay_heatmap(a_page, compute_attention(after_extracted), legend=False)
    pair_h = _pair_crop_height(before_extracted, after_extracted, b_page, a_page, scale, pad=52)
    b_heat = crop_resume_page(b_heat, before_extracted, scale, pad=52, min_h=pair_h)
    a_heat = crop_resume_page(a_heat, after_extracted, scale, pad=52, min_h=pair_h)
    draw_heatmap_legend(b_heat)
    draw_heatmap_legend(a_heat)
    return _compose_pair(
        b_heat,
        a_heat,
        "6-SECOND RECRUITER ATTENTION  ·  BEFORE / AFTER",
        "Fabricated / weak draft",
        "Clean verified draft",
        "#ff4d4d",
        "#3dd68c",
        out_path,
        title_size=30,
        caption_size=18,
    )


def render_html(report: dict[str, Any], out_path: Path) -> Path:
    def esc(value: Any) -> str:
        return html.escape("" if value is None else str(value))

    fab = report.get("fabrication") or {}
    ats = report.get("ats") or {}
    bullets = report.get("bullets") or {}
    jd = report.get("jd_match") or {}
    findings_html = "".join(
        f"<li class='{esc(f.get('severity'))}'><strong>{esc(f.get('severity'))}</strong> "
        f"{esc(f.get('claim'))} — {esc(f.get('detail'))}</li>"
        for f in fab.get("findings") or []
    ) or "<li>No invented claims flagged.</li>"
    ats_findings = "".join(
        f"<li class='{esc(f.get('severity'))}'><strong>{esc(f.get('severity'))}</strong> "
        f"{esc(f.get('title'))}: {esc(f.get('detail'))}</li>"
        for f in ats.get("findings") or []
    ) or "<li>No ATS traps flagged.</li>"
    bullet_html = "".join(
        "<li><code>{}</code><ul>{}</ul></li>".format(
            esc(b.get("bullet")),
            "".join(f"<li>{esc(i.get('detail'))}</li>" for i in b.get("issues") or [])
            or "<li>Clean</li>",
        )
        for b in bullets.get("bullets") or []
    )
    missing = ", ".join(jd.get("missing_critical") or []) or "none"
    matched = ", ".join(jd.get("matched") or []) or "none"
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>resume-proof report</title>
<style>
:root {{ --bg:#101218; --card:#1a1d27; --fg:#f6f1e8; --muted:#b9b1a4; --red:#ff4d4d; --ok:#3dd68c; --warn:#f0b429; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family: "Noto Sans CJK SC", "WenQuanYi Micro Hei", "Segoe UI", sans-serif; background:var(--bg); color:var(--fg); }}
header {{ padding:28px 32px 8px; }}
h1 {{ margin:0 0 8px; letter-spacing:.04em; }}
.muted {{ color:var(--muted); }}
nav {{ display:flex; gap:8px; padding:12px 32px; flex-wrap:wrap; }}
nav button {{ background:var(--card); color:var(--fg); border:1px solid #2c3140; border-radius:999px; padding:8px 14px; cursor:pointer; }}
nav button.active {{ border-color:var(--red); color:#fff; }}
main {{ padding:8px 32px 48px; }}
section {{ display:none; background:var(--card); border-radius:16px; padding:20px 22px; }}
section.active {{ display:block; }}
.score {{ font-size:48px; font-weight:700; }}
.CRITICAL {{ color:var(--red); }}
.WARN {{ color:var(--warn); }}
pre {{ white-space:pre-wrap; background:#0c0e13; padding:12px; border-radius:10px; color:#e8e0d2; }}
ul {{ line-height:1.5; }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
img {{ max-width:100%; border-radius:12px; background:#fff; }}
@media (max-width: 800px) {{ .grid {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>RESUME PROOF</h1>
  <div class="muted">Local bilingual audit · zero API · fictional sample data only</div>
  <div class="score">{esc(report.get("overall_score"))}<span class="muted"> / 100</span></div>
  <div class="muted">{esc(report.get("score_jump") or "")}</div>
</header>
<nav>
  <button class="active" data-tab="overview">Overview</button>
  <button data-tab="fab">AI Fabrication Diff</button>
  <button data-tab="ats">ATS X-Ray</button>
  <button data-tab="bullets">Bullet Red-Pen</button>
  <button data-tab="jd">JD Gap</button>
</nav>
<main>
  <section id="overview" class="active">
    <p>Truthfulness: <strong>{esc(fab.get("truthfulness_score", "n/a"))}</strong> ·
       ATS: <strong>{esc(ats.get("ats_score"))}</strong> ·
       Bullets: <strong>{esc(bullets.get("bullet_score"))}</strong> ·
       JD coverage: <strong>{esc(jd.get("coverage_score", "n/a"))}</strong></p>
    <h3>Top auto-reject triggers</h3>
    <ol>{"".join(f"<li>{esc(t)}</li>" for t in report.get("top_reject_triggers") or [])}</ol>
    <div class="grid">
      <div><h3>Roast card</h3><img src="roast-card.png" alt="roast card"/></div>
      <div><h3>6-second heatmap</h3><img src="eyetrack.png" alt="eyetrack heatmap"/></div>
    </div>
    <p class="muted">{esc(report.get("heatmap_disclaimer"))}</p>
  </section>
  <section id="fab">
    <p>Policy: never invent replacement metrics. Placeholder: <code>[insert verified metric]</code></p>
    <ul>{findings_html}</ul>
  </section>
  <section id="ats">
    <ul>{ats_findings}</ul>
    <div class="grid">
      <div><h3>What the ATS actually reads</h3><pre>{esc(ats.get("ats_reads"))}</pre></div>
      <div><h3>Human column order</h3><pre>{esc(ats.get("human_reads"))}</pre></div>
    </div>
  </section>
  <section id="bullets">
    <ul>{bullet_html}</ul>
  </section>
  <section id="jd">
    <p>Coverage score: <strong>{esc(jd.get("coverage_score", "n/a"))}</strong></p>
    <p>Matched: {esc(matched)}</p>
    <p>Missing critical: {esc(missing)}</p>
    <p>Optional bonus: {esc(", ".join(jd.get("optional_bonus") or []) or "none")}</p>
    <p class="muted">{esc(jd.get("honesty"))}</p>
  </section>
</main>
<script>
const buttons = document.querySelectorAll("nav button");
const sections = document.querySelectorAll("main section");
buttons.forEach(btn => btn.addEventListener("click", () => {{
  buttons.forEach(b => b.classList.remove("active"));
  sections.forEach(s => s.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById(btn.dataset.tab).classList.add("active");
}}));
</script>
</body>
</html>
"""
    out_path.write_text(page, encoding="utf-8")
    return out_path


def render_artifacts(
    report: dict[str, Any],
    extracted: dict[str, Any],
    clean_report: dict[str, Any] | None,
    out_dir: Path,
) -> dict[str, str]:
    roast = Path(out_dir) / "roast-card.png"
    render_roast_card(report, roast, dark=True)
    html_path = Path(out_dir) / "report.html"
    render_html(report, html_path)
    artifacts = {
        "report_json": str(Path(out_dir) / "report.json"),
        "report_html": str(html_path),
        "roast_card": str(roast),
        "eyetrack": str(Path(out_dir) / "eyetrack.png"),
    }
    if clean_report:
        before_after = Path(out_dir) / "before_after.png"
        render_before_after(
            extracted,
            clean_report["extracted"],
            int(report["overall_score"]),
            int(clean_report["overall_score"]),
            before_after,
        )
        eye_ba = Path(out_dir) / "eyetrack_before_after.png"
        render_eyetrack_before_after(extracted, clean_report["extracted"], eye_ba)
        artifacts["before_after"] = str(before_after)
        artifacts["eyetrack_before_after"] = str(eye_ba)
    return artifacts


def _frame_canvas(title: str, subtitle: str, dark: bool = True):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (960, 540), "#101218" if dark else "#f4efe6")
    draw = ImageDraw.Draw(img)
    title_font = load_font(28, bold=True, cjk=True)
    sub_font = load_font(16, bold=False, cjk=True)
    draw.text((28, 18), title, font=title_font, fill="#f6f1e8" if dark else "#1b1a17")
    draw.text((28, 56), subtitle, font=sub_font, fill="#b9b1a4" if dark else "#5c564c")
    return img, draw


def render_demo_gif(
    original_path: Path,
    fabricated_path: Path,
    clean_path: Path,
    jd_path: Path,
    out_gif: Path,
    work_dir: Path,
) -> Path:
    from PIL import Image, ImageDraw

    original = extract(original_path)
    fabricated = extract(fabricated_path)
    clean = extract(clean_path)
    fab_report = audit(
        fabricated_path,
        original=original_path,
        jd=jd_path,
        clean=clean_path,
        out_dir=work_dir,
        lang_hint="en",
    )
    frames: list[Image.Image] = []
    fps_ms = 140

    # Scene 1: original page with a scanning bar (~2.5s)
    page = render_resume_page(original, scale=0.62)
    for i in range(18):
        img, draw = _frame_canvas("1  Original resume", "Fictional sample · Alex Chen · Northstar Tech")
        img.paste(page, (560, 70))
        scan_y = 70 + int((page.size[1] - 8) * (i / 17))
        draw.rectangle([560, scan_y, 560 + page.size[0], scan_y + 4], fill="#ff4d4d")
        frames.append(img)

    # Scene 2: ATS scramble + weak bullets revealed line by line (~2.7s)
    ats = check_extracted(extract(REPO_ROOT / "examples" / "en" / "two_column.pdf"))
    bullets = lint_text(original.get("text") or "")
    scramble = (ats.get("ats_reads") or "").splitlines()[:10]
    weak = [b["bullet"] for b in bullets.get("bullets") or [] if b.get("issues")][:4]
    for i in range(20):
        img, draw = _frame_canvas("2  ATS scramble + weak bullets", "What a parser reads · red-pen openers")
        body = load_font(16, cjk=True)
        y = 96
        shown = min(len(scramble), 1 + i // 2)
        for line in scramble[:shown]:
            draw.text((28, y), line[:52], font=body, fill="#e8e0d2")
            y += 24
        y = 96
        weak_shown = min(len(weak), max(0, i - 6) // 3)
        for bullet in weak[:weak_shown]:
            draw.text((500, y), "• " + bullet[:40], font=body, fill="#ff4d4d")
            y += 36
        frames.append(img)

    # Scene 3: fabricated 37% pulsing in bright red (~3.1s)
    fab_lines = (fabricated.get("text") or "").splitlines()
    for i in range(22):
        img, draw = _frame_canvas("3  AI rewrite caught", 'Invented metric "increased revenue 37%" flagged CRITICAL')
        body = load_font(18, cjk=True)
        y = 100
        pulse = "#ff2d2d" if i % 2 == 0 else "#ff8a8a"
        for line in fab_lines[:12]:
            hot = "37%" in line or "2.4" in line or "$" in line or "12-person" in line
            draw.text((36, y), line[:78], font=body, fill=pulse if hot else "#e8e0d2")
            y += 28
        if i % 2 == 0:
            draw.rectangle([30, 92, 930, 500], outline="#ff2d2d", width=3)
        frames.append(img)

    # Scene 4: before/after heatmap + score jump (~2.8s)
    b_heat = overlay_heatmap(render_resume_page(fabricated, scale=0.58), compute_attention(fabricated))
    a_heat = overlay_heatmap(render_resume_page(clean, scale=0.58), compute_attention(clean))
    jump = fab_report.get("score_jump") or f"{fab_report['overall_score']}/100"
    for i in range(20):
        img, draw = _frame_canvas("4  Heatmap + score jump", jump + "   heuristic 6s scan, not eye-tracking")
        img.paste(b_heat, (36, 100))
        if i > 4:
            img.paste(a_heat, (500, 100))
        frames.append(img)

    out_gif.parent.mkdir(parents=True, exist_ok=True)
    paletted = [fr.convert("P", palette=Image.ADAPTIVE, colors=160) for fr in frames]
    paletted[0].save(
        out_gif,
        save_all=True,
        append_images=paletted[1:],
        duration=fps_ms,
        loop=0,
        optimize=False,
        disposal=2,
    )
    return out_gif


def run_demo(out_root: Path | None = None) -> dict[str, Any]:
    examples = REPO_ROOT / "examples"
    assets = ensure_dir(REPO_ROOT / "assets" / "demo")
    out_root = ensure_dir(out_root or (REPO_ROOT / "out"))
    en = audit(
        examples / "en" / "fabricated.md",
        original=examples / "en" / "original.md",
        jd=examples / "en" / "jd.md",
        clean=examples / "en" / "clean.md",
        out_dir=out_root / "en",
        lang_hint="en",
    )
    zh = audit(
        examples / "zh" / "fabricated.md",
        original=examples / "zh" / "original.md",
        jd=examples / "zh" / "jd.md",
        clean=examples / "zh" / "clean.md",
        out_dir=out_root / "zh",
        lang_hint="zh",
    )
    gif = render_demo_gif(
        examples / "en" / "original.md",
        examples / "en" / "fabricated.md",
        examples / "en" / "clean.md",
        examples / "en" / "jd.md",
        assets / "demo.gif",
        out_root / "gif-work",
    )
    # Copy hero stills from EN run
    for name in ("before_after.png", "eyetrack_before_after.png", "roast-card.png"):
        src = Path(en["artifacts"].get(name.replace("-", "_").replace(".png", ""), ""))
        mapping = {
            "before_after.png": en["artifacts"].get("before_after"),
            "eyetrack_before_after.png": en["artifacts"].get("eyetrack_before_after"),
            "roast-card.png": en["artifacts"].get("roast_card"),
        }
        src_path = Path(mapping[name])
        dest = assets / name
        dest.write_bytes(src_path.read_bytes())
    return {"en": en, "zh": zh, "gif": str(gif), "assets": str(assets)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the resume-proof visual audit suite.")
    parser.add_argument("--resume", help="Resume under audit (PDF/DOCX/MD/TXT)")
    parser.add_argument("--original", help="Original resume before AI rewrite")
    parser.add_argument("--clean", help="Clean verified rewrite for before/after")
    parser.add_argument("--jd", help="Target job description")
    parser.add_argument("--out", default="out", help="Output directory")
    parser.add_argument("--demo", action="store_true", help="Run fictional EN+ZH demo and write assets/demo")
    parser.add_argument("--lang", choices=["en", "zh"], default=None)
    args = parser.parse_args(argv)
    if args.demo:
        result = run_demo(Path(args.out))
        summary = {
            "en_score": result["en"]["overall_score"],
            "zh_score": result["zh"]["overall_score"],
            "en_jump": result["en"].get("score_jump"),
            "zh_jump": result["zh"].get("score_jump"),
            "gif": result["gif"],
            "assets": result["assets"],
        }
        json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0
    if not args.resume:
        parser.error("--resume is required unless --demo is set")
    report = audit(
        args.resume,
        original=args.original,
        jd=args.jd,
        clean=args.clean,
        out_dir=args.out,
        lang_hint=args.lang,
    )
    json.dump(
        {
            "overall_score": report["overall_score"],
            "score_jump": report.get("score_jump"),
            "truthfulness": (report.get("fabrication") or {}).get("truthfulness_score"),
            "artifacts": report.get("artifacts"),
            "top_reject_triggers": report.get("top_reject_triggers"),
        },
        sys.stdout,
        ensure_ascii=False,
        indent=2,
    )
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

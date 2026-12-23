"""Weak-verb and buzzword detector for English and Chinese resume bullets."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from resume_proof.common import (
    PLACEHOLDER_METRIC,
    bullet_lines,
    clamp,
    detect_lang,
    has_cjk,
    load_json,
    normalize_ws,
    write_json,
)
from resume_proof.extract import extract

OUTCOME_HINT_EN = re.compile(
    r"\b(reduced|increased|cut|saved|grew|improved|shipped|delivered|raised|lowered|removed|won|launched)\b",
    re.I,
)
OUTCOME_HINT_ZH = re.compile(r"(降低|提升|减少|节省|上线|交付|完成|清理|增长|缩短|覆盖)")
PASSIVE_EN = re.compile(r"\b(was|were|been|being)\s+\w+ed\b", re.I)


def _starts_with_weak(bullet: str, openers: list[str]) -> str | None:
    text = normalize_ws(bullet)
    lower = text.lower()
    for opener in sorted(openers, key=len, reverse=True):
        op = opener.strip()
        if not op:
            continue
        if has_cjk(op):
            if text.startswith(op):
                return op
        elif lower.startswith(op.lower()):
            # word boundary
            rest = lower[len(op) :]
            if not rest or not rest[0].isalnum():
                return op
    return None


def lint_bullet(bullet: str, lang: str | None = None) -> dict[str, Any]:
    lang = lang or ("zh" if has_cjk(bullet) else "en")
    rules = load_json("weak_verbs_zh.json" if lang == "zh" else "weak_verbs_en.json")
    buzz = load_json("buzzwords.json")
    buzz_list = buzz.get("zh" if lang == "zh" else "en", [])
    issues: list[dict[str, str]] = []
    text = normalize_ws(bullet)

    weak = _starts_with_weak(text, rules.get("weak_openers", []))
    if weak:
        issues.append(
            {
                "code": "weak_opener",
                "severity": "WARN",
                "detail": f"Weak opener `{weak}`. Lead with a concrete verb and a verified outcome.",
            }
        )

    lower = text.lower()
    for phrase in rules.get("passive_cliches", []):
        if phrase.lower() in lower or phrase in text:
            issues.append(
                {
                    "code": "passive_cliche",
                    "severity": "WARN",
                    "detail": f"Passive cliché `{phrase}`.",
                }
            )
            break

    for phrase in rules.get("vague_fluff", []):
        token = phrase.strip()
        if not token:
            continue
        if has_cjk(token):
            hit = token in text
        else:
            hit = re.search(rf"\b{re.escape(token)}\b", text, re.I) is not None
        if hit:
            issues.append(
                {
                    "code": "vague_fluff",
                    "severity": "INFO",
                    "detail": f"Vague fluff `{token}`.",
                }
            )
            break

    for phrase in buzz_list:
        if has_cjk(phrase):
            hit = phrase in text
        else:
            hit = re.search(rf"\b{re.escape(phrase)}\b", text, re.I) is not None
        if hit:
            issues.append(
                {
                    "code": "buzzword",
                    "severity": "WARN",
                    "detail": f"Buzzword `{phrase}`.",
                }
            )
            break

    max_words = int(rules.get("max_words", 32))
    max_chars = int(rules.get("max_chars", 220))
    if lang == "zh":
        if len(text) > max_chars:
            issues.append(
                {
                    "code": "too_long",
                    "severity": "INFO",
                    "detail": f"Bullet is {len(text)} characters; keep under {max_chars}.",
                }
            )
    else:
        words = re.findall(r"[A-Za-z0-9']+", text)
        if len(words) > max_words:
            issues.append(
                {
                    "code": "too_long",
                    "severity": "INFO",
                    "detail": f"Bullet is {len(words)} words; keep under {max_words}.",
                }
            )

    has_metric = bool(re.search(r"\d", text) or "百分" in text)
    has_outcome = bool(OUTCOME_HINT_ZH.search(text) if lang == "zh" else OUTCOME_HINT_EN.search(text))
    if not has_metric and not has_outcome:
        issues.append(
            {
                "code": "missing_outcome",
                "severity": "WARN",
                "detail": f"No outcome or verified metric. If you add one, use a real figure or {PLACEHOLDER_METRIC}.",
            }
        )

    if lang != "zh" and PASSIVE_EN.search(text):
        issues.append(
            {
                "code": "passive_voice",
                "severity": "INFO",
                "detail": "Passive voice detected.",
            }
        )

    penalty = 0
    for issue in issues:
        penalty += {"WARN": 12, "INFO": 5, "CRITICAL": 20}.get(issue["severity"], 6)
    score = int(round(clamp(100 - penalty)))
    return {
        "bullet": text,
        "lang": lang,
        "score": score,
        "issues": issues,
        "has_metric": has_metric,
        "placeholder_if_needed": None if has_metric else PLACEHOLDER_METRIC,
    }


def lint_text(text: str) -> dict[str, Any]:
    lang = detect_lang(text)
    bullets = bullet_lines(text)
    if not bullets:
        # Fall back to non-empty non-header lines that look like duties.
        for raw in (text or "").splitlines():
            s = raw.strip()
            if len(s) >= 12 and not s.isupper() and "@" not in s:
                bullets.append(s)
    results = [lint_bullet(b, "zh" if has_cjk(b) else ("en" if lang != "zh" else "zh")) for b in bullets]
    if results:
        avg = sum(r["score"] for r in results) / len(results)
    else:
        avg = 100.0
    flagged = [r for r in results if r["issues"]]
    weak = sum(1 for r in results for i in r["issues"] if i["code"] == "weak_opener")
    missing = sum(1 for r in results for i in r["issues"] if i["code"] == "missing_outcome")
    return {
        "bullet_score": int(round(avg)),
        "lang": lang,
        "bullet_count": len(results),
        "flagged_count": len(flagged),
        "weak_opener_count": weak,
        "missing_outcome_count": missing,
        "bullets": results,
        "placeholder": PLACEHOLDER_METRIC,
    }


def lint_file(path: str | Path) -> dict[str, Any]:
    extracted = extract(path)
    result = lint_text(extracted.get("text") or "")
    result["path"] = str(path)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint resume bullets for weak verbs and buzzwords.")
    parser.add_argument("path")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    payload = lint_file(args.path)
    if args.out:
        write_json(args.out, payload)
    else:
        json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

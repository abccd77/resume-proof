"""AI rewrite lie-detector: flag invented or inflated claims. Never invent replacements."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from resume_proof.common import PLACEHOLDER_METRIC, bullet_lines, clamp, normalize_ws, write_json
from resume_proof.extract import extract

CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "亿": 100000000}

PERCENT_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*%|(?P<num2>\d+(?:\.\d+)?)\s*percent|百分之(?P<cn>[零〇一二两三四五六七八九十百千万亿\d\.]+)",
    re.I,
)
CURRENCY_RE = re.compile(
    r"(?P<sym>[$¥￥€£]|USD|CNY|RMB)\s*(?P<num>\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?P<mag>[kKmMbB]|万|亿|million|billion)?"
    r"|(?P<num2>\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?P<mag2>万|亿)?\s*(?P<sym2>美元|人民币|元|dollars?)",
    re.I,
)
MULTIPLIER_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*[xX×倍]| (?P<cn>[零〇一二两三四五六七八九十]+)\s*倍".replace(" (?P", "(?P"),
    re.I,
)
TIMEFRAME_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>days?|weeks?|months?|years?|hrs?|hours?|天|周|个月|月|年|小时)"
    r"|(?P<cn>[零〇一二两三四五六七八九十]+)\s*(?P<unit2>天|周|个月|月|年|小时)",
    re.I,
)
DATE_RE = re.compile(
    r"\b(?:19|20)\d{2}(?:[./-]\d{1,2}){0,2}\b|(?:19|20)\d{2}\s*年(?:\d{1,2}\s*月)?"
)
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![A-Za-z./-])\d+(?:\.\d+)?")
ENTITY_EN_RE = re.compile(r"\b([A-Z][A-Za-z0-9&.-]+(?:[ \t]+[A-Z][A-Za-z0-9&.-]+)+)\b")
ENTITY_ACRONYM_RE = re.compile(r"\b([A-Z]{3,6})\b")
# Keep a short proper-name prefix so "示例资本" is not swallowed as "人团队服务示例资本".
ZH_ORG_SUFFIX_RE = re.compile(r"(?:公司|大学|学院|科技|资本|集团|银行|实验室)")
ZH_ORG_PREFIX_LEN = 2

STOP_ENTITIES = {
    "The",
    "This",
    "That",
    "With",
    "From",
    "And",
    "For",
    "PDF",
    "ATS",
    "HR",
    "JD",
    "AI",
    "EN",
    "ZH",
    "USA",
    "CV",
    "SQL",
    "AND",
    "THE",
    "FOR",
}
COMMON_SINGLE = {
    "responsible",
    "experience",
    "education",
    "skills",
    "summary",
    "projects",
    "university",
    "college",
}


@dataclass
class Claim:
    kind: str
    raw: str
    key: str
    value: float | None
    start: int
    end: int


def parse_cn_number(text: str) -> float | None:
    s = (text or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return float(s)
    total = 0
    current = 0
    for ch in s:
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if current == 0 and ch == "十":
                current = 1
            if unit >= 10000:
                total = (total + current) * unit
                current = 0
            else:
                total += current * unit
                current = 0
        else:
            return None
    return float(total + current)


def _num(text: str) -> float:
    return float(text.replace(",", ""))


def _zh_org_entities(text: str) -> list[tuple[str, int, int]]:
    """Extract compact Chinese org names such as 示例大学 / 示例资本."""
    found: list[tuple[str, int, int]] = []
    blob = text or ""
    for match in ZH_ORG_SUFFIX_RE.finditer(blob):
        start = match.start()
        if start < ZH_ORG_PREFIX_LEN:
            continue
        prefix = blob[start - ZH_ORG_PREFIX_LEN : start]
        if not all("\u4e00" <= ch <= "\u9fff" for ch in prefix):
            continue
        raw = prefix + match.group(0)
        found.append((raw, start - ZH_ORG_PREFIX_LEN, match.end()))
    return found


def _source_context(text: str, needle: str) -> str:
    needle = needle or ""
    if not needle:
        return ""
    for raw in (text or "").splitlines():
        if needle not in raw:
            continue
        line = raw.strip()
        line = re.sub(r"^([-*•●▪]|(\d+[\.)]))\s+", "", line)
        return line.lstrip("· ").strip()
    return needle


def extract_claims(text: str) -> list[Claim]:
    claims: list[Claim] = []
    occupied: list[tuple[int, int]] = []

    def overlaps(a: int, b: int) -> bool:
        return any(not (b <= s or a >= e) for s, e in occupied)

    def add(kind: str, raw: str, key: str, value: float | None, start: int, end: int) -> None:
        if overlaps(start, end):
            return
        occupied.append((start, end))
        claims.append(Claim(kind, raw, key, value, start, end))

    for m in PERCENT_RE.finditer(text):
        if m.group("num"):
            value = _num(m.group("num"))
        elif m.group("num2"):
            value = _num(m.group("num2"))
        else:
            parsed = parse_cn_number(m.group("cn") or "")
            value = parsed if parsed is not None else None
        key = f"percent:{value:.4f}" if value is not None else f"percent:{m.group(0).lower()}"
        add("percent", m.group(0), key, value, m.start(), m.end())

    for m in CURRENCY_RE.finditer(text):
        raw_num = m.group("num") or m.group("num2") or "0"
        value = _num(raw_num)
        mag = (m.group("mag") or m.group("mag2") or "").lower()
        factor = {"": 1, "k": 1_000, "m": 1_000_000, "million": 1_000_000, "b": 1_000_000_000, "billion": 1_000_000_000, "万": 10_000, "亿": 100_000_000}.get(mag, 1)
        value *= factor
        add("currency", m.group(0), f"currency:{value:.2f}", value, m.start(), m.end())

    for m in MULTIPLIER_RE.finditer(text):
        if m.group("num"):
            value = _num(m.group("num"))
        else:
            value = parse_cn_number(m.group("cn") or "")
        key = f"multiplier:{value:.4f}" if value is not None else f"multiplier:{m.group(0)}"
        add("multiplier", m.group(0), key, value, m.start(), m.end())

    for m in TIMEFRAME_RE.finditer(text):
        if m.group("num"):
            value = _num(m.group("num"))
            unit = (m.group("unit") or "").lower()
        else:
            value = parse_cn_number(m.group("cn") or "")
            unit = (m.group("unit2") or "").lower()
        unit_key = {
            "day": "day",
            "days": "day",
            "天": "day",
            "week": "week",
            "weeks": "week",
            "周": "week",
            "month": "month",
            "months": "month",
            "个月": "month",
            "月": "month",
            "year": "year",
            "years": "year",
            "年": "year",
            "hour": "hour",
            "hours": "hour",
            "hr": "hour",
            "hrs": "hour",
            "小时": "hour",
        }.get(unit, unit)
        key = f"time:{value}:{unit_key}" if value is not None else f"time:{m.group(0)}"
        add("timeframe", m.group(0), key, value, m.start(), m.end())

    for m in DATE_RE.finditer(text):
        raw = m.group(0)
        year = re.search(r"(?:19|20)\d{2}", raw)
        key = f"date:{year.group(0) if year else raw}"
        add("date", raw, key, float(year.group(0)) if year else None, m.start(), m.end())

    for m in NUMBER_RE.finditer(text):
        raw = m.group(0)
        value = _num(raw)
        # skip years already captured as dates
        if 1900 <= value <= 2100 and "." not in raw and "," not in raw:
            continue
        add("number", raw, f"number:{value:.4f}", value, m.start(), m.end())

    for m in ENTITY_EN_RE.finditer(text):
        raw = m.group(1).strip()
        if raw in STOP_ENTITIES:
            continue
        words = raw.split()
        if words and all(w.isupper() for w in words):
            continue
        add("entity", raw, f"entity:{raw.lower()}", None, m.start(), m.end())

    for raw, start, end in _zh_org_entities(text):
        add("entity", raw, f"entity:{raw}", None, start, end)

    for m in ENTITY_ACRONYM_RE.finditer(text):
        raw = m.group(1)
        if raw in STOP_ENTITIES:
            continue
        add("entity", raw, f"entity:{raw.lower()}", None, m.start(), m.end())

    claims.sort(key=lambda c: (c.start, c.end))
    return claims


def _claim_index(claims: list[Claim]) -> dict[str, list[Claim]]:
    idx: dict[str, list[Claim]] = {}
    for claim in claims:
        idx.setdefault(claim.key, []).append(claim)
    return idx


def _severity_for(kind: str) -> str:
    if kind in {"percent", "currency", "multiplier", "number"}:
        return "CRITICAL"
    return "WARN"


def _nearby_original_value(claim: Claim, original_claims: list[Claim]) -> Claim | None:
    same_kind = [c for c in original_claims if c.kind == claim.kind and c.value is not None]
    if not same_kind or claim.value is None:
        return None
    # If rewrite value is strictly larger than every original value of this kind, treat as inflation.
    smaller = [c for c in same_kind if c.value < claim.value]
    if smaller and all(c.value != claim.value for c in same_kind):
        return max(smaller, key=lambda c: c.value or 0)
    return None


def missing_metric_notes(text: str) -> list[dict[str, str]]:
    notes = []
    for bullet in bullet_lines(text):
        if not re.search(r"\d", bullet) and "百分" not in bullet:
            notes.append(
                {
                    "bullet": bullet,
                    "suggestion": PLACEHOLDER_METRIC,
                    "note": "No verified metric in this bullet. Do not invent a replacement.",
                }
            )
    return notes


def compare_texts(original: str, rewrite: str) -> dict[str, Any]:
    original = original or ""
    rewrite = rewrite or ""
    orig_claims = extract_claims(original)
    new_claims = extract_claims(rewrite)
    orig_keys = {c.key for c in orig_claims}
    orig_raw = {normalize_ws(c.raw).lower() for c in orig_claims}
    findings: list[dict[str, Any]] = []

    original_l = original.lower()
    for claim in new_claims:
        if claim.key in orig_keys or normalize_ws(claim.raw).lower() in orig_raw:
            continue
        if claim.kind == "entity" and claim.raw.lower() in original_l:
            continue
        inflated_from = _nearby_original_value(claim, orig_claims)
        severity = _severity_for(claim.kind)
        if claim.kind in {"entity", "date", "timeframe"}:
            severity = "WARN"
        reason = "invented"
        detail = f"Rewrite introduces {claim.kind} `{claim.raw}` that is absent from the original."
        if inflated_from is not None and claim.kind in {"percent", "currency", "multiplier", "number"}:
            reason = "inflated"
            detail = (
                f"Rewrite inflates {claim.kind} from `{inflated_from.raw}` to `{claim.raw}`."
            )
        findings.append(
            {
                "severity": severity,
                "kind": claim.kind,
                "reason": reason,
                "claim": claim.raw,
                "context": _source_context(rewrite, claim.raw),
                "normalized": claim.key,
                "original_nearby": inflated_from.raw if inflated_from else None,
                "detail": detail,
                "replacement": None,
                "guidance": (
                    "Remove the unverified claim or restore the original wording. "
                    f"If a metric is required, use {PLACEHOLDER_METRIC} until a verified figure exists."
                ),
            }
        )

    # Scope / entity changes: original entities missing from rewrite
    rewrite_keys = {c.key for c in new_claims}
    for claim in orig_claims:
        if claim.kind == "entity" and claim.key not in rewrite_keys and claim.raw.lower() not in rewrite.lower():
            findings.append(
                {
                    "severity": "WARN",
                    "kind": "entity",
                    "reason": "scope_changed",
                    "claim": claim.raw,
                    "context": _source_context(original, claim.raw) or claim.raw,
                    "normalized": claim.key,
                    "original_nearby": claim.raw,
                    "detail": f"Original entity `{claim.raw}` disappeared or was renamed in the rewrite.",
                    "replacement": None,
                    "guidance": "Keep verified employer, school, and product names unchanged unless the candidate confirms a correction.",
                }
            )

    critical = sum(1 for f in findings if f["severity"] == "CRITICAL")
    warn = sum(1 for f in findings if f["severity"] == "WARN")
    score = clamp(100 - 16 * critical - 5 * min(warn, 6))
    missing = missing_metric_notes(rewrite)
    return {
        "truthfulness_score": int(round(score)),
        "critical_count": critical,
        "warn_count": warn,
        "findings": findings,
        "original_claims": [asdict(c) for c in orig_claims],
        "rewrite_claims": [asdict(c) for c in new_claims],
        "missing_metrics": missing,
        "placeholder": PLACEHOLDER_METRIC,
        "policy": "Never invent replacement metrics. Flag only; suggest [insert verified metric].",
    }


def _load_text(path: str | Path) -> str:
    path = Path(path)
    if path.suffix.lower() in {".pdf", ".docx"}:
        return extract(path)["text"]
    return path.read_text(encoding="utf-8")


def compare_files(original: str | Path, rewrite: str | Path) -> dict[str, Any]:
    result = compare_texts(_load_text(original), _load_text(rewrite))
    result["original_path"] = str(original)
    result["rewrite_path"] = str(rewrite)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Detect invented claims in an AI-rewritten resume.")
    parser.add_argument("--original", required=True)
    parser.add_argument("--rewrite", required=True)
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    payload = compare_files(args.original, args.rewrite)
    if args.out:
        write_json(args.out, payload)
    else:
        json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

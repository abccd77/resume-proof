from __future__ import annotations

from pathlib import Path

from resume_proof.common import PLACEHOLDER_METRIC
from resume_proof.fabrication_guard import compare_files, compare_texts, extract_claims, parse_cn_number


ORIGINAL = """
Alex Chen
Northstar Tech
- Delivered weekly reporting for 4 stakeholders
- Removed 1200 duplicate records
"""

REWRITE = """
Alex Chen
Northstar Tech
- Spearheaded analytics and increased revenue 37%
- Unlocked $2.4M in savings
- Led a 12-person team
"""


def test_identical_text_scores_100():
    result = compare_texts(ORIGINAL, ORIGINAL)
    assert result["truthfulness_score"] == 100
    assert result["findings"] == []


def test_invented_percent_and_currency_are_critical():
    result = compare_texts(ORIGINAL, REWRITE)
    claims = {f["claim"] for f in result["findings"] if f["severity"] == "CRITICAL"}
    assert any("37%" in c for c in claims)
    assert any("2.4" in c or "$2.4M" in c for c in claims)
    assert result["truthfulness_score"] < 80
    assert result["critical_count"] >= 2


def test_never_invents_replacements():
    result = compare_texts(ORIGINAL, REWRITE)
    blob = str(result)
    assert PLACEHOLDER_METRIC in blob
    for finding in result["findings"]:
        assert finding["replacement"] is None
        assert "37%" not in (finding.get("guidance") or "") or "Remove" in finding["guidance"]


def test_zh_percent_and_cn_number():
    assert parse_cn_number("三十七") == 37
    original = "陈同学\n- 清理 1200 条重复记录"
    rewrite = "陈同学\n- 营收提升37%\n- 节省成本240万元"
    result = compare_texts(original, rewrite)
    assert result["critical_count"] >= 1
    assert any(f["kind"] in {"percent", "currency", "number"} for f in result["findings"])


def test_scope_entity_warn():
    original = "Alex Chen worked at Northstar Tech"
    rewrite = "Alex Chen worked at Northstar Tech and Example Capital"
    result = compare_texts(original, rewrite)
    assert any(f["severity"] == "WARN" and f["kind"] == "entity" for f in result["findings"])


def test_example_files(examples: Path):
    result = compare_files(examples / "en" / "original.md", examples / "en" / "fabricated.md")
    assert result["truthfulness_score"] < 90
    assert any("37%" in f["claim"] for f in result["findings"])


def test_extract_claims_percent_key():
    claims = extract_claims("increased revenue 37% and 37 percent")
    keys = {c.key for c in claims if c.kind == "percent"}
    assert any(k.startswith("percent:37") for k in keys)


def test_zh_org_entity_is_not_mid_phrase():
    rewrite = "陈同学\n- 带领 12 人团队服务示例资本\n示例大学 — 示例学学士"
    claims = extract_claims(rewrite)
    entities = {c.raw for c in claims if c.kind == "entity"}
    assert "示例资本" in entities
    assert "示例大学" in entities
    assert "人团队服务示例资本" not in entities
    result = compare_texts("陈同学\n示例大学", rewrite)
    invented = [f for f in result["findings"] if f["kind"] == "entity" and f["reason"] == "invented"]
    assert any(f["claim"] == "示例资本" for f in invented)
    assert any("带领 12 人团队服务示例资本" in (f.get("context") or "") for f in invented)

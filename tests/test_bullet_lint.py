from __future__ import annotations

from pathlib import Path

from resume_proof.bullet_lint import lint_bullet, lint_file, lint_text
from resume_proof.common import PLACEHOLDER_METRIC


def test_weak_opener_en():
    result = lint_bullet("Responsible for weekly reporting")
    codes = {i["code"] for i in result["issues"]}
    assert "weak_opener" in codes
    assert result["placeholder_if_needed"] == PLACEHOLDER_METRIC


def test_weak_opener_zh():
    result = lint_bullet("负责每周汇报")
    codes = {i["code"] for i in result["issues"]}
    assert "weak_opener" in codes


def test_strong_metric_bullet_scores_higher():
    weak = lint_bullet("Helped with various tasks")
    strong = lint_bullet("Removed 1200 duplicate records from the sample warehouse")
    assert strong["score"] > weak["score"]
    assert strong["has_metric"] is True


def test_buzzword_flagged():
    result = lint_bullet("Leveraged synergy to move the needle")
    codes = {i["code"] for i in result["issues"]}
    assert "buzzword" in codes


def test_zh_buzzword():
    result = lint_bullet("通过看板赋能业务闭环")
    codes = {i["code"] for i in result["issues"]}
    assert "buzzword" in codes


def test_original_example_has_weak_openers(examples: Path):
    result = lint_file(examples / "en" / "original.md")
    assert result["weak_opener_count"] >= 2
    zh = lint_file(examples / "zh" / "original.md")
    assert zh["weak_opener_count"] >= 2


def test_lint_text_counts():
    text = "- Responsible for reports\n- Delivered weekly reporting for 4 stakeholders\n"
    result = lint_text(text)
    assert result["bullet_count"] == 2
    assert result["flagged_count"] >= 1

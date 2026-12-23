from __future__ import annotations

import re
from pathlib import Path

ALLOWED_EMAIL = re.compile(r"@(example\.com|example\.org)$", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SECRETISH = re.compile(r"(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]+['\"]", re.I)
TRACKER = re.compile(r"google-analytics|googletagmanager|cdn\.jsdelivr|unpkg\.com|fonts\.googleapis", re.I)

SKIP_DIRS = {".git", ".pytest_cache", "__pycache__", "out", ".venv"}


def _files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in {".png", ".gif", ".pdf", ".docx", ".pyc"}:
            continue
        if path.name == "test_privacy.py":
            continue
        yield path


def test_no_real_emails_or_trackers(repo_root: Path):
    for path in _files(repo_root):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for email in EMAIL.findall(text):
            assert ALLOWED_EMAIL.search(email), f"non-fictional email in {path}: {email}"
        assert not SECRETISH.search(text), f"secret-like assignment in {path}"
        assert not TRACKER.search(text), f"tracker/CDN reference in {path}"


def test_fictional_identities_present(repo_root: Path):
    blob = (repo_root / "examples" / "en" / "original.md").read_text(encoding="utf-8")
    assert "Alex Chen" in blob
    assert "Example University" in blob
    assert "Northstar Tech" in blob
    zh = (repo_root / "examples" / "zh" / "original.md").read_text(encoding="utf-8")
    assert "陈同学" in zh

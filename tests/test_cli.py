from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_module_cli_en(examples: Path, tmp_path: Path, repo_root: Path):
    out = tmp_path / "en"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "resume_proof",
            "--resume",
            str(examples / "en" / "fabricated.md"),
            "--original",
            str(examples / "en" / "original.md"),
            "--clean",
            str(examples / "en" / "clean.md"),
            "--jd",
            str(examples / "en" / "jd.md"),
            "--out",
            str(out),
        ],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert "overall_score" in payload
    assert (out / "report.json").exists()
    assert (out / "roast-card.png").exists()


def test_script_cli_zh(examples: Path, tmp_path: Path, repo_root: Path):
    out = tmp_path / "zh"
    proc = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "render_review.py"),
            "--resume",
            str(examples / "zh" / "fabricated.md"),
            "--original",
            str(examples / "zh" / "original.md"),
            "--jd",
            str(examples / "zh" / "jd.md"),
            "--out",
            str(out),
            "--lang",
            "zh",
        ],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert (out / "report.html").exists()


def test_extract_script(examples: Path, repo_root: Path):
    proc = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "extract.py"), str(examples / "en" / "original.pdf")],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["blocks"]

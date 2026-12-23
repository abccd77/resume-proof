"""JD coverage and keyword-gap analyzer with bilingual tokenization."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from resume_proof.common import clamp, detect_lang, has_cjk, unique, write_json
from resume_proof.extract import extract

STOP_EN = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "your",
    "you",
    "our",
    "are",
    "will",
    "have",
    "has",
    "job",
    "role",
    "team",
    "work",
    "working",
    "ability",
    "including",
    "using",
    "used",
    "into",
    "about",
    "across",
    "plus",
    "etc",
    "such",
    "than",
    "then",
    "they",
    "their",
    "who",
    "what",
    "when",
    "where",
    "a",
    "an",
    "to",
    "of",
    "in",
    "on",
    "or",
    "as",
    "by",
    "at",
    "be",
    "is",
    "we",
    "all",
    "any",
    "can",
    "may",
    "must",
    "should",
    "required",
    "requirements",
    "preferred",
    "nice",
    "bonus",
    "experience",
    "years",
    "year",
    "strong",
    "good",
    "excellent",
    "skills",
    "skill",
}

STOP_ZH = {
    "负责",
    "以及",
    "或者",
    "具有",
    "相关",
    "工作",
    "能力",
    "优先",
    "要求",
    "岗位",
    "职责",
    "我们",
    "进行",
    "以上",
    "以下",
    "熟悉",
    "了解",
    "良好",
    "较强",
    "以上学历",
    "任职",
    "加分",
}

ALIASES = {
    "sql": ["sql", "结构化查询", "mysql", "postgresql", "postgres"],
    "python": ["python", "pandas"],
    "dashboard": ["dashboard", "dashboards", "看板", "仪表盘", "报表"],
    "stakeholder": ["stakeholder", "stakeholders", "利益相关方", "业务方"],
    "reporting": ["reporting", "report", "reports", "汇报", "报告"],
    "excel": ["excel", "spreadsheet", "电子表格"],
    "a/b testing": ["a/b testing", "ab testing", "a/b test", "ab test", "实验"],
    "dbt": ["dbt"],
    "tableau": ["tableau"],
    "etl": ["etl", "数据管道", "pipeline"],
    "communication": ["communication", "communicate", "沟通"],
}

REQUIRED_MARKERS = re.compile(
    r"(required|requirements|must have|任职要求|岗位要求|必备|需要)", re.I
)
OPTIONAL_MARKERS = re.compile(
    r"(nice to have|preferred|bonus|plus|加分|优先|更佳)", re.I
)


def tokenize_en(text: str) -> list[str]:
    return [t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9+.#/-]*", text or "")]


def tokenize_zh(text: str) -> list[str]:
    chars = re.findall(r"[\u4e00-\u9fff]+", text or "")
    tokens: list[str] = []
    for run in chars:
        tokens.append(run)
        if len(run) >= 2:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
        if len(run) >= 3:
            tokens.extend(run[i : i + 3] for i in range(len(run) - 2))
    return tokens


def tokenize(text: str) -> list[str]:
    return unique(tokenize_en(text) + tokenize_zh(text))


def _canonical(term: str) -> str:
    key = term.lower().strip()
    for canon, aliases in ALIASES.items():
        if key == canon or key in aliases:
            return canon
    return key


def _contains_term(haystack: str, term: str) -> bool:
    h = haystack.lower()
    t = term.lower().strip()
    if not t:
        return False
    aliases = ALIASES.get(_canonical(t), [t])
    for alias in unique([t, _canonical(t), *aliases]):
        if has_cjk(alias):
            if alias in haystack:
                return True
        else:
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(alias.lower())}(?![A-Za-z0-9])", h):
                return True
    return False


def _split_sections(jd: str) -> tuple[list[str], list[str], list[str]]:
    required: list[str] = []
    optional: list[str] = []
    other: list[str] = []
    mode = "other"
    for raw in (jd or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if OPTIONAL_MARKERS.search(line) and len(line) < 40:
            mode = "optional"
            continue
        if REQUIRED_MARKERS.search(line) and len(line) < 40:
            mode = "required"
            continue
        item = re.sub(r"^([-*•●]|\d+[\.)])\s+", "", line).strip()
        if mode == "required":
            required.append(item)
        elif mode == "optional":
            optional.append(item)
        else:
            other.append(item)
    return required, optional, other


def _skill_candidates(lines: list[str]) -> list[str]:
    skills: list[str] = []
    structured = bool(lines) and all(len(line) <= 48 for line in lines)
    for line in lines:
        item = line.strip(" .;:：")
        if not item:
            continue
        if structured:
            if "," in item or "、" in item or "/" in item:
                for part in re.split(r"[,/、|]", item):
                    p = part.strip()
                    if 1 < len(p) <= 32:
                        skills.append(p)
            else:
                skills.append(item)
            continue
        if 1 < len(item) <= 42:
            skills.append(item)
        for token in tokenize_en(item):
            if token not in STOP_EN and len(token) > 1:
                skills.append(token)
        for run in re.findall(r"[\u4e00-\u9fff]{2,8}", item):
            if run not in STOP_ZH:
                skills.append(run)
    cleaned = []
    for skill in skills:
        s = skill.strip(" .;:：")
        if not s:
            continue
        if s.lower() in STOP_EN or s in STOP_ZH:
            continue
        cleaned.append(s)
    return unique(cleaned)


def match_texts(resume: str, jd: str) -> dict[str, Any]:
    required_lines, optional_lines, other_lines = _split_sections(jd)
    required = _skill_candidates(required_lines or other_lines)
    optional = _skill_candidates(optional_lines)
    # Drop optional items that already sit in required.
    req_canon = {_canonical(s) for s in required}
    optional = [s for s in optional if _canonical(s) not in req_canon]

    matched = [s for s in required if _contains_term(resume, s)]
    missing = [s for s in required if not _contains_term(resume, s)]
    bonus = [s for s in optional if _contains_term(resume, s)]
    optional_missing = [s for s in optional if not _contains_term(resume, s)]

    coverage = (len(matched) / len(required) * 100.0) if required else 0.0
    bonus_boost = min(8.0, 2.0 * len(bonus))
    score = clamp(coverage + (bonus_boost if required else 0.0))
    return {
        "coverage_score": int(round(score)),
        "required_total": len(required),
        "matched": matched,
        "missing_critical": missing,
        "optional_bonus": bonus,
        "optional_missing": optional_missing,
        "resume_lang": detect_lang(resume),
        "jd_lang": detect_lang(jd),
        "resume_tokens": tokenize(resume)[:80],
        "jd_tokens": tokenize(jd)[:80],
        "honesty": "Coverage counts only terms actually present in the resume. Synonyms match only through the alias table.",
    }


def _load(path: str | Path) -> str:
    path = Path(path)
    if path.suffix.lower() in {".pdf", ".docx"}:
        return extract(path)["text"]
    return path.read_text(encoding="utf-8")


def match_files(resume: str | Path, jd: str | Path) -> dict[str, Any]:
    result = match_texts(_load(resume), _load(jd))
    result["resume_path"] = str(resume)
    result["jd_path"] = str(jd)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare a resume against a job description.")
    parser.add_argument("--resume", required=True)
    parser.add_argument("--jd", required=True)
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    payload = match_files(args.resume, args.jd)
    if args.out:
        write_json(args.out, payload)
    else:
        json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

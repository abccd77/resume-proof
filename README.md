# resume-proof

**Catch AI-fabricated numbers, broken ATS parsing, and 6-second recruiter blind spots — local, bilingual, zero API.**

投递前给简历做一次 X 光体检：红笔揪出 AI 偷编数字、透视 ATS 乱序解析、模拟 HR 6 秒眼动热力图。纯本地、中英双语、零 API。

![resume-proof demo](assets/demo/demo.gif)

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Zero API](https://img.shields.io/badge/API-zero-success.svg)](#honesty)
[![Bilingual](https://img.shields.io/badge/lang-EN%20%2B%20ZH-orange.svg)](README.zh-CN.md)

`resume-proof` is an Agent Skill plus a local CLI. Drop in a resume, an optional original draft, and a job description. Get a truthfulness score, an ATS X-ray, a recruiter-scan heatmap, red-pen bullet notes, and a shareable roast card.

All sample people, schools, and companies in this repo are fictional: **Alex Chen**, **陈同学**, **Northstar Tech**, **Example Capital**, **Example University**.

## 30-second quickstart

```bash
git clone https://github.com/abccd77/resume-proof.git resume-proof
cd resume-proof
python -m pip install -r requirements.txt
python examples/generate_examples.py
python -m resume_proof --demo --out out/demo
```

Audit your own files:

```bash
python -m resume_proof \
  --resume examples/en/fabricated.md \
  --original examples/en/original.md \
  --clean examples/en/clean.md \
  --jd examples/en/jd.md \
  --out out/en
```

Chinese:

```bash
python -m resume_proof \
  --resume examples/zh/fabricated.md \
  --original examples/zh/original.md \
  --clean examples/zh/clean.md \
  --jd examples/zh/jd.md \
  --out out/zh --lang zh
```

Agent Skill install:

```bash
npx skills add abccd77/resume-proof
```

## What you get

| Artifact | Why it exists |
| --- | --- |
| `report.json` | Machine-readable audit for agents and CI |
| `report.html` | Offline tabbed report, no CDN |
| `roast-card.png` | Shareable scorecard |
| `before_after.png` | Fabricated draft vs clean verified draft |
| `eyetrack.png` / `eyetrack_before_after.png` | 6-second attention overlay |
| `assets/demo/demo.gif` | 11-second hero loop |

![roast card](assets/demo/roast-card.png)

![before after](assets/demo/before_after.png)

![eyetrack before after](assets/demo/eyetrack_before_after.png)

## Signature modules

1. **AI Rewrite Lie-Detector** (`scripts/fabrication_guard.py`)  
   Extracts percentages, currencies, multipliers, timeframes, dates, numbers, and entities. Flags invented or inflated claims. `CRITICAL` for metrics / % / money. `WARN` for scope or entity drift. Truthfulness score 0–100. Never invents a replacement figure.

2. **ATS Parser X-Ray** (`scripts/ats_check.py`)  
   Multi-column layouts, tables, text boxes, header/footer contact traps, non-standard headers, missing email/phone, image-only PDFs, reading-order scramble. Prints **What the ATS Actually Reads**.

3. **Recruiter 6-Second Heatmap** (`scripts/eyetrack_sim.py`)  
   Deterministic F-pattern, top-third anchoring, type contrast, quantified-result clustering, wall-of-text penalty, whitespace balance.

4. **Weak-Verb & Buzzword Detector** (`scripts/bullet_lint.py`)  
   EN + ZH rules in `references/`. Flags `Responsible for`, `Helped`, `负责`, `参与`, fluff, and missing outcomes.

5. **JD Coverage Gap** (`scripts/jd_match.py`)  
   Bilingual tokenization, matched / missing-critical / optional-bonus skills, honest coverage score.

## vs a plain prompt pack

| | Prompt pack | resume-proof |
| --- | --- | --- |
| Invented “+37% revenue” | Often rewritten prettier | Flagged CRITICAL, score drops |
| Two-column PDF | Invisible in chat | ATS scramble view |
| Recruiter skim | Vague advice | Heatmap overlay PNG |
| Chinese + English | Hit or miss | Shared rules + CJK fonts |
| Privacy | Paste into a model | Local CPU, zero API |
| CI | None | `pytest` + CLI smoke |

## Architecture

```
resume / original / JD
        │
        ▼
   extract.py  →  blocks with bbox, font, page
        │
        ├── fabrication_guard.py
        ├── ats_check.py
        ├── eyetrack_sim.py
        ├── bullet_lint.py
        └── jd_match.py
        │
        ▼
   render_review.py  →  JSON · HTML · PNG · GIF
```

## Fonts

Rendering looks up system fonts and prefers Noto Sans CJK SC, WenQuanYi Micro Hei, or Droid Sans Fallback for Chinese. On Debian/Ubuntu:

```bash
sudo apt-get install -y fonts-noto-cjk
```

No font files are bundled. If no CJK face is installed, Latin still renders and the CLI reports the gap.

## Honesty

- Heatmaps are **heuristic visual-hierarchy simulations**, not eye-tracker recordings.
- Scores are deterministic lint results, not hiring predictions.
- The tool never invents metrics. Missing proof is marked `[insert verified metric]`.
- Demo identities are fictional. Do not commit real resumes to this repository.

## Tests

```bash
python -m pytest -q
```

## License

MIT. See [LICENSE](LICENSE). Chinese docs: [README.zh-CN.md](README.zh-CN.md).

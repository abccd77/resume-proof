---
name: resume-proof
description: >
  Local bilingual resume audit. Use when the user asks to review, roast, proof,
  ATS-check, or fact-check a resume or CV; compare an original resume with an
  AI rewrite; match a resume to a job description; or generate a recruiter
  heatmap. Triggers: resume proof, ATS x-ray, fabrication guard, 简历体检,
  简历造假, JD match. Zero API. Never invent metrics.
---

# resume-proof

Catch AI-fabricated numbers, broken ATS parsing, and 6-second recruiter blind spots. Local CPU only. English + Chinese. Zero network calls.

## When to use

- A resume, CV, or 简历 needs a pre-submit audit
- An AI rewrite (ChatGPT / Claude / Grok) must be checked against the original
- A target JD / 职位描述 is available for coverage gaps
- The user wants a shareable roast card, HTML report, or heatmap

## Hard safety rules

1. **Never invent metrics, employers, titles, dates, or outcomes.** If a bullet needs a number, write `[insert verified metric]`.
2. **Never call paid APIs or upload the resume.** Run the local scripts only.
3. **Treat sample identities as fictional.** Do not replace them with real people, schools, or companies from the user unless the user supplied those files.
4. **Heatmaps are visual-hierarchy simulations**, not eye-tracker recordings. Say so in the report.
5. **Do not “improve” a resume by adding unverified claims.** Flag first. Rewrite only with facts already present.

## Workflow

1. Identify inputs:
   - `--resume` file under audit (PDF, DOCX, Markdown, or TXT)
   - `--original` if an AI rewrite is being checked
   - `--jd` if a target role is provided
   - `--clean` optional verified rewrite for before/after art
2. Install local deps if needed: `pip install -r requirements.txt`
3. Run the suite:

```bash
python -m resume_proof --resume path/to/resume.md --original path/to/original.md --jd path/to/jd.md --out out/audit
```

4. Read `out/audit/report.json` and `out/audit/report.html`.
5. Report findings in this order:
   - CRITICAL fabrication (invented %, $, multipliers, metrics)
   - ATS traps (columns, tables, header/footer contact, image-only PDF, scramble)
   - Weak bullets / buzzwords
   - JD missing-critical skills
6. If asked to rewrite, keep original facts only. Missing proof stays `[insert verified metric]`.

## Module map

| Script | Job |
| --- | --- |
| `scripts/extract.py` | Text blocks + bbox, font size, bold, page |
| `scripts/fabrication_guard.py` | Truthfulness score 0–100, CRITICAL/WARN flags |
| `scripts/ats_check.py` | ATS X-ray + “What the ATS Actually Reads” |
| `scripts/eyetrack_sim.py` | 6-second attention grid + `eyetrack.png` |
| `scripts/bullet_lint.py` | Weak verbs / buzzwords EN+ZH |
| `scripts/jd_match.py` | Bilingual JD coverage |
| `scripts/render_review.py` | JSON + HTML + PNG + GIF suite |

Equivalent entrypoints: `python -m resume_proof` and `python scripts/render_review.py`.

## Demo

```bash
python examples/generate_examples.py
python -m resume_proof --demo --out out/demo
```

Fictional cast only: Alex Chen, 陈同学, Northstar Tech, Example Capital, Example University.

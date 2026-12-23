#!/usr/bin/env python3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resume_proof.jd_match import match_files, match_texts, main

if __name__ == "__main__":
    raise SystemExit(main())

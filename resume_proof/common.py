"""Shared paths, fonts, I/O, and text helpers. Zero network."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Iterable

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent

PLACEHOLDER_METRIC = "[insert verified metric]"

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}"
    r"|\b\d{3}[\s.-]\d{4}\b"
    r"|(?:\+?86[\s.-]?)?1[3-9]\d{9}"
)
CJK_RE = re.compile(r"[\u3400-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.#/-]*")

STANDARD_HEADERS_EN = {
    "experience",
    "work experience",
    "professional experience",
    "employment",
    "education",
    "skills",
    "technical skills",
    "projects",
    "summary",
    "professional summary",
    "objective",
    "certifications",
    "awards",
    "publications",
    "languages",
    "volunteer",
    "interests",
    "contact",
}
STANDARD_HEADERS_ZH = {
    "工作经历",
    "工作经验",
    "实习经历",
    "教育背景",
    "教育经历",
    "专业技能",
    "技能",
    "项目经历",
    "项目经验",
    "自我评价",
    "个人总结",
    "获奖情况",
    "证书",
    "语言能力",
    "联系方式",
    "求职意向",
}


def references_dir() -> Path:
    env = os.environ.get("RESUME_PROOF_REFERENCES")
    candidates = []
    if env:
        candidates.append(Path(env))
    candidates.extend(
        [
            REPO_ROOT / "references",
            PACKAGE_DIR / "references",
            Path.cwd() / "references",
        ]
    )
    for path in candidates:
        if path.is_dir():
            return path
    raise FileNotFoundError("references/ directory not found")


def load_json(name: str) -> Any:
    path = references_dir() / name
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def read_text(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def write_json(path: str | Path, payload: Any) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def has_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text or ""))


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def detect_lang(text: str) -> str:
    cjk = len(CJK_RE.findall(text or ""))
    latin = len(LATIN_WORD_RE.findall(text or ""))
    if cjk >= 8 and cjk >= latin:
        return "zh"
    if cjk >= 8 and latin >= 8:
        return "bilingual"
    return "en"


def extract_emails(text: str) -> list[str]:
    return EMAIL_RE.findall(text or "")


def extract_phones(text: str) -> list[str]:
    return [m.group(0) for m in PHONE_RE.finditer(text or "")]


def bullet_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in (text or "").splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        if re.match(r"^([-*•●▪]|(\d+[\.)]))\s+", stripped):
            lines.append(re.sub(r"^([-*•●▪]|(\d+[\.)]))\s+", "", stripped))
        elif stripped.startswith("·"):
            lines.append(stripped.lstrip("· ").strip())
    return lines


def looks_like_header(line: str) -> bool:
    s = normalize_ws(line).rstrip(":：")
    if not s or len(s) > 42:
        return False
    key = s.lower()
    if key in STANDARD_HEADERS_EN or s in STANDARD_HEADERS_ZH:
        return True
    if s.isupper() and 2 <= len(s.split()) <= 5:
        return True
    if re.fullmatch(r"[\u4e00-\u9fff]{2,8}", s):
        return True
    return False


def _font_candidates(bold: bool, cjk: bool) -> list[tuple[str, int]]:
    windir = os.environ.get("WINDIR", r"C:\Windows")
    if cjk:
        names = (
            [
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
                ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
                ("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf", 0),
                ("/System/Library/Fonts/PingFang.ttc", 0),
                ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
                (str(Path(windir) / "Fonts" / "msyhbd.ttc"), 0),
                (str(Path(windir) / "Fonts" / "msyh.ttc"), 0),
                (str(Path(windir) / "Fonts" / "simhei.ttf"), 0),
            ]
            if bold
            else [
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc", 2),
                ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
                ("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf", 0),
                ("/System/Library/Fonts/PingFang.ttc", 0),
                ("/System/Library/Fonts/STHeiti Light.ttc", 0),
                (str(Path(windir) / "Fonts" / "msyh.ttc"), 0),
                (str(Path(windir) / "Fonts" / "simsun.ttc"), 0),
            ]
        )
        return names
    latin = (
        [
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
            ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0),
            ("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", 0),
            ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
            (str(Path(windir) / "Fonts" / "arialbd.ttf"), 0),
        ]
        if bold
        else [
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
            ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 0),
            ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", 0),
            ("/System/Library/Fonts/Supplemental/Arial.ttf", 0),
            (str(Path(windir) / "Fonts" / "arial.ttf"), 0),
        ]
    )
    return latin


def find_font_path(bold: bool = False, cjk: bool = False) -> tuple[str, int] | None:
    for path, index in _font_candidates(bold=bold, cjk=cjk):
        if Path(path).is_file():
            return path, index
    if cjk:
        return find_font_path(bold=bold, cjk=False)
    return None


def load_font(size: int, bold: bool = False, cjk: bool = False):
    from PIL import ImageFont

    found = find_font_path(bold=bold, cjk=cjk)
    if not found:
        return ImageFont.load_default()
    path, index = found
    try:
        return ImageFont.truetype(path, size=size, index=index)
    except OSError:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            return ImageFont.load_default()


def font_supports_cjk(font) -> bool:
    try:
        mask = font.getmask("汉")
        bbox = mask.getbbox()
        return bool(bbox)
    except Exception:
        return False


def cjk_font_available() -> bool:
    font = load_font(24, cjk=True)
    return font_supports_cjk(font)


def text_width(draw, text: str, font) -> int:
    if not text:
        return 0
    box = draw.textbbox((0, 0), text, font=font)
    return int(box[2] - box[0])


def _break_long_token(draw, token: str, font, max_width: int) -> list[str]:
    if not token:
        return [""]
    if text_width(draw, token, font) <= max_width:
        return [token]
    lines: list[str] = []
    current = ""
    for ch in token:
        trial = current + ch
        if current and text_width(draw, trial, font) > max_width:
            lines.append(current)
            current = ch
        else:
            current = trial
    if current:
        lines.append(current)
    return lines or [""]


def wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    """Wrap Latin by word and CJK by character so every line fits max_width."""
    text = text or ""
    if not text:
        return [""]
    max_width = max(8, int(max_width))
    if has_cjk(text):
        lines: list[str] = []
        current = ""
        for ch in text:
            trial = current + ch
            if current and text_width(draw, trial, font) > max_width:
                lines.append(current)
                current = ch
            else:
                current = trial
        if current:
            lines.append(current)
        return lines or [""]
    words = text.split()
    if not words:
        return [""]
    lines = []
    current = ""
    for word in words:
        pieces = _break_long_token(draw, word, font, max_width)
        for piece in pieces:
            if not current:
                current = piece
                continue
            trial = current + " " + piece
            if text_width(draw, trial, font) <= max_width:
                current = trial
            else:
                lines.append(current)
                current = piece
    if current:
        lines.append(current)
    return lines or [""]


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def relpath(path: str | Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def unique(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out

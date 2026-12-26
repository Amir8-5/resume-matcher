"""Resume file → text lines → sections and bullets. Pure functions, no I/O.

Text comes from pypdf (plain extraction: layout mode drops spaces around bold runs)
or python-docx. Section headers are short lines naming a known section; bullets are
lines that start with a bullet character, joined with their wrapped continuation
lines. Lines between bullets (company, title, dates) label the entry the next bullets
belong to. The name/contact block before the first header is dropped.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

from core.resume_files import MAX_PAGES, FileType, docx_fits, pdf_page_count
from core.resumes import MAX_BULLET_CHARS, MAX_BULLETS, SectionKind

# DOCX has no fixed pages; about three dense pages of text.
MAX_TEXT_CHARS = 15_000
MIN_WORDS = 2


# PDF fonts can map glyphs to NUL or to half a surrogate pair, which can't be sent as UTF-8.
_UNPRINTABLE = re.compile("[\x00\ud800-\udfff]")


class ResumeError(Exception):
    """A resume we refuse or can't read; `code` goes into the API's error shape."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ParsedBullet:
    section: SectionKind
    text: str
    entry: str | None = None


def extract_lines(data: bytes, file_type: FileType) -> list[str]:
    lines = _pdf_lines(data) if file_type == "pdf" else _docx_lines(data)
    lines = [_UNPRINTABLE.sub("", line) for line in lines]
    if sum(len(line) for line in lines) > MAX_TEXT_CHARS:
        raise ResumeError("too_long", "The resume is too long; keep it to about 3 pages.")
    if not any(line.strip() for line in lines):
        raise ResumeError(
            "no_text", "No text found. Scanned resumes (images) aren't supported yet."
        )
    return lines


def _pdf_lines(data: bytes) -> list[str]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    # Counted before pypdf builds the pages, which is unbounded work.
    count = pdf_page_count(data)
    if count is None:
        raise ResumeError("unreadable", "This PDF can't be read.")
    if count > MAX_PAGES:
        raise ResumeError("too_many_pages", f"Resumes can be at most {MAX_PAGES} pages.")
    try:
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except (PyPdfError, ValueError) as exc:
        raise ResumeError("unreadable", "This PDF can't be read.") from exc
    return text.splitlines()


def _docx_lines(data: bytes) -> list[str]:
    import docx
    from docx.opc.exceptions import PackageNotFoundError
    from docx.table import Table, _Cell

    if not docx_fits(data):
        raise ResumeError("unreadable", "This Word file is too large once unpacked.")
    try:
        document = docx.Document(io.BytesIO(data))
    except (PackageNotFoundError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        raise ResumeError("unreadable", "This Word file can't be read.") from exc

    lines: list[str] = []

    def add(paragraph) -> None:
        text = paragraph.text.strip()
        if not text:
            return
        style = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
        numbered = paragraph._p.pPr is not None and paragraph._p.pPr.numPr is not None
        if ("list" in style or numbered) and not _BULLET.match(text):
            text = f"• {text}"
        lines.extend(text.splitlines())

    # In document order: template resumes often put a section's heading in a paragraph and
    # its content in the table below it.
    for block in document.iter_inner_content():
        if not isinstance(block, Table):
            add(block)
            continue
        for row in block.rows:
            # Not row.cells: it repeats a merged cell once per column it spans, which
            # duplicates its bullets, and a file can claim a span of millions.
            for tc in row._tr.tc_lst:
                for paragraph in _Cell(tc, block).paragraphs:
                    add(paragraph)
    return lines


_HEADERS: dict[str, SectionKind] = {}
for _kind, _names in {
    "experience": [
        "experience",
        "work experience",
        "professional experience",
        "relevant experience",
        "employment",
        "employment history",
        "work history",
        "internships",
        "internship experience",
        "industry experience",
        "technical experience",
    ],
    "projects": [
        "projects",
        "personal projects",
        "technical projects",
        "academic projects",
        "selected projects",
        "side projects",
        "project experience",
        "software projects",
    ],
    "skills": [
        "skills",
        "technical skills",
        "technologies",
        "tech stack",
        "skills and interests",
        "skills & interests",
        "technical skills and interests",
        "technical skills & interests",
        "core competencies",
        "tools",
        "skills & tools",
        "skills and tools",
        "languages and tools",
    ],
    "education": [
        "education",
        "education and certifications",
        "education & certifications",
        "certifications",
        "relevant coursework",
        "coursework",
    ],
    "summary": ["summary", "profile", "about", "about me", "objective", "professional summary"],
    "other": [
        "awards",
        "honors",
        "honors and awards",
        "awards and honors",
        "activities",
        "leadership",
        "leadership and activities",
        "leadership & activities",
        "volunteer",
        "volunteering",
        "volunteer experience",
        "extracurricular",
        "extracurriculars",
        "extracurricular activities",
        "publications",
        "interests",
        "achievements",
        "certificates",
        "references",
        "hobbies",
    ],
}.items():
    for _name in _names:
        _HEADERS[_name] = _kind  # type: ignore[assignment]

_BULLET = re.compile(r"^\s*[•·▪◦●○■□➢►▸‣⁃\-–—*]\s+")
# "Languages: Python, Go" starts a new line item even when the line above ran full width.
_LABEL = re.compile(r"^[A-Z][\w&/+.\- ]{0,30}:\s")
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DATE = re.compile(
    rf"(?:{_MONTH}\s+)?(?:19|20)\d{{2}}\s*(?:[–—-]|to)\s*(?:(?:{_MONTH}\s+)?(?:19|20)\d{{2}}|present|current|now)"
    rf"|(?:expected\s+)?{_MONTH}\s+(?:19|20)\d{{2}}|\b(?:19|20)\d{{2}}\b",
    re.IGNORECASE,
)


def header_kind(line: str) -> SectionKind | None:
    """The section a header line opens, or None if the line isn't a header."""
    text = " ".join(line.split()).strip(" :.-–—|")
    if not text or len(text.split()) > 6 or _BULLET.match(line):
        return None
    key = text.lower().replace("’", "'")
    if key in _HEADERS:
        return _HEADERS[key]
    # An unknown all-caps heading ("CERTIFICATIONS & AWARDS") opens a section we don't embed.
    letters = [c for c in text if c.isalpha()]
    if (
        letters
        and all(c.isupper() for c in letters)
        and len(text.split()) <= 4
        and not any(c.isdigit() for c in text)
    ):
        return "other"
    return None


def _clean(text: str) -> str:
    text = " ".join(_BULLET.sub("", text).replace(" ", " ").split())
    if len(text) > MAX_BULLET_CHARS:
        text = text[:MAX_BULLET_CHARS].rsplit(" ", 1)[0]
    return text


def _entry_label(lines: list[str]) -> str | None:
    parts = []
    for line in lines:
        text = _DATE.sub("", line)
        text = " ".join(text.split()).strip(" |,–—-")
        if text:
            parts.append(text)
    return " · ".join(parts)[:200] or None


def _is_continuation(line: str, previous: str, longest: int) -> bool:
    """Whether a non-bullet line wraps the bullet before it."""
    stripped = line.strip()
    if not stripped:
        return False
    if stripped[0].islower() or stripped[0].isdigit() or stripped[0] in "([{&,;%+":
        return True
    if _DATE.search(stripped) or " | " in stripped or _LABEL.match(stripped):
        return False
    # A previous line that ran to the full width was probably wrapped.
    return len(previous) >= 0.85 * longest and not previous.rstrip().endswith((".", "!", "?"))


def section_blocks(lines: list[str]) -> list[tuple[SectionKind, list[str]]]:
    """The non-empty lines under each section header, in document order."""
    blocks: list[tuple[SectionKind, list[str]]] = []
    for line in (line.rstrip() for line in lines if line.strip()):
        kind = header_kind(line)
        if kind is not None:
            blocks.append((kind, []))
        elif blocks:
            blocks[-1][1].append(line)
        # Lines before the first header (name, contact) are dropped.
    return blocks


def split_sections(lines: list[str]) -> list[ParsedBullet]:
    """Bullets in document order, each with its section and entry label."""
    blocks = section_blocks(lines)
    longest = max((len(line.rstrip()) for line in lines), default=0)

    bullets: list[ParsedBullet] = []
    for kind, block in blocks:
        if kind in ("experience", "projects"):
            bullets.extend(_entry_bullets(kind, block, longest))
        else:
            bullets.extend(_line_bullets(kind, block, longest))

    out = [b for b in bullets if len(b.text.split()) >= MIN_WORDS]
    return out[:MAX_BULLETS]


def _entry_bullets(kind: SectionKind, block: list[str], longest: int) -> list[ParsedBullet]:
    has_markers = any(_BULLET.match(line) for line in block)
    bullets: list[ParsedBullet] = []
    heading: list[str] = []
    entry: str | None = None
    current: list[str] | None = None

    def flush() -> None:
        nonlocal current
        if current:
            bullets.append(ParsedBullet(kind, _clean(" ".join(current)), entry))
        current = None

    for line in block:
        if _BULLET.match(line):
            flush()
            if heading:
                entry, heading = _entry_label(heading), []
            current = [line]
        elif current is not None and _is_continuation(line, current[-1], longest):
            current.append(line)
        elif not has_markers and len(line.split()) >= 8 and not _DATE.search(line):
            # Bullet-less resumes: long sentences are the bullets.
            flush()
            if heading:
                entry, heading = _entry_label(heading), []
            current = [line]
        else:
            flush()
            heading.append(line)
    flush()
    return bullets


def _line_bullets(kind: SectionKind, block: list[str], longest: int) -> list[ParsedBullet]:
    """Skills, education, summary, other: one bullet per line, wrapped lines joined."""
    bullets: list[ParsedBullet] = []
    current: list[str] = []
    for line in block:
        if current and not _BULLET.match(line) and _is_continuation(line, current[-1], longest):
            current.append(line)
            continue
        if current:
            bullets.append(ParsedBullet(kind, _clean(" ".join(current))))
        current = [line]
    if current:
        bullets.append(ParsedBullet(kind, _clean(" ".join(current))))
    return bullets

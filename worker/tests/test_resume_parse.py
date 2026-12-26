"""Parser tests. Files are generated here (fpdf2, python-docx): no resumes are committed."""

import io
import zipfile

import docx
import pytest
from fpdf import FPDF

from core.resume_files import MAX_DOCX_UNPACKED_BYTES, detect_type, docx_fits, pdf_page_count
from worker.resumes.parse import (
    ParsedBullet,
    ResumeError,
    extract_lines,
    header_kind,
    split_sections,
)

# Lines as pypdf returns them for a one-column resume (see the step 3 survey).
RESUME_LINES = """Sam Lee
Toronto, ON | 555-0100 | sam@example.com | github.com/sam
Education
University of Toronto Expected May 2028
BSc Computer Science GPA: 3.7 / 4.0
• Relevant Coursework: Data Structures, Databases, Operating Systems
Experience
Acme Corp Sep 2026 – Dec 2026
Software Developer Intern Toronto, ON
• Built a billing service in Go that processed 2M invoices a month with exponential backoff
retries and idempotency keys
• Cut p95 latency by 40% by adding Redis caching
Beta Labs May 2025 – Aug 2025
Data Analyst Remote
• Automated weekly reports with Python and SQL
Projects
Resume Matcher | FastAPI, PostgreSQL, Next.js Dec 2026 – Present
• Ingested 6,000 job postings into pgvector
TECHNICAL SKILLS
Languages: Python, Go, TypeScript, SQL, Java, C, HTML/CSS, Bash, Kotlin, Rust, Scala, R, Lua
Frameworks: React, FastAPI
AWARDS
Dean's List 2025""".splitlines()


def by_section(bullets: list[ParsedBullet], section: str) -> list[str]:
    return [b.text for b in bullets if b.section == section]


def make_pdf(lines: list[str], pages: int = 1) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=10)
    for _ in range(pages):
        pdf.add_page()
        for line in lines:
            pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def make_docx(build) -> bytes:
    document = docx.Document()
    build(document)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        ("Experience", "experience"),
        ("WORK EXPERIENCE", "experience"),
        ("Technical Skills:", "skills"),
        ("Personal Projects", "projects"),
        ("Education", "education"),
        ("CERTIFICATIONS & AWARDS", "other"),
        ("Leadership & Activities", "other"),
        ("Acme Corp Sep 2026 – Dec 2026", None),
        ("• Experience with Go", None),
        ("Built a billing service in Go", None),
    ],
)
def test_header_kind(line, kind):
    assert header_kind(line) == kind


def test_split_sections_on_a_one_column_resume():
    bullets = split_sections(RESUME_LINES)

    assert by_section(bullets, "experience") == [
        "Built a billing service in Go that processed 2M invoices a month with exponential "
        "backoff retries and idempotency keys",
        "Cut p95 latency by 40% by adding Redis caching",
        "Automated weekly reports with Python and SQL",
    ]
    assert [b.entry for b in bullets if b.section == "experience"] == [
        "Acme Corp · Software Developer Intern Toronto, ON",
        "Acme Corp · Software Developer Intern Toronto, ON",
        "Beta Labs · Data Analyst Remote",
    ]
    assert by_section(bullets, "projects") == ["Ingested 6,000 job postings into pgvector"]
    assert bullets[[b.section for b in bullets].index("projects")].entry == (
        "Resume Matcher | FastAPI, PostgreSQL, Next.js"
    )
    assert by_section(bullets, "skills") == [
        "Languages: Python, Go, TypeScript, SQL, Java, C, HTML/CSS, Bash, Kotlin, Rust, "
        "Scala, R, Lua",
        "Frameworks: React, FastAPI",
    ]
    assert by_section(bullets, "other") == ["Dean's List 2025"]
    # Name and contact line come before the first header and are dropped.
    assert not any("example.com" in b.text for b in bullets)


def test_bulletless_experience_uses_long_sentences():
    lines = [
        "Experience",
        "Acme Corp 2024 – 2025",
        "Designed and shipped the payments reconciliation service used by finance teams",
        "Beta Labs 2023 – 2024",
        "Wrote the onboarding guide for new analysts and ran weekly SQL training",
    ]

    bullets = [b for b in split_sections(lines) if b.section == "experience"]

    assert [(b.entry, b.text) for b in bullets] == [
        (
            "Acme Corp",
            "Designed and shipped the payments reconciliation service used by finance teams",
        ),
        ("Beta Labs", "Wrote the onboarding guide for new analysts and ran weekly SQL training"),
    ]


def test_detect_type_by_magic_bytes():
    assert detect_type(make_pdf(["Hi"])) == "pdf"
    assert detect_type(make_docx(lambda d: d.add_paragraph("Hi"))) == "docx"
    assert detect_type(b"PK\x03\x04not a zip") is None
    assert detect_type(b"plain text") is None
    assert pdf_page_count(b"%PDF-1.7 garbage") is None


def test_pdf_round_trip():
    lines = ["Experience", "Acme Corp 2024 - 2025", "- Built a billing service in Go"]
    data = make_pdf(lines)

    assert pdf_page_count(data) == 1
    bullets = split_sections(extract_lines(data, "pdf"))
    assert by_section(bullets, "experience") == ["Built a billing service in Go"]


def test_pdf_page_limit():
    with pytest.raises(ResumeError) as err:
        extract_lines(make_pdf(["Experience"], pages=4), "pdf")
    assert err.value.code == "too_many_pages"


def test_unreadable_and_empty_files():
    with pytest.raises(ResumeError) as err:
        extract_lines(b"%PDF-1.7 garbage", "pdf")
    assert err.value.code == "unreadable"

    with pytest.raises(ResumeError) as err:
        extract_lines(make_pdf([""]), "pdf")
    assert err.value.code == "no_text"


def test_docx_list_paragraphs_become_bullets():
    def build(d):
        d.add_paragraph("Sam Lee")
        d.add_heading("Experience", level=1)
        d.add_paragraph("Acme Corp 2024 – 2025")
        d.add_paragraph("Built a billing service in Go", style="List Bullet")
        d.add_paragraph("Cut latency by 40% with Redis", style="List Bullet")
        d.add_heading("Skills", level=1)
        table = d.add_table(rows=1, cols=1)
        table.cell(0, 0).text = "Languages: Python, Go"

    bullets = split_sections(extract_lines(make_docx(build), "docx"))

    assert by_section(bullets, "experience") == [
        "Built a billing service in Go",
        "Cut latency by 40% with Redis",
    ]
    assert by_section(bullets, "skills") == ["Languages: Python, Go"]


def with_document_xml(edit) -> bytes:
    """A .docx whose word/document.xml went through `edit`."""
    source = zipfile.ZipFile(io.BytesIO(make_docx(lambda d: d.add_paragraph("Experience"))))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            data = source.read(name)
            target.writestr(name, edit(data) if name == "word/document.xml" else data)
    return out.getvalue()


def test_a_zip_bomb_is_refused_without_unpacking_it():
    padding = b" " * (MAX_DOCX_UNPACKED_BYTES + 1)
    bomb = with_document_xml(lambda xml: xml.replace(b"<w:body>", b"<w:body>" + padding))
    assert len(bomb) < 100_000  # small enough to upload

    assert not docx_fits(bomb)
    with pytest.raises(ResumeError) as err:
        extract_lines(bomb, "docx")
    assert err.value.code == "unreadable"

    assert docx_fits(make_docx(lambda d: d.add_paragraph("Experience")))


def test_a_merged_table_cell_is_read_once():
    def build(d):
        d.add_heading("Experience", level=1)
        table = d.add_table(rows=1, cols=3)
        cell = table.cell(0, 0).merge(table.cell(0, 2))
        cell.text = "Built a billing service in Go"
        cell.paragraphs[0].style = "List Bullet"

    assert extract_lines(make_docx(build), "docx") == [
        "Experience",
        "• Built a billing service in Go",
    ]


def test_a_huge_cell_span_costs_nothing():
    cell = (
        b'<w:tbl><w:tblPr/><w:tblGrid/><w:tr><w:tc><w:tcPr><w:gridSpan w:val="2000000000"/>'
        b"</w:tcPr><w:p><w:r><w:t>Go</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    )
    data = with_document_xml(lambda xml: xml.replace(b"<w:body>", b"<w:body>" + cell))
    assert extract_lines(data, "docx") == ["Go", "Experience"]


def test_docx_tables_stay_under_the_heading_above_them():
    def build(d):
        for heading, text in (("Experience", "Built APIs in Go"), ("Skills", "Languages: Go")):
            d.add_heading(heading, level=1)
            table = d.add_table(rows=1, cols=1)
            table.cell(0, 0).text = text
            table.cell(0, 0).paragraphs[0].style = "List Bullet"

    bullets = split_sections(extract_lines(make_docx(build), "docx"))

    assert [(b.section, b.text) for b in bullets] == [
        ("experience", "Built APIs in Go"),
        ("skills", "Languages: Go"),
    ]


def test_characters_that_cannot_be_sent_are_dropped(monkeypatch):
    lines = ["Experience", "Built \ud835 a \x00parser", "Zoë — naïve 日本 🚀"]
    monkeypatch.setattr("worker.resumes.parse._pdf_lines", lambda data: lines)

    assert extract_lines(b"%PDF-", "pdf") == [
        "Experience",
        "Built  a parser",
        "Zoë — naïve 日本 🚀",
    ]


def test_text_length_cap():
    long = make_docx(lambda d: [d.add_paragraph("word " * 400) for _ in range(10)])
    with pytest.raises(ResumeError) as err:
        extract_lines(long, "docx")
    assert err.value.code == "too_long"

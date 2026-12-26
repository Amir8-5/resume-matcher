"""Upload checks must stay cheap however a file was crafted."""

import time

import pytest
from fpdf import FPDF

from core.resume_files import MAX_PAGES, pdf_page_count


def raw_pdf(*objects: bytes) -> bytes:
    """A PDF with exactly these objects, numbered from 1; object 1 is the catalog."""
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%b\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    trailer = b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF"
    return out + trailer % (len(objects) + 1, xref)


def doubling_pdf(levels: int) -> bytes:
    """Each page tree node lists the next one twice: 2**levels pages in about 1 KB."""
    nodes = [b"<</Type/Pages/Kids[%d 0 R %d 0 R]>>" % (n, n) for n in range(3, 3 + levels)]
    return raw_pdf(b"<</Type/Catalog/Pages 2 0 R>>", *nodes, b"<</Type/Page>>")


def blank_pdf(pages: int, **encryption: str) -> bytes:
    pdf = FPDF()
    if encryption:
        pdf.set_encryption(**encryption)
    for _ in range(pages):
        pdf.add_page()
    return bytes(pdf.output())


@pytest.mark.parametrize("pages", [1, MAX_PAGES])
def test_counts_pages(pages):
    assert pdf_page_count(blank_pdf(pages)) == pages


def test_stops_counting_just_past_the_limit():
    assert pdf_page_count(blank_pdf(30)) == MAX_PAGES + 1


def test_a_page_tree_that_doubles_is_cheap():
    data = doubling_pdf(40)
    assert len(data) < 5_000
    started = time.perf_counter()
    assert pdf_page_count(data) == MAX_PAGES + 1
    assert time.perf_counter() - started < 2


def test_a_pdf_locked_only_against_editing_is_counted():
    assert pdf_page_count(blank_pdf(2, owner_password="secret")) == 2


@pytest.mark.parametrize(
    "data",
    [
        b"%PDF-1.4",
        raw_pdf(b"5"),
        raw_pdf(b"<</Type/Catalog>>"),
        raw_pdf(b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids 5>>"),
        raw_pdf(b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[2 0 R]>>"),  # a loop
        blank_pdf(1, owner_password="a", user_password="b"),
    ],
)
def test_broken_and_locked_pdfs_are_unreadable_not_errors(data):
    assert pdf_page_count(data) is None

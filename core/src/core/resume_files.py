"""Checks on an uploaded resume file, shared by the api (before queueing) and the worker.

Uploads are untrusted: a few KB can unpack to gigabytes or claim millions of pages, so
every check here does a bounded amount of work.
"""

import io
import zipfile
from typing import Any, Literal

FileType = Literal["pdf", "docx"]

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_PAGES = 3
# A .docx is a zip. Real resumes unpack to well under 1 MB plus their (already
# compressed) images; a zip bomb turns 2 MB into 2 GB.
MAX_DOCX_UNPACKED_BYTES = 10 * 1024 * 1024
# Page tree nodes to visit before giving up on a PDF.
MAX_PAGE_NODES = 200


def detect_type(data: bytes) -> FileType | None:
    """By magic bytes, not by name or MIME type."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except (zipfile.BadZipFile, NotImplementedError, ValueError):
            return None
    return None


def docx_fits(data: bytes) -> bool:
    """Whether a .docx stays small once unpacked, judged without unpacking it.

    The sizes are the ones the zip declares. A zip can lie about them, but zipfile never
    reads more than the declared size, so a lie only makes the file unreadable.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return sum(info.file_size for info in zf.infolist()) <= MAX_DOCX_UNPACKED_BYTES
    except (zipfile.BadZipFile, NotImplementedError, ValueError):
        return False


def pdf_page_count(data: bytes, limit: int = MAX_PAGES) -> int | None:
    """Pages in a PDF, or None if pypdf can't read it. Stops counting at limit + 1.

    pypdf's own len(reader.pages) builds every page first, and a page tree whose nodes
    list the same child twice doubles with each level: 1 KB can ask for 100,000 pages.
    """
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            reader.decrypt("")  # many PDFs are locked against editing but open without a password
        return _count_pages(reader.root_object["/Pages"], limit)
    except Exception:  # a broken file can fail anywhere inside pypdf, with any error
        return None


def _count_pages(root: Any, limit: int) -> int | None:
    pages = 0
    stack = [root]
    for _ in range(MAX_PAGE_NODES):
        if not stack or pages > limit:
            return pages
        node = stack.pop().get_object()
        if not hasattr(node, "get"):
            continue
        kids = node.get("/Kids")
        if kids is None:
            pages += 1
        else:
            # A node with more children than nodes we would visit is already too much.
            stack.extend(kids.get_object()[: MAX_PAGE_NODES + 1])
    return None

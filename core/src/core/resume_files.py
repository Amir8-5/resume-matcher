"""Checks on an uploaded resume file, shared by the api (before queueing) and the worker."""

import io
import zipfile
from typing import Literal

FileType = Literal["pdf", "docx"]

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_PAGES = 3


def detect_type(data: bytes) -> FileType | None:
    """By magic bytes, not by name or MIME type."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return None
    return None


def pdf_page_count(data: bytes) -> int | None:
    """Pages in a PDF, or None if pypdf can't read it."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        return len(PdfReader(io.BytesIO(data)).pages)
    except (PdfReadError, ValueError, KeyError):
        return None

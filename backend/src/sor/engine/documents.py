"""Turning an uploaded file into text."""

from __future__ import annotations

import io
import zipfile
from xml.etree import ElementTree

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
# Every agent reads every document in full, so this has to leave room in the
# model's context window. It is about 130k tokens; current models take 1M.
MAX_PROJECT_CHARS = 400_000

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocumentError(Exception):
    """The file can't be used. The message is shown to the researcher."""


def extract_text(filename: str, raw: bytes) -> str:
    try:
        if raw.startswith(b"%PDF"):
            text = _pdf(raw)
        elif filename.lower().endswith(".docx"):
            text = _docx(raw)
        else:
            text = _plain(raw)
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("This file couldn't be read. It may be damaged or locked.") from exc
    if not text.strip():
        raise DocumentError("No text found in this file. If it's a scan, it needs OCR first.")
    return text


def _plain(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if b"\x00" in raw:
        raise DocumentError("This file type isn't supported. Use PDF, Word (.docx), text or CSV.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _pdf(raw: bytes) -> str:
    import pdfplumber

    pages = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
            page.close()  # drop the page's parsed objects; the server has 512 MB
    return "\n\n".join(p for p in pages if p)


def _docx(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.getinfo("word/document.xml").file_size > 2 * MAX_UPLOAD_BYTES:
            raise DocumentError("This document is too large.")
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    pieces = {f"{_W}tab": "\t", f"{_W}br": "\n"}
    return "\n".join(
        "".join(n.text or "" if n.tag == f"{_W}t" else pieces.get(n.tag, "") for n in p.iter())
        for p in root.iter(f"{_W}p")
    )

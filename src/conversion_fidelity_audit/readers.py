"""Read a trusted document from disk using its file extension."""
from __future__ import annotations

from pathlib import Path
import zipfile
import zlib

from .markup import read_html, read_markdown
from .model import AuditError, Document, MAX_FILE, MAX_TEXT
from .office import Archive, read_docx, read_epub


def _pdf(path: Path) -> Document:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise AuditError("PDF requires the optional pdf extra. Install with pip install '.[pdf]'.") from None
    doc = Document("pdf")
    try:
        with path.open("rb") as stream:
            pdf = PdfReader(stream, strict=False)
            if pdf.is_encrypted:
                raise AuditError("Encrypted PDF is unsupported.")
            if len(pdf.pages) > 1500:
                raise AuditError("PDF exceeds 1,500 pages.")
            blanks = 0
            for i, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                if not text.strip():
                    blanks += 1
                doc.add(f"page {i}", text)
            if blanks:
                doc.warn(f"PDF has {blanks} page(s) without extractable text.")
    except AuditError:
        raise
    except Exception as error:
        # Normalize errors from the optional third-party reader at this boundary.
        raise AuditError(f"PDF extraction failed ({type(error).__name__}).") from None
    doc.warn("PDF compares the text layer only. Reading order and line breaks may differ. No OCR.")
    return doc


def inspect(path: str | Path, *, ignore_title_page: bool = False) -> Document:
    """Extract local content. No input is written or rendered."""
    p = Path(path)
    ext = p.suffix.lower()
    try:
        if not p.is_file():
            raise AuditError("Expected a readable regular file.")
        size = p.stat().st_size
        if size > MAX_FILE:
            raise AuditError("File exceeds 100 MiB.")
        if ext == ".pdf":
            return _pdf(p)
        if ext in {".docx", ".epub"}:
            with zipfile.ZipFile(p) as archive:
                parts = Archive(archive)
                if ext == ".docx":
                    return read_docx(parts)
                return read_epub(parts, ignore_title_page)
        if ext not in {".txt", ".md", ".markdown", ".html", ".htm"}:
            raise AuditError("Expected DOCX, EPUB, TXT, MD, HTML or an optional PDF.")
        if size > MAX_TEXT:
            raise AuditError("Text input exceeds 8 MB.")
        text = p.read_text(encoding="utf-8-sig")
        if "\0" in text:
            raise AuditError("Use UTF-8 text without null characters.")
        if ext in {".md", ".markdown"}:
            return read_markdown(text)
        if ext in {".html", ".htm"}:
            return read_html(text)
        doc = Document("txt")
        for i, line in enumerate(text.splitlines(), 1):
            doc.add(f"line {i}", line)
        doc.warn("Plain text has no structural inventory.")
        return doc
    except AuditError:
        raise
    except UnicodeError:
        raise AuditError("Use a supported UTF-8 document.") from None
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError, LookupError,
            zlib.error, OverflowError, AssertionError, EOFError) as error:
        raise AuditError(f"Could not read document ({type(error).__name__}).") from None

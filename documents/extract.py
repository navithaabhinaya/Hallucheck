"""
Turns an uploaded PDF, DOCX, TXT or MD file, or pasted text, into plain text,
page by page.

The file's bytes stay in memory and are never written to disk by HalluCheck.
"""

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import List, Optional

import config

EXTENSIONS = (".pdf", ".docx", ".txt", ".md")
MAX_PAGES = 500


class DocumentError(ValueError):
    """The document cannot be used; the message is shown to the user."""


@dataclass
class Document:
    name: str
    pages: List[str] = field(default_factory=list)  # TXT, MD and DOCX have one "page"
    paged: bool = False                              # True if page numbers mean something
    by_line: bool = False                            # True if evidence is found by line number

    @property
    def text(self) -> str:
        return "\n".join(self.pages)


def extract(name: str, content: bytes) -> Document:
    extension = PurePath(name).suffix.lower()
    if extension not in EXTENSIONS:
        raise DocumentError(f"Unsupported file type '{extension or name}'. Use PDF, DOCX, TXT or MD.")
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise DocumentError(f"The file is larger than {config.MAX_UPLOAD_BYTES // 2**20} MB.")

    reader = {".pdf": _pdf, ".docx": _docx}.get(extension, _text)
    document = Document(PurePath(name).name, reader(content), paged=extension == ".pdf")
    if not document.text.strip():
        raise DocumentError(
            "No text found in the PDF. It is probably a scan: run it through OCR first."
            if extension == ".pdf" else "The document is empty."
        )
    return document


def pasted(content: bytes) -> Optional[Document]:
    """Pasted source text, with the same size limit as a file. Blank means no source."""
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise DocumentError(f"The pasted source is larger than {config.MAX_UPLOAD_BYTES // 2**20} MB.")
    document = Document("Pasted text", _text(content), by_line=True)
    return document if document.text.strip() else None


def _pdf(content: bytes) -> List[str]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError("The PDF is password protected.")
        if len(reader.pages) > MAX_PAGES:
            raise DocumentError(f"The PDF has more than {MAX_PAGES} pages.")
        return [page.extract_text() or "" for page in reader.pages]
    except DocumentError:
        raise
    except Exception as e:  # pypdf raises many types on damaged files
        raise DocumentError(f"The PDF could not be read: {e}") from e


def _docx(content: bytes) -> List[str]:
    from docx import Document as WordDocument
    from docx.table import Table

    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(f.file_size for f in archive.infolist()) > 20 * config.MAX_UPLOAD_BYTES:
                raise DocumentError("The DOCX file expands to too much data.")
        lines = []
        for block in WordDocument(io.BytesIO(content)).iter_inner_content():
            if isinstance(block, Table):
                lines += [" | ".join(cell.text for cell in row.cells) for row in block.rows]
            else:
                lines.append(block.text)
        return ["\n\n".join(lines)]
    except DocumentError:
        raise
    except Exception as e:
        raise DocumentError(f"The DOCX file could not be read: {e}") from e


def _text(content: bytes) -> List[str]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    if "\0" in text:
        raise DocumentError("This is not a text file.")
    return [text]

"""Transcript ingestion: .txt, .docx, .pdf from a local path, validated at the
boundary. Offline parsers only (python-docx, pypdf) — no network, ever.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

import docx
import pypdf

DOC_ID_DIGEST_CHARS = 8
SUPPORTED_EXTENSIONS = (".txt", ".docx", ".pdf")


@dataclass(frozen=True)
class Transcript:
    path: str
    doc_id: str
    text: str


def _doc_id(path: str, text: str) -> str:
    stem = os.path.splitext(os.path.basename(path))[0]
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:DOC_ID_DIGEST_CHARS]
    return f"{stem}-{digest}"


def _read_txt(path: str) -> str:
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"Transcript is not valid UTF-8: {path!r} ({e})") from e
    return text


def _read_docx(path: str) -> str:
    try:
        document = docx.Document(path)
    except Exception as e:
        raise ValueError(f"Transcript is not a valid .docx file: {path!r} ({e})") from e
    paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def _read_pdf(path: str) -> str:
    try:
        reader = pypdf.PdfReader(path)
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as e:
        raise ValueError(f"Transcript is not a valid .pdf file: {path!r} ({e})") from e
    return "\n".join(p for p in pages if p.strip())


_READERS = {
    ".txt": _read_txt,
    ".docx": _read_docx,
    ".pdf": _read_pdf,
}


def load_transcript(path: str) -> Transcript:
    """Read a local transcript (.txt, .docx, .pdf), or raise with a clear reason."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Transcript not found: {path!r}")

    ext = os.path.splitext(path)[1].lower()
    reader = _READERS.get(ext)
    if reader is None:
        supported = ", ".join(SUPPORTED_EXTENSIONS)
        raise ValueError(
            f"Unsupported transcript format {ext!r} (supported: {supported}): {path!r}"
        )

    text = reader(path)

    if not text.strip():
        raise ValueError(f"Transcript is empty: {path!r}")

    return Transcript(path=path, doc_id=_doc_id(path, text), text=text)

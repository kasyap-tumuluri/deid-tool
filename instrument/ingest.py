"""Transcript ingestion: plain .txt from a local path, validated at the boundary.

Nothing else yet — no .docx, no PDF (charter: those are downstream of the
DECISION GATE measurement).
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

DOC_ID_DIGEST_CHARS = 8


@dataclass(frozen=True)
class Transcript:
    path: str
    doc_id: str
    text: str


def _doc_id(path: str, text: str) -> str:
    stem = os.path.splitext(os.path.basename(path))[0]
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:DOC_ID_DIGEST_CHARS]
    return f"{stem}-{digest}"


def load_transcript(path: str) -> Transcript:
    """Read a local plain-text transcript, or raise with a clear reason."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Transcript not found: {path!r}")
    if os.path.splitext(path)[1].lower() != ".txt":
        raise ValueError(f"Only plain .txt transcripts are supported (got {path!r})")

    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"Transcript is not valid UTF-8: {path!r} ({e})") from e

    if not text.strip():
        raise ValueError(f"Transcript is empty: {path!r}")

    return Transcript(path=path, doc_id=_doc_id(path, text), text=text)

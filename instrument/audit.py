"""Append-only, tamper-evident IRB audit trail (local JSONL).

An IRB reviewer needs a defensible record that a transcript was detected,
reviewed, and redacted — by what process and with what outcome — that they can
trust has not been edited after the fact. This module provides that:

- **Append-only.** Each event is one JSON line appended to ``audit_trail.jsonl``;
  earlier lines are never rewritten.
- **Tamper-evident.** Each entry carries ``prev`` — the SHA-256 of the previous
  entry's canonical JSON — forming a hash chain. Editing, reordering, or deleting
  any line breaks the chain, which ``verify_trail`` detects.
- **Text-free (ABSOLUTE RULE).** An entry records the document *fingerprint*
  (``text_sha256``), the event, and caller-supplied ``details`` (counts, artifact
  hashes, paths). Callers must never put transcript text or span text in
  ``details`` — the trail proves *what happened* without echoing the content.

No network, no detector — local file I/O only.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Optional

AUDIT_FILENAME = "audit_trail.jsonl"
GENESIS = "0" * 64  # prev of the first entry — no predecessor


def _audit_path(output_dir: str) -> str:
    return os.path.join(output_dir, AUDIT_FILENAME)


def _canonical(entry: dict) -> bytes:
    """Deterministic bytes for an entry, so its hash is reproducible anywhere."""
    return json.dumps(entry, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _entry_hash(entry: dict) -> str:
    return hashlib.sha256(_canonical(entry)).hexdigest()


def read_trail(output_dir: str) -> list:
    """All audit entries in write order; [] if the trail does not exist yet.

    A line that is not valid JSON raises ValueError naming it. That is a real
    condition, not a crash: the trail is append-only, so a malformed line means
    the file was edited or truncated after the fact — which ``verify_trail``
    reports as a broken chain.
    """
    path = _audit_path(output_dir)
    if not os.path.isfile(path):
        return []
    entries = []
    with open(path, encoding="utf-8") as f:
        for position, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(
                    f"audit trail line {position} is not valid JSON ({e}) — "
                    "the file has been edited or truncated"
                ) from e
    return entries


def append_event(
    *,
    output_dir: str,
    event: str,
    doc_id: str,
    text_sha256: str,
    details: dict,
    timestamp: Optional[str] = None,
) -> dict:
    """Append one event to the trail and return the written entry.

    ``details`` must contain counts / hashes / paths only — never transcript text
    (ABSOLUTE RULE). ``timestamp`` defaults to now (UTC, ISO 8601); it is injectable
    so the record is deterministic in tests.
    """
    existing = read_trail(output_dir)
    prev = GENESIS if not existing else _entry_hash(existing[-1])
    entry = {
        "seq": len(existing),
        "ts": timestamp or datetime.now(timezone.utc).isoformat(),
        "event": event,
        "doc_id": doc_id,
        "text_sha256": text_sha256,
        "details": details,
        "prev": prev,
    }

    os.makedirs(output_dir, exist_ok=True)
    with open(_audit_path(output_dir), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def verify_trail(output_dir: str) -> tuple:
    """Check the hash chain end to end. Returns ``(ok, reason)``.

    An intact (or empty) trail returns ``(True, "")``; any edited, reordered,
    deleted, or malformed line yields ``(False, <where>)``. This never raises —
    detecting tampering IS its job, so a corrupt line is a verdict, not an error.
    """
    try:
        entries = read_trail(output_dir)
    except ValueError as e:
        return False, str(e)
    prev = GENESIS
    for position, entry in enumerate(entries):
        if entry.get("seq") != position:
            return False, f"entry at line {position} has seq {entry.get('seq')} (expected {position})"
        if entry.get("prev") != prev:
            return False, f"entry {position} prev does not match the previous entry's hash (chain broken)"
        prev = _entry_hash(entry)
    return True, ""

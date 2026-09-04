"""Import shim for the pinned v2.1 pipeline.

This is the ONLY adaptation layer between the deid-tool repo and the pinned
pipeline. It puts the pinned submodule's ``src/`` directory on ``sys.path``
so the unchanged detectors and scorer import flat — exactly the way the
pipeline's own stage runners import them (``from detectors import detect``).

Integrity rules:
  * No pipeline code is imported by copy. Everything comes from
    ``vendor/pipeline`` (git submodule). Pinned at commit
    a491e45d849ecd40758b06b0ee5a7f7e29a9fe4b — the pre-registered Safe Harbor
    ORG/QUASI/DATE cut, one commit past tag ``v2.1`` (3cb56cf). See
    docs/CUT_PREREGISTRATION.md.
  * This file lives in the deid-tool repo only. NOTHING here edits, wraps,
    or re-implements pipeline logic — it just fixes up the import path and
    re-exports the pinned symbols unchanged.
  * If making an import work ever seems to require a change inside
    ``vendor/pipeline``, STOP: pipeline changes happen in the pipeline repo
    and arrive here only as a new reviewed pin.
"""
from __future__ import annotations

import os
import sys

# Absolute path to the pinned pipeline's source, inside the submodule.
PIPELINE_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "pipeline")
PIPELINE_SRC = os.path.join(PIPELINE_ROOT, "src")

if not os.path.isdir(PIPELINE_SRC):
    raise RuntimeError(
        f"Pinned pipeline source not found at {PIPELINE_SRC!r}. "
        "Run: git submodule update --init --recursive"
    )

# Prepend so the pinned flat modules (detectors, scoring, ...) resolve first.
if PIPELINE_SRC not in sys.path:
    sys.path.insert(0, PIPELINE_SRC)

# Re-export the pinned symbols the tool is allowed to use.
#   * `detect`          — the DIRECT detector (spaCy + regex)
#   * `detect_indirect` — the frozen regex/spaCy indirect rules
#   * `detect_llm`      — the local-LLM indirect detector (localhost Ollama;
#                         no text leaves the machine)
from chunking import (  # noqa: E402  (pinned; import after path insert)
    CHUNK_BUDGET_CHARS,
    CHUNK_OVERLAP_CHARS,
    chunk,
)
from detectors import Span, detect  # noqa: E402  (pinned)
from indirect_detectors import detect_indirect  # noqa: E402  (pinned)
from llm_detector import detect_llm  # noqa: E402  (pinned)
from quasi_filter import filter_quasi  # noqa: E402  (pinned; Safe Harbor QUASI keep-filter)
from scoring import (  # noqa: E402
    FalsePositive,
    Miss,
    Result,
    occurrences,
    overlaps,
    score,
    score_overall,
)

__all__ = [
    "PIPELINE_ROOT",
    "PIPELINE_SRC",
    "CHUNK_BUDGET_CHARS",
    "CHUNK_OVERLAP_CHARS",
    "chunk",
    "Span",
    "detect",
    "detect_indirect",
    "detect_llm",
    "filter_quasi",
    "score",
    "score_overall",
    "occurrences",
    "overlaps",
    "Result",
    "Miss",
    "FalsePositive",
]

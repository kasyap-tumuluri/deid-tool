"""Measurement instrument for the DECISION GATE (CLAUDE.md).

Ingests a plain-text transcript, runs the pinned v2.1 pipeline through
``pipeline_shim``, presents every highlight for a KEEP/DISMISS verdict, and
writes the dismissal-rate report to a local JSON log. Local only — the
ABSOLUTE RULE applies to everything in this package.
"""

"""Tests for instrument.provenance.pipeline_pin — the vendored detector commit.

The reader is injectable so these tests need no real git checkout.
"""
from __future__ import annotations

from instrument.provenance import pipeline_pin

_SHA = "a491e45" + "0" * 33  # 40-hex, resembles a real commit


def test_returns_pin_from_runner():
    assert pipeline_pin("vendor/pipeline", runner=lambda d: _SHA) == _SHA


def test_none_when_runner_raises():
    def boom(_):
        raise RuntimeError("not a git checkout")

    assert pipeline_pin("vendor/pipeline", runner=boom) is None


def test_none_when_runner_returns_empty():
    assert pipeline_pin("vendor/pipeline", runner=lambda d: "") is None


def test_strips_whitespace():
    assert pipeline_pin("vendor/pipeline", runner=lambda d: f"  {_SHA}\n") == _SHA

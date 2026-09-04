"""Tests for the council triage ranking (scripts/council/triage.py).

Pure-function tests only — no Ollama, no network, no run artifacts. Mirrors the
dependency-free style of tests/test_detection.py's helper tests.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "council"))

from triage import score_spans, select_anchor, split_score  # noqa: E402


def _item(sid, text="x", type_="NAME", doc="d1"):
    return {"id": sid, "text": text, "types": [type_], "doc": doc}


# --- split_score -----------------------------------------------------------


def test_unanimous_verdicts_score_zero():
    assert split_score(["keep"] * 10) == 0.0
    assert split_score(["dismiss"] * 10) == 0.0


def test_evenly_split_verdicts_score_one_half():
    assert split_score(["keep"] * 5 + ["dismiss"] * 5) == 0.5


def test_split_is_symmetric_between_keep_and_dismiss_majorities():
    # A 6-4 keep split is exactly as uninformative as a 6-4 dismiss split.
    keep_heavy = ["keep"] * 6 + ["dismiss"] * 4
    dismiss_heavy = ["dismiss"] * 6 + ["keep"] * 4

    assert split_score(keep_heavy) == split_score(dismiss_heavy) == pytest.approx(0.4)


def test_empty_verdicts_score_zero_rather_than_dividing_by_zero():
    assert split_score([]) == 0.0


# --- score_spans -----------------------------------------------------------


def test_scores_sort_most_contested_first():
    items = [_item("a"), _item("b"), _item("c")]
    judges = {
        "j1": {"a": "keep", "b": "keep", "c": "keep"},
        "j2": {"a": "keep", "b": "dismiss", "c": "keep"},
    }

    scored = score_spans(items, judges)

    assert [s["id"] for s in scored] == ["b", "a", "c"]  # b is the only split span
    assert scored[0]["split"] == 0.5


def test_counts_keep_and_dismiss_per_span():
    items = [_item("a")]
    judges = {"j1": {"a": "keep"}, "j2": {"a": "dismiss"}, "j3": {"a": "dismiss"}}

    scored = score_spans(items, judges)

    assert scored[0]["keep"] == 1
    assert scored[0]["dismiss"] == 2
    assert scored[0]["n_judges"] == 3


def test_judge_missing_a_span_is_skipped_not_counted_as_a_verdict():
    items = [_item("a")]
    judges = {"j1": {"a": "keep"}, "j2": {}}  # j2 never judged 'a'

    scored = score_spans(items, judges)

    assert scored[0]["n_judges"] == 1
    assert scored[0]["split"] == 0.0


# --- select_anchor ---------------------------------------------------------


def test_anchor_samples_only_unanimous_spans():
    scored = [
        {"id": "u1", "split": 0.0}, {"id": "u2", "split": 0.0},
        {"id": "c1", "split": 0.5},
    ]

    anchor = select_anchor(scored, size=3, seed=1)

    assert {a["id"] for a in anchor} == {"u1", "u2"}  # c1 excluded, size capped


def test_anchor_is_deterministic_for_a_given_seed():
    scored = [{"id": f"u{i}", "split": 0.0} for i in range(50)]

    first = select_anchor(scored, size=10, seed=20260904)
    second = select_anchor(scored, size=10, seed=20260904)

    assert [a["id"] for a in first] == [a["id"] for a in second]


def test_anchor_is_empty_when_nothing_is_unanimous():
    scored = [{"id": "c1", "split": 0.5}, {"id": "c2", "split": 0.3}]

    assert select_anchor(scored, size=5, seed=1) == []

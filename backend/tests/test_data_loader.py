"""Tests for synthetic Eedi dataset loading and validation."""

from __future__ import annotations

from app.data_loader import load_dataset


def test_default_dataset_loads_cleanly() -> None:
    ds = load_dataset()
    assert len(ds.questions) == 120
    assert len(ds.concepts) == 28
    assert len(ds.subjects) == 16
    assert len(ds.responses) >= 3500
    assert len(ds.misconceptions) >= 38


def test_every_distractor_has_misconception_mapping() -> None:
    ds = load_dataset()
    for q in ds.questions:
        assert set(q.options.keys()) == {"A", "B", "C", "D"}
        assert q.correct_option in {"A", "B", "C", "D"}
        wrong_opts = {"A", "B", "C", "D"} - {q.correct_option}
        assert set(q.misconception_map.keys()) == wrong_opts
        for info in q.misconception_map.values():
            assert info.misconception_id
            assert info.name
            assert info.remediation
        assert q.historical_summary.get("attempts", 0) > 0

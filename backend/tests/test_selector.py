"""Unit tests for the multi-strategy adaptive question selector."""

from __future__ import annotations

from app.data_loader import load_dataset
from app.ml.bkt import BKTModel
from app.ml.irt import IRT2PLModel
from app.ml.misconceptions import MisconceptionTracker
from app.ml.selector import AdaptiveQuestionSelector


def _build_selector() -> tuple[AdaptiveQuestionSelector, MisconceptionTracker]:
    ds = load_dataset()
    irt = IRT2PLModel()
    irt.fit(ds.questions, ds.responses, epochs=5)
    bkt = BKTModel()
    tracker = MisconceptionTracker(ds)
    return AdaptiveQuestionSelector(ds, irt, bkt, tracker), tracker


def test_selector_supports_all_strategies_without_repeats() -> None:
    selector, tracker = _build_selector()
    ds = selector.dataset
    concept_ids = list(ds.concepts.keys())

    for strategy in ("hybrid", "irt", "bkt", "random"):
        answered: set[str] = set()
        mastery = {cid: 0.35 for cid in concept_ids}
        attempts = {cid: 0 for cid in concept_ids}
        beliefs = tracker.infer_student_beliefs([])
        for step in range(5):
            res = selector.select_next(
                theta=0.0,
                concept_mastery=mastery,
                concept_attempts=attempts,
                answered_ids=answered,
                beliefs=beliefs,
                strategy=strategy,
                seed=100 + step,
            )
            assert res is not None
            assert res.question.question_id not in answered
            assert res.selection_reason
            answered.add(res.question.question_id)
            attempts[res.question.concept_id] += 1


def test_hybrid_selector_probes_suspected_misconception() -> None:
    selector, tracker = _build_selector()
    ds = selector.dataset
    q1 = ds.questions_by_id["Q001"]
    wrong_opt = next(opt for opt, m in q1.misconception_map.items() if m.misconception_id == "M-FRAC-ADD-DENOM")
    beliefs = tracker.infer_student_beliefs([("Q001", wrong_opt, 0)])

    probe_q = ds.questions_by_id["Q002"]
    score, probed = tracker.probe_score(probe_q, beliefs)
    assert "M-FRAC-ADD-DENOM" in probed
    assert score > 0.7

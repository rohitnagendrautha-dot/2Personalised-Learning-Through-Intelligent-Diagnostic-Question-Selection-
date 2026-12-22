"""Comprehensive unit and integration tests for backend/ml/."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from ml.data_loader import (
    ResponseRecord,
    generate_and_cache_synthetic_dataset,
    load_dataset,
    split_responses_by_student,
)
from ml.evaluate import (
    compute_mrr,
    compute_roc_auc,
    run_full_evaluation,
)
from ml.knowledge_tracing import (
    BKTTracker,
    IRT2PLModel,
    KnowledgeTracer,
    binary_entropy,
)
from ml.misconception_detector import MisconceptionDetector
from ml.selector import ActiveDiagnosticSelector, CoverageConstraints


# ---------------------------------------------------------------------------
# 1. data_loader.py
# ---------------------------------------------------------------------------


def test_load_default_canonical_dataset() -> None:
    ds = load_dataset()
    assert ds.source == "canonical_csv"
    assert len(ds.questions) == 120
    assert len(ds.responses) >= 3500
    assert len(ds.concepts) == 28
    assert len(ds.misconceptions) >= 38
    assert set(ds.tracks) == {
        "B.Tech (Engineering)",
        "GATE CS (2024 & 2025)",
        "Intermediate (Inter 11-12)",
        "School Foundation",
    }


def test_generate_and_cache_synthetic_fallback(tmp_path: Path) -> None:
    empty_data = tmp_path / "data"
    empty_data.mkdir()
    cache_dir = empty_data / "cache"

    # First call generates and caches
    ds1 = load_dataset(data_dir=empty_data, raw_dir=empty_data / "raw", cache_dir=cache_dir, seed=7)
    assert ds1.source == "synthetic_generated"
    assert (cache_dir / "sample_eedi_mini.csv").is_file()
    assert (cache_dir / "sample_student_responses.csv").is_file()
    assert len(ds1.questions) > 0
    assert len(ds1.responses) > 100

    # Second call reads from cache
    ds2 = load_dataset(data_dir=empty_data, raw_dir=empty_data / "raw", cache_dir=cache_dir, seed=7)
    assert ds2.source == "synthetic_cache"
    assert len(ds2.questions) == len(ds1.questions)
    assert len(ds2.responses) == len(ds1.responses)


def test_load_real_eedi_csvs_when_present(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()

    with (raw_dir / "subject_metadata.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["SubjectId", "Name", "ParentId", "Level"])
        w.writerow([1, "Number", "", 0])
        w.writerow([2, "Fractions", 1, 1])

    with (raw_dir / "question_metadata_task_1_2.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["QuestionId", "SubjectId"])
        w.writerow([101, "[1, 2]"])
        w.writerow([102, "[1, 2]"])

    with (raw_dir / "train_task_1_2.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["QuestionId", "UserId", "AnswerId", "IsCorrect", "CorrectAnswer", "AnswerValue"])
        w.writerow([101, 1, 10, 1, 2, 2])
        w.writerow([101, 2, 11, 0, 2, 1])
        w.writerow([102, 1, 12, 0, 3, 4])

    ds = load_dataset(data_dir=tmp_path, raw_dir=raw_dir)
    assert ds.source == "eedi_raw"
    assert len(ds.questions) == 2
    assert len(ds.responses) == 3
    assert ds.questions_by_id["EEDI-101"].correct_option == "B"
    assert ds.questions_by_id["EEDI-101"].concept_name == "Fractions"


def test_student_stratified_split_preserves_students() -> None:
    ds = load_dataset()
    train, test = split_responses_by_student(ds.responses, test_ratio=0.2, seed=42)
    assert len(train) + len(test) == len(ds.responses)
    train_students = {r.student_id for r in train}
    test_students = {r.student_id for r in test}
    assert test_students.issubset(train_students)


# ---------------------------------------------------------------------------
# 2. knowledge_tracing.py
# ---------------------------------------------------------------------------


def test_bkt_tracker_mastery_bounds_and_monotonicity() -> None:
    bkt = BKTTracker()
    p0 = 0.40
    p_up = bkt.update(p0, is_correct=True)
    p_down = bkt.update(p0, is_correct=False)
    assert 0.0 < p_down < p_up < 1.0
    assert bkt.predict_correct(0.85) > bkt.predict_correct(0.20)
    assert abs(binary_entropy(0.5) - 1.0) < 1e-6


def test_irt_2pl_calibration_and_theta_update() -> None:
    ds = load_dataset()
    irt = IRT2PLModel()
    irt.fit(ds.questions, ds.responses, epochs=6)
    q = ds.questions[0]
    b = irt.get_item_params(q.question_id).difficulty
    assert abs(irt.predict_correct(b, q.question_id) - 0.5) < 1e-5
    assert irt.fisher_information(b, q.question_id) > irt.fisher_information(b + 2.0, q.question_id)

    t_low, se_low = irt.estimate_theta([(x.question_id, 0) for x in ds.questions[:5]])
    t_high, se_high = irt.estimate_theta([(x.question_id, 1) for x in ds.questions[:5]])
    assert t_high > t_low
    assert se_low < 1.0 and se_high < 1.0


def test_knowledge_tracer_updates_and_predicts_unanswered() -> None:
    ds = load_dataset()
    kt = KnowledgeTracer().fit(ds, epochs=5)
    state = kt.new_state()
    h0 = kt.ability_entropy(state)

    q1 = ds.questions[0]
    state_right = kt.update(state, q1.question_id, is_correct=True)
    state_wrong = kt.update(state, q1.question_id, is_correct=False)

    assert state_right.theta > state_wrong.theta
    assert state_right.concept_mastery[q1.concept_id] > state_wrong.concept_mastery[q1.concept_id]
    assert kt.ability_entropy(state_right) < h0

    preds = kt.predict_all_unanswered(state_right)
    assert q1.question_id not in preds
    assert len(preds) == len(ds.questions) - 1
    assert all(0.0 < p < 1.0 for p in preds.values())


# ---------------------------------------------------------------------------
# 3. misconception_detector.py
# ---------------------------------------------------------------------------


def test_misconception_detector_outputs_valid_probabilities() -> None:
    ds = load_dataset()
    kt = KnowledgeTracer().fit(ds, epochs=5)
    detector = MisconceptionDetector().fit(ds, knowledge_tracer=kt)
    state = kt.new_state()

    pred = detector.predict_question("Q001", student_history=[], knowledge_state=state)
    assert math.isclose(sum(pred.option_probabilities.values()), 1.0, abs_tol=1e-2)
    assert math.isclose(sum(pred.distractor_probabilities.values()), 1.0, abs_tol=1e-2)
    assert len(pred.distractor_probabilities) == 3
    assert pred.correct_option not in pred.distractor_probabilities
    assert len(pred.top_misconceptions) >= 1


def test_misconception_detector_boosts_repeated_student_error() -> None:
    ds = load_dataset()
    kt = KnowledgeTracer().fit(ds, epochs=5)
    detector = MisconceptionDetector().fit(ds, knowledge_tracer=kt)

    # On Q001 (correct=A), B maps to M-FRAC-ADD-DENOM and C maps to M-FRAC-KEEP-DENOM
    q1 = ds.questions_by_id["Q001"]
    q2 = ds.questions_by_id["Q002"]
    opt_q1 = next(o for o, m in q1.misconception_map.items() if m.misconception_id == "M-FRAC-ADD-DENOM")
    opt_q2 = next(o for o, m in q2.misconception_map.items() if m.misconception_id == "M-FRAC-ADD-DENOM")

    base_pred = detector.predict_question("Q002", student_history=[], knowledge_state=kt.new_state())
    hist = [
        ResponseRecord(
            student_id="probe-stu",
            question_id="Q001",
            selected_option=opt_q1,
            is_correct=0,
            misconception_id="M-FRAC-ADD-DENOM",
            response_time_ms=10000,
            timestamp="",
        )
    ]
    updated_pred = detector.predict_question("Q002", student_history=hist, knowledge_state=kt.new_state())
    assert updated_pred.distractor_probabilities[opt_q2] > base_pred.distractor_probabilities[opt_q2]


# ---------------------------------------------------------------------------
# 4. selector.py
# ---------------------------------------------------------------------------


def test_selector_eig_non_negative_and_informative() -> None:
    ds = load_dataset()
    kt = KnowledgeTracer().fit(ds, epochs=5)
    selector = ActiveDiagnosticSelector(ds, kt)
    state = kt.new_state()

    eigs = [selector.compute_expected_information_gain(state, q.question_id) for q in ds.questions]
    assert all(e >= 0.0 for e in eigs)
    assert max(eigs) > 0.05


def test_selector_respects_coverage_constraints_and_strategies() -> None:
    ds = load_dataset()
    kt = KnowledgeTracer().fit(ds, epochs=5)
    detector = MisconceptionDetector().fit(ds, knowledge_tracer=kt)
    selector = ActiveDiagnosticSelector(
        ds,
        kt,
        misconception_detector=detector,
        constraints=CoverageConstraints(require_unseen_subjects_first=True, max_consecutive_same_concept=2),
    )

    state = kt.new_state()
    seen_subjects: set[str] = set()
    answered: set[str] = set()

    # First N_subjects selections should cover every unique subject before repeating
    for _ in range(len(ds.subjects)):
        decision = selector.select_next(state, answered_ids=answered, strategy="active_eig")
        assert decision is not None
        assert decision.question.question_id not in answered
        assert decision.explanation
        seen_subjects.add(decision.question.subject)
        answered.add(decision.question.question_id)
        state = kt.update(state, decision.question.question_id, is_correct=True)
    assert seen_subjects == set(ds.subjects)

    # All baseline strategies should work cleanly without repeating
    for strat in ("uncertainty", "linear", "random"):
        d = selector.select_next(state, answered_ids=answered, strategy=strat, seed=99)
        assert d is not None
        assert d.question.question_id not in answered


# ---------------------------------------------------------------------------
# 5. evaluate.py
# ---------------------------------------------------------------------------


def test_metric_helpers_exact_values() -> None:
    assert compute_roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 1.0
    assert compute_roc_auc([0, 1], [0.5, 0.5]) == 0.5
    mrr = compute_mrr([["A", "B", "C"], ["B", "A", "C"]], ["A", "A"])
    assert math.isclose(mrr, (1.0 + 0.5) / 2.0, abs_tol=1e-9)


def test_full_evaluation_beats_random_baselines() -> None:
    ds = load_dataset()
    report = run_full_evaluation(ds, test_ratio=0.2, n_sim_students=24, horizon=10, seed=42)

    assert report.response_metrics["roc_auc"] > 0.68
    assert report.response_metrics["accuracy"] > 0.60
    assert report.distractor_metrics["mrr"] > report.distractor_metrics["random_baseline_mrr"]
    assert report.distractor_metrics["top1_accuracy"] > report.distractor_metrics["random_baseline_top1"]

    by_strat = {row["strategy"]: row for row in report.convergence_summary}
    assert set(by_strat.keys()) == {"active_eig", "uncertainty", "linear", "random"}
    assert by_strat["active_eig"]["avg_questions_to_convergence"] <= by_strat["random"]["avg_questions_to_convergence"]
    assert by_strat["active_eig"]["final_se"] <= by_strat["linear"]["final_se"]

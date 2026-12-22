"""Unit tests for 2PL IRT, BKT, misconception tracker, and ROC-AUC evaluator."""

from __future__ import annotations

from app.data_loader import load_dataset
from app.ml.bkt import BKTModel, binary_entropy
from app.ml.evaluator import compute_roc_auc, evaluate_irt_predictive_metrics
from app.ml.irt import IRT2PLModel
from app.ml.misconceptions import MisconceptionTracker


def test_irt_fisher_info_peaks_at_matching_difficulty() -> None:
    ds = load_dataset()
    irt = IRT2PLModel()
    irt.fit(ds.questions, ds.responses, epochs=6)
    q = ds.questions[0]
    b = irt.get_item_params(q.question_id).difficulty
    peak_info = irt.fisher_information(b, q.question_id)
    far_info = irt.fisher_information(b + 2.5, q.question_id)
    assert peak_info > far_info
    assert abs(irt.predict_proba(b, q.question_id) - 0.5) < 1e-6


def test_irt_online_map_ability_monotonicity() -> None:
    ds = load_dataset()
    irt = IRT2PLModel()
    irt.fit(ds.questions, ds.responses, epochs=5)
    qids = [q.question_id for q in ds.questions[:5]]

    theta_all_wrong, se_wrong = irt.estimate_theta([(qid, 0) for qid in qids])
    theta_all_right, se_right = irt.estimate_theta([(qid, 1) for qid in qids])

    assert theta_all_right > theta_all_wrong
    assert se_wrong < 1.0  # SE shrinks relative to prior N(0, 1)
    assert se_right < 1.0


def test_bkt_updates_and_entropy_peak() -> None:
    bkt = BKTModel()
    p0 = 0.4
    p_correct = bkt.update(p0, True)
    p_wrong = bkt.update(p0, False)
    assert 0.0 < p_wrong < p_correct < 1.0
    assert binary_entropy(0.5) > binary_entropy(0.9)
    assert abs(binary_entropy(0.5) - 1.0) < 1e-6


def test_misconception_tracker_detects_repeated_distractor() -> None:
    ds = load_dataset()
    tracker = MisconceptionTracker(ds)
    # Pick Q001 (correct A, B maps to M-FRAC-ADD-DENOM) and Q002 (correct B, A maps to M-FRAC-ADD-DENOM)
    q1 = ds.questions_by_id["Q001"]
    q2 = ds.questions_by_id["Q002"]
    wrong1 = next(opt for opt, m in q1.misconception_map.items() if m.misconception_id == "M-FRAC-ADD-DENOM")
    wrong2 = next(opt for opt, m in q2.misconception_map.items() if m.misconception_id == "M-FRAC-ADD-DENOM")

    beliefs = tracker.infer_student_beliefs([
        ("Q001", wrong1, 0),
        ("Q002", wrong2, 0),
    ])
    b = beliefs["M-FRAC-ADD-DENOM"]
    assert b.times_triggered == 2
    assert b.status == "confirmed"
    assert b.posterior_prob > 0.55


def test_predictive_metrics_above_random() -> None:
    ds = load_dataset()
    assert compute_roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 1.0
    metrics = evaluate_irt_predictive_metrics(ds)
    assert metrics["roc_auc"] > 0.68
    assert metrics["test_samples"] > 100

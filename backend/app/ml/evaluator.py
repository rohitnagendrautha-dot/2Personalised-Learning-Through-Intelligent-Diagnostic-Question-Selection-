"""Offline evaluation harness for 2PL IRT calibration and adaptive selection strategies."""

from __future__ import annotations

import math
import random
import zlib
from typing import Any

from app.data_loader import DiagnosticDataset
from app.ml.bkt import BKTModel, binary_entropy
from app.ml.irt import IRT2PLModel, sigmoid
from app.ml.misconceptions import MisconceptionTracker
from app.ml.selector import AdaptiveQuestionSelector


def compute_roc_auc(y_true: list[int], y_prob: list[float]) -> float:
    """Exact rank-based ROC-AUC (Mann-Whitney U statistic) with tie handling."""
    pairs = sorted(zip(y_prob, y_true), key=lambda x: x[0])
    n_pos = sum(y_true)
    n_neg = len(y_true) - n_pos
    if n_pos == 0 or n_neg == 0:
        return 0.5
    rank_sum = 0.0
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            if pairs[k][1] == 1:
                rank_sum += avg_rank
        i = j
    return (rank_sum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def evaluate_irt_predictive_metrics(dataset: DiagnosticDataset) -> dict[str, float]:
    """80/20 student-level holdout evaluation of 2PL IRT predictions."""
    responses = list(dataset.responses)
    if len(responses) < 50:
        return {"roc_auc": 0.5, "brier_score": 0.25, "log_loss": 0.693, "accuracy": 0.5, "test_samples": 0}

    rng = random.Random(123)
    by_student: dict[str, list] = {}
    for r in responses:
        by_student.setdefault(r.student_id, []).append(r)

    train_res = []
    test_pairs = []
    for sid, rows in by_student.items():
        shuffled = list(rows)
        rng.shuffle(shuffled)
        cut = max(1, int(len(shuffled) * 0.8))
        train_res.extend(shuffled[:cut])
        test_pairs.append((sid, shuffled[cut:]))

    model = IRT2PLModel()
    model.fit(dataset.questions, train_res, epochs=8)

    y_true: list[int] = []
    y_prob: list[float] = []
    for sid, held_out in test_pairs:
        theta = model.student_thetas.get(sid, 0.0)
        for r in held_out:
            p = max(1e-6, min(1.0 - 1e-6, model.predict_proba(theta, r.question_id)))
            y_true.append(r.is_correct)
            y_prob.append(p)

    if not y_true:
        return {"roc_auc": 0.5, "brier_score": 0.25, "log_loss": 0.693, "accuracy": 0.5, "test_samples": 0}

    n = len(y_true)
    brier = sum((p - y) ** 2 for y, p in zip(y_true, y_prob)) / n
    logloss = -sum(y * math.log(p) + (1 - y) * math.log(1 - p) for y, p in zip(y_true, y_prob)) / n
    acc = sum(int((p >= 0.5) == bool(y)) for y, p in zip(y_true, y_prob)) / n
    auc = compute_roc_auc(y_true, y_prob)

    return {
        "roc_auc": round(auc, 4),
        "brier_score": round(brier, 4),
        "log_loss": round(logloss, 4),
        "accuracy": round(acc, 4),
        "test_samples": n,
    }


def run_benchmark(
    dataset: DiagnosticDataset,
    irt_model: IRT2PLModel,
    bkt_model: BKTModel,
    misc_tracker: MisconceptionTracker,
    n_students: int = 36,
    horizon: int = 12,
    seed: int = 2026,
) -> dict[str, Any]:
    """Compare Hybrid vs IRT-Fisher vs BKT-Entropy vs Random across simulated learners."""
    rng = random.Random(seed)
    strategies = ["hybrid", "irt", "bkt", "random"]
    selector = AdaptiveQuestionSelector(dataset, irt_model, bkt_model, misc_tracker)
    concept_ids = sorted(dataset.concepts.keys())
    all_misc_ids = sorted(dataset.misconceptions.keys())

    # Generate fixed virtual learner population so all strategies face identical students
    learners = []
    for i in range(n_students):
        true_theta = max(-2.2, min(2.2, rng.gauss(0.0, 1.0)))
        true_misc = set(rng.sample(all_misc_ids, k=2))
        learners.append((f"sim-{i}", true_theta, true_misc, rng.randint(1, 100000)))

    # Pre-draw deterministic correctness noise per (learner, question) for fair comparison
    curves: dict[str, dict[str, list[float]]] = {
        s: {"rmse": [0.0] * horizon, "mean_se": [0.0] * horizon, "mean_entropy": [0.0] * horizon, "misc_recall": [0.0] * horizon}
        for s in strategies
    }

    for sid, true_theta, true_misc, l_seed in learners:
        item_noise = {
            q.question_id: random.Random(l_seed + (zlib.crc32(q.question_id.encode("utf-8")) % 997)).random()
            for q in dataset.questions
        }
        for strat in strategies:
            answered: set[str] = set()
            obs_irt: list[tuple[str, int]] = []
            obs_misc: list[tuple[str, str, int]] = []
            mastery = {cid: bkt_model.default_params.p_init for cid in concept_ids}
            attempts = {cid: 0 for cid in concept_ids}
            theta_hat = 0.0

            for step in range(horizon):
                beliefs = misc_tracker.infer_student_beliefs(obs_misc)
                sel = selector.select_next(
                    theta=theta_hat,
                    concept_mastery=mastery,
                    concept_attempts=attempts,
                    answered_ids=answered,
                    beliefs=beliefs,
                    strategy=strat,
                    seed=l_seed + step * 31,
                )
                if sel is None:
                    break
                q = sel.question
                answered.add(q.question_id)
                params = irt_model.get_item_params(q.question_id)
                p_true = sigmoid(params.discrimination * (true_theta - params.difficulty))
                is_corr = 1 if item_noise[q.question_id] < p_true else 0

                if is_corr:
                    chosen_opt = q.correct_option
                else:
                    wrong_opts = list(q.misconception_map.keys())
                    preferred = [o for o in wrong_opts if q.misconception_map[o].misconception_id in true_misc]
                    chosen_opt = preferred[0] if preferred else wrong_opts[0]

                obs_irt.append((q.question_id, is_corr))
                obs_misc.append((q.question_id, chosen_opt, is_corr))
                theta_hat, se = irt_model.estimate_theta(obs_irt, initial_theta=theta_hat)
                mastery[q.concept_id] = bkt_model.update(mastery[q.concept_id], bool(is_corr))
                attempts[q.concept_id] += 1

                curves[strat]["rmse"][step] += (theta_hat - true_theta) ** 2
                curves[strat]["mean_se"][step] += se
                curves[strat]["mean_entropy"][step] += sum(binary_entropy(v) for v in mastery.values()) / len(mastery)
                updated_beliefs = misc_tracker.infer_student_beliefs(obs_misc)
                recalled = sum(1 for m in true_misc if updated_beliefs[m].times_triggered > 0) / len(true_misc)
                curves[strat]["misc_recall"][step] += recalled

    convergence: list[dict[str, Any]] = []
    for step in range(horizon):
        row: dict[str, Any] = {"step": step + 1}
        for strat in strategies:
            rmse = math.sqrt(curves[strat]["rmse"][step] / n_students)
            row[f"{strat}_rmse"] = round(rmse, 4)
            row[f"{strat}_se"] = round(curves[strat]["mean_se"][step] / n_students, 4)
            row[f"{strat}_entropy"] = round(curves[strat]["mean_entropy"][step] / n_students, 4)
            row[f"{strat}_misc_recall"] = round(curves[strat]["misc_recall"][step] / n_students, 4)
        convergence.append(row)

    summary = []
    for strat in strategies:
        last = convergence[-1]
        # Questions needed for mean SE to drop below 0.65 (diagnostic efficiency)
        q_to_conv = horizon
        for row in convergence:
            if row[f"{strat}_se"] <= 0.65:
                q_to_conv = row["step"]
                break
        summary.append(
            {
                "strategy": strat,
                "final_rmse": last[f"{strat}_rmse"],
                "final_se": last[f"{strat}_se"],
                "final_entropy": last[f"{strat}_entropy"],
                "misconception_recall": last[f"{strat}_misc_recall"],
                "questions_to_se_065": q_to_conv,
            }
        )

    predictive = evaluate_irt_predictive_metrics(dataset)
    return {
        "n_simulated_students": n_students,
        "horizon": horizon,
        "predictive_metrics": predictive,
        "strategy_summary": summary,
        "convergence_curve": convergence,
    }

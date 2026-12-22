"""Evaluation harness for PS-EDU-04 ML components.

Computes:
1. Response prediction metrics: ROC-AUC, accuracy, log-loss, and Brier score.
2. Distractor / misconception prediction metrics on incorrect answers:
   Top-1 accuracy, Top-2 accuracy, and Mean Reciprocal Rank (MRR) vs. random baseline.
3. Active diagnostic convergence benchmark: average questions-to-convergence, final
   ability RMSE, and posterior entropy for ``active_eig`` vs. ``uncertainty``,
   ``linear``, and ``random`` baselines.

Run directly:
  cd backend && python -m ml.evaluate
"""

from __future__ import annotations

import json
import math
import random
import zlib
from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any

from ml.data_loader import DiagnosticDataset, ResponseRecord, load_dataset, split_responses_by_student
from ml.knowledge_tracing import KnowledgeTracer, sigmoid
from ml.misconception_detector import MisconceptionDetector
from ml.selector import ActiveDiagnosticSelector, CoverageConstraints


def compute_roc_auc(y_true: list[int], y_prob: list[float]) -> float:
    """Exact tie-aware Mann-Whitney U statistic for ROC-AUC."""
    n_pos = sum(y_true)
    n_neg = len(y_true) - n_pos
    if n_pos == 0 or n_neg == 0:
        return 0.5
    pairs = sorted(zip(y_prob, y_true), key=lambda item: item[0])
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


def compute_mrr(ranked_candidates: list[list[str]], targets: list[str]) -> float:
    """Compute Mean Reciprocal Rank (MRR) across ordered candidate lists."""
    if not targets:
        return 0.0
    total = 0.0
    for ranking, target in zip(ranked_candidates, targets):
        try:
            rank = ranking.index(target) + 1
            total += 1.0 / rank
        except ValueError:
            total += 0.0
    return total / len(targets)


@dataclass(frozen=True)
class EvaluationReport:
    """Complete structured output from :func:`run_full_evaluation`."""

    dataset_summary: dict[str, Any]
    response_metrics: dict[str, float]
    distractor_metrics: dict[str, float]
    convergence_summary: list[dict[str, Any]]
    convergence_curves: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_response_prediction(
    dataset: DiagnosticDataset,
    train_responses: list[ResponseRecord],
    test_responses: list[ResponseRecord],
    knowledge_tracer: KnowledgeTracer,
) -> dict[str, float]:
    """Evaluate held-out binary correctness predictions from :class:`KnowledgeTracer`."""
    train_by_student: dict[str, list[ResponseRecord]] = defaultdict(list)
    for r in train_responses:
        train_by_student[r.student_id].append(r)

    states = {
        sid: knowledge_tracer.build_state_from_history(rows)
        for sid, rows in train_by_student.items()
    }
    cold_state = knowledge_tracer.new_state()

    y_true: list[int] = []
    y_prob: list[float] = []
    for r in test_responses:
        st = states.get(r.student_id, cold_state)
        p = max(1e-6, min(1.0 - 1e-6, knowledge_tracer.predict_correct(st, r.question_id)))
        y_true.append(r.is_correct)
        y_prob.append(p)

    if not y_true:
        return {"roc_auc": 0.5, "accuracy": 0.5, "brier_score": 0.25, "log_loss": 0.6931, "n_test": 0}

    n = len(y_true)
    return {
        "roc_auc": round(compute_roc_auc(y_true, y_prob), 4),
        "accuracy": round(sum(int((p >= 0.5) == bool(y)) for y, p in zip(y_true, y_prob)) / n, 4),
        "brier_score": round(sum((p - y) ** 2 for y, p in zip(y_true, y_prob)) / n, 4),
        "log_loss": round(
            -sum(y * math.log(p) + (1 - y) * math.log(1 - p) for y, p in zip(y_true, y_prob)) / n,
            4,
        ),
        "n_test": n,
    }


def evaluate_distractor_prediction(
    dataset: DiagnosticDataset,
    train_responses: list[ResponseRecord],
    test_responses: list[ResponseRecord],
    detector: MisconceptionDetector,
    knowledge_tracer: KnowledgeTracer | None = None,
) -> dict[str, float]:
    """Evaluate Top-1, Top-2, and MRR for distractor prediction on incorrect responses."""
    train_by_student: dict[str, list[ResponseRecord]] = defaultdict(list)
    for r in train_responses:
        train_by_student[r.student_id].append(r)

    states = (
        {sid: knowledge_tracer.build_state_from_history(rows) for sid, rows in train_by_student.items()}
        if knowledge_tracer is not None
        else {}
    )

    ranked_lists: list[list[str]] = []
    targets: list[str] = []
    top1_hits = 0
    top2_hits = 0

    for r in test_responses:
        if r.is_correct:
            continue
        q = dataset.questions_by_id.get(r.question_id)
        if q is None or r.selected_option == q.correct_option:
            continue
        pred = detector.predict_question(
            r.question_id,
            student_history=train_by_student.get(r.student_id, []),
            knowledge_state=states.get(r.student_id),
        )
        ranking = [
            opt for opt, _ in sorted(
                pred.distractor_probabilities.items(),
                key=lambda kv: kv[1],
                reverse=True,
            )
        ]
        ranked_lists.append(ranking)
        targets.append(r.selected_option)
        if ranking and ranking[0] == r.selected_option:
            top1_hits += 1
        if r.selected_option in ranking[:2]:
            top2_hits += 1

    n = len(targets)
    if n == 0:
        return {
            "top1_accuracy": 0.0,
            "top2_accuracy": 0.0,
            "mrr": 0.0,
            "random_baseline_top1": 0.3333,
            "random_baseline_mrr": 0.6111,
            "n_wrong_test": 0,
        }

    return {
        "top1_accuracy": round(top1_hits / n, 4),
        "top2_accuracy": round(top2_hits / n, 4),
        "mrr": round(compute_mrr(ranked_lists, targets), 4),
        "random_baseline_top1": round(1.0 / 3.0, 4),
        "random_baseline_mrr": round((1.0 + 0.5 + 1.0 / 3.0) / 3.0, 4),
        "n_wrong_test": n,
    }


def evaluate_selection_convergence(
    dataset: DiagnosticDataset,
    knowledge_tracer: KnowledgeTracer,
    detector: MisconceptionDetector | None = None,
    n_students: int = 40,
    horizon: int = 12,
    se_threshold: float = 0.60,
    seed: int = 2026,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compare questions-to-convergence, RMSE, and entropy vs. random & linear baselines."""
    rng = random.Random(seed)
    strategies = ("active_eig", "uncertainty", "linear", "random")
    selector = ActiveDiagnosticSelector(
        dataset,
        knowledge_tracer,
        misconception_detector=detector,
        constraints=CoverageConstraints(require_unseen_subjects_first=False, max_consecutive_same_concept=2),
    )

    all_misc_ids = sorted(dataset.misconceptions.keys())
    learners = [
        (max(-2.2, min(2.2, rng.gauss(0.0, 1.0))), set(rng.sample(all_misc_ids, k=min(2, len(all_misc_ids)))), rng.randint(1, 999999))
        for _ in range(n_students)
    ]

    actual_horizon = min(horizon, len(dataset.questions))
    acc_rmse = {s: [0.0] * actual_horizon for s in strategies}
    acc_se = {s: [0.0] * actual_horizon for s in strategies}
    acc_ent = {s: [0.0] * actual_horizon for s in strategies}
    q_to_conv = {s: [] for s in strategies}

    for true_theta, true_misc, l_seed in learners:
        # Shared deterministic noise table per (student, question) for paired comparison
        noise_map = {
            q.question_id: random.Random(l_seed + (zlib.crc32(q.question_id.encode("utf-8")) % 1009)).random()
            for q in dataset.questions
        }
        for strat in strategies:
            state = knowledge_tracer.new_state()
            answered: set[str] = set()
            history: list[ResponseRecord] = []
            converged_at = actual_horizon

            for step in range(actual_horizon):
                decision = selector.select_next(
                    state,
                    answered_ids=answered,
                    student_history=history,
                    strategy=strat,
                    seed=l_seed + step * 37,
                )
                if decision is None:
                    break
                q = decision.question
                answered.add(q.question_id)
                params = knowledge_tracer.irt.get_item_params(q.question_id)
                p_true = sigmoid(params.discrimination * (true_theta - params.difficulty))
                is_corr = 1 if noise_map[q.question_id] < p_true else 0
                if is_corr:
                    sel_opt = q.correct_option
                    misc_id = ""
                else:
                    preferred = [
                        opt for opt in q.distractor_options
                        if q.misconception_map[opt].misconception_id in true_misc
                    ]
                    sel_opt = preferred[0] if preferred else q.distractor_options[0]
                    misc_id = q.misconception_map[sel_opt].misconception_id

                history.append(
                    ResponseRecord(
                        student_id="sim",
                        question_id=q.question_id,
                        selected_option=sel_opt,
                        is_correct=is_corr,
                        misconception_id=misc_id,
                        response_time_ms=12000,
                        timestamp="",
                    )
                )
                state = knowledge_tracer.update(state, q.question_id, bool(is_corr))
                acc_rmse[strat][step] += (state.theta - true_theta) ** 2
                acc_se[strat][step] += state.se
                acc_ent[strat][step] += knowledge_tracer.ability_entropy(state)
                if converged_at == actual_horizon and state.se <= se_threshold:
                    converged_at = step + 1

            q_to_conv[strat].append(converged_at)

    curves: list[dict[str, Any]] = []
    for step in range(actual_horizon):
        row: dict[str, Any] = {"step": step + 1}
        for strat in strategies:
            row[f"{strat}_rmse"] = round(math.sqrt(acc_rmse[strat][step] / n_students), 4)
            row[f"{strat}_se"] = round(acc_se[strat][step] / n_students, 4)
            row[f"{strat}_entropy"] = round(acc_ent[strat][step] / n_students, 4)
        curves.append(row)

    summary: list[dict[str, Any]] = []
    for strat in strategies:
        last = curves[-1]
        summary.append(
            {
                "strategy": strat,
                "avg_questions_to_convergence": round(sum(q_to_conv[strat]) / len(q_to_conv[strat]), 2),
                "se_threshold": se_threshold,
                "final_rmse": last[f"{strat}_rmse"],
                "final_se": last[f"{strat}_se"],
                "final_entropy": last[f"{strat}_entropy"],
            }
        )
    return summary, curves


def run_full_evaluation(
    dataset: DiagnosticDataset | None = None,
    test_ratio: float = 0.2,
    n_sim_students: int = 40,
    horizon: int = 12,
    seed: int = 42,
) -> EvaluationReport:
    """Run end-to-end offline evaluation across all ML components."""
    ds = dataset if dataset is not None else load_dataset()
    train_res, test_res = split_responses_by_student(ds.responses, test_ratio=test_ratio, seed=seed)

    kt = KnowledgeTracer().fit(ds, train_res, epochs=8)
    detector = MisconceptionDetector().fit(ds, train_res, knowledge_tracer=kt)

    response_metrics = evaluate_response_prediction(ds, train_res, test_res, kt)
    distractor_metrics = evaluate_distractor_prediction(ds, train_res, test_res, detector, knowledge_tracer=kt)
    conv_summary, conv_curves = evaluate_selection_convergence(
        ds,
        kt,
        detector=detector,
        n_students=n_sim_students,
        horizon=horizon,
        seed=seed + 100,
    )

    return EvaluationReport(
        dataset_summary=ds.summary(),
        response_metrics=response_metrics,
        distractor_metrics=distractor_metrics,
        convergence_summary=conv_summary,
        convergence_curves=conv_curves,
    )


if __name__ == "__main__":
    report = run_full_evaluation()
    print(json.dumps(report.to_dict(), indent=2))

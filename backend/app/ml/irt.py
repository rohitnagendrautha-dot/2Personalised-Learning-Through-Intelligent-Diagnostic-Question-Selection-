"""2-Parameter Logistic Item Response Theory (2PL IRT) model.

Supports:
  - Offline regularized joint MLE calibration (alternating Newton steps)
  - Online MAP ability estimation with Gaussian prior N(0, 1)
  - Posterior standard error SE(theta) and Fisher Information I_q(theta)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.config import IRT_PRIOR_MEAN, IRT_PRIOR_VAR, IRT_THETA_MAX, IRT_THETA_MIN
from app.data_loader import QuestionItem, ResponseLog


def sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


@dataclass
class ItemParams:
    difficulty: float       # b_j
    discrimination: float   # a_j


class IRT2PLModel:
    """Calibrated 2PL IRT model with pure-Python numerics."""

    def __init__(self, prior_mean: float = IRT_PRIOR_MEAN, prior_var: float = IRT_PRIOR_VAR) -> None:
        self.prior_mean = prior_mean
        self.prior_var = prior_var
        self.items: dict[str, ItemParams] = {}
        self.student_thetas: dict[str, float] = {}

    def predict_proba(self, theta: float, question_id: str) -> float:
        params = self.items.get(question_id)
        if params is None:
            return sigmoid(theta)
        return sigmoid(params.discrimination * (theta - params.difficulty))

    def fisher_information(self, theta: float, question_id: str) -> float:
        """Compute Fisher information I_q(theta) = a_q^2 * P(theta) * (1 - P(theta))."""
        params = self.items.get(question_id)
        if params is None:
            return 0.25
        p = sigmoid(params.discrimination * (theta - params.difficulty))
        return (params.discrimination ** 2) * p * (1.0 - p)

    def estimate_theta(
        self,
        observations: list[tuple[str, int]],
        initial_theta: float = 0.0,
        max_iter: int = 18,
    ) -> tuple[float, float]:
        """Estimate student latent ability theta via MAP Newton-Raphson.

        Returns (theta_hat, standard_error).
        """
        theta = max(IRT_THETA_MIN, min(IRT_THETA_MAX, initial_theta))
        inv_var = 1.0 / self.prior_var

        if not observations:
            return self.prior_mean, math.sqrt(self.prior_var)

        for _ in range(max_iter):
            grad = -(theta - self.prior_mean) * inv_var
            hess = -inv_var
            for qid, is_correct in observations:
                params = self.items.get(qid)
                a = params.discrimination if params else 1.2
                b = params.difficulty if params else 0.0
                p = sigmoid(a * (theta - b))
                grad += a * (is_correct - p)
                hess -= (a * a) * p * (1.0 - p)
            if abs(hess) < 1e-8:
                break
            step = grad / hess
            step = max(-1.2, min(1.2, step))
            theta = max(IRT_THETA_MIN, min(IRT_THETA_MAX, theta - step))
            if abs(step) < 1e-4:
                break

        # Observed Fisher information + prior precision
        info = inv_var
        for qid, _ in observations:
            info += self.fisher_information(theta, qid)
        se = 1.0 / math.sqrt(max(info, 1e-6))
        return theta, se

    def fit(
        self,
        questions: list[QuestionItem],
        responses: list[ResponseLog],
        epochs: int = 10,
    ) -> None:
        """Calibrate item parameters (a_j, b_j) and historical student abilities."""
        # Initialize items from dataset priors (regularized fallback when data is sparse)
        self.items = {
            q.question_id: ItemParams(
                difficulty=max(-2.8, min(2.8, q.difficulty_prior)),
                discrimination=max(0.45, min(2.8, q.discrimination_prior)),
            )
            for q in questions
        }

        if not responses:
            return

        by_student: dict[str, list[tuple[str, int]]] = {}
        by_question: dict[str, list[tuple[str, int]]] = {q.question_id: [] for q in questions}
        for r in responses:
            if r.question_id not in self.items:
                continue
            by_student.setdefault(r.student_id, []).append((r.question_id, r.is_correct))
            by_question[r.question_id].append((r.student_id, r.is_correct))

        # Initialize student abilities near 0
        self.student_thetas = {sid: 0.0 for sid in by_student}

        b_reg = 0.35
        a_reg = 0.60
        a_prior_center = 1.35

        for _ in range(epochs):
            # E-like step: update student abilities given current item parameters
            for sid, obs in by_student.items():
                theta_hat, _ = self.estimate_theta(obs, initial_theta=self.student_thetas[sid], max_iter=8)
                self.student_thetas[sid] = theta_hat

            # Re-center abilities to mean 0 for identifiability
            if self.student_thetas:
                mean_theta = sum(self.student_thetas.values()) / len(self.student_thetas)
                for sid in self.student_thetas:
                    self.student_thetas[sid] -= mean_theta

            # M-like step: update each item's (b_j, a_j) with L2 regularization
            for q in questions:
                obs = by_question.get(q.question_id, [])
                if len(obs) < 5:
                    continue
                params = self.items[q.question_id]
                a = params.discrimination
                b = params.difficulty
                b_prior = q.difficulty_prior

                for _inner in range(4):
                    grad_b = -b_reg * (b - b_prior)
                    hess_b = -b_reg
                    grad_a = -a_reg * (a - a_prior_center)
                    hess_a = -a_reg

                    for sid, y in obs:
                        theta = self.student_thetas[sid]
                        diff = theta - b
                        p = sigmoid(a * diff)
                        err = y - p
                        pq = p * (1.0 - p)
                        grad_b += -a * err
                        hess_b -= (a * a) * pq
                        grad_a += diff * err
                        hess_a -= (diff * diff) * pq

                    step_b = max(-0.5, min(0.5, grad_b / hess_b)) if abs(hess_b) > 1e-8 else 0.0
                    step_a = max(-0.35, min(0.35, grad_a / hess_a)) if abs(hess_a) > 1e-8 else 0.0
                    b = max(-2.8, min(2.8, b - step_b))
                    a = max(0.45, min(2.8, a - step_a))

                self.items[q.question_id] = ItemParams(difficulty=round(b, 4), discrimination=round(a, 4))

    def get_item_params(self, question_id: str) -> ItemParams:
        return self.items.get(question_id, ItemParams(difficulty=0.0, discrimination=1.2))

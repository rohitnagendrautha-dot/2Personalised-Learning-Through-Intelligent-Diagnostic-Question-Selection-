"""Unified Bayesian Knowledge Tracing (BKT) and 2-Parameter Logistic IRT tracker.

Estimates:
- Per-concept mastery probabilities P(L_c) via exact Bayesian Knowledge Tracing.
- Continuous student latent ability theta (plus posterior SE and discrete posterior grid)
  via 2-Parameter Logistic Item Response Theory (2PL IRT).
- Blended P(correct) prediction for any unanswered diagnostic question.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ml.data_loader import DiagnosticDataset, QuestionRecord, ResponseRecord


def sigmoid(x: float) -> float:
    """Numerically stable logistic sigmoid."""
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def binary_entropy(p: float, base: float = 2.0) -> float:
    """Shannon entropy of a Bernoulli(p) distribution (default in bits)."""
    p_c = max(1e-9, min(1.0 - 1e-9, p))
    denom = math.log(base)
    return -(p_c * math.log(p_c) + (1.0 - p_c) * math.log(1.0 - p_c)) / denom


@dataclass(frozen=True)
class BKTParameters:
    """Standard 4-parameter BKT configuration for a concept."""

    p_init: float = 0.35
    p_learn: float = 0.14
    p_slip: float = 0.10
    p_guess: float = 0.22


@dataclass(frozen=True)
class IRTItemParameters:
    """Calibrated 2PL IRT item parameters."""

    difficulty: float = 0.0      # b_j
    discrimination: float = 1.3  # a_j


class BKTTracker:
    """Per-concept Bayesian Knowledge Tracing model."""

    def __init__(self, default_params: BKTParameters | None = None) -> None:
        self.default_params = default_params or BKTParameters()
        self.concept_params: dict[str, BKTParameters] = {}

    def get_params(self, concept_id: str) -> BKTParameters:
        return self.concept_params.get(concept_id, self.default_params)

    def fit_priors(self, dataset: DiagnosticDataset, responses: list[ResponseRecord]) -> None:
        """Estimate empirical concept priors p_init from historical accuracy."""
        totals: dict[str, list[int]] = {cid: [] for cid in dataset.concepts}
        for r in responses:
            q = dataset.questions_by_id.get(r.question_id)
            if q:
                totals[q.concept_id].append(r.is_correct)
        for cid, vals in totals.items():
            if len(vals) >= 10:
                acc = sum(vals) / len(vals)
                # Shrink gently toward default p_init and clip away from extremes
                p_init = max(0.15, min(0.75, 0.55 * acc + 0.45 * self.default_params.p_init))
                self.concept_params[cid] = BKTParameters(
                    p_init=round(p_init, 4),
                    p_learn=self.default_params.p_learn,
                    p_slip=self.default_params.p_slip,
                    p_guess=self.default_params.p_guess,
                )

    def predict_correct(self, mastery: float, concept_id: str = "") -> float:
        """Predict P(correct) = P(L)*(1 - p_S) + (1 - P(L))*p_G."""
        cfg = self.get_params(concept_id)
        p_l = max(0.01, min(0.99, mastery))
        return p_l * (1.0 - cfg.p_slip) + (1.0 - p_l) * cfg.p_guess

    def update(self, prior_mastery: float, is_correct: bool, concept_id: str = "") -> float:
        """Perform exact Bayesian update followed by the learning transition step."""
        cfg = self.get_params(concept_id)
        p_l = max(0.01, min(0.99, prior_mastery))
        if is_correct:
            num = p_l * (1.0 - cfg.p_slip)
            den = num + (1.0 - p_l) * cfg.p_guess
        else:
            num = p_l * cfg.p_slip
            den = num + (1.0 - p_l) * (1.0 - cfg.p_guess)
        posterior = num / den if den > 1e-9 else p_l
        updated = posterior + (1.0 - posterior) * cfg.p_learn
        return max(0.01, min(0.99, updated))


class IRT2PLModel:
    """2-Parameter Logistic Item Response Theory (2PL IRT) model."""

    def __init__(self, prior_mean: float = 0.0, prior_var: float = 1.0) -> None:
        self.prior_mean = prior_mean
        self.prior_var = prior_var
        self.items: dict[str, IRTItemParameters] = {}
        self.student_thetas: dict[str, float] = {}

    def get_item_params(self, question_id: str) -> IRTItemParameters:
        return self.items.get(question_id, IRTItemParameters())

    def predict_correct(self, theta: float, question_id: str) -> float:
        p = self.get_item_params(question_id)
        return sigmoid(p.discrimination * (theta - p.difficulty))

    def fisher_information(self, theta: float, question_id: str) -> float:
        """Compute Fisher information I_q(theta) = a_q^2 * P(theta) * (1 - P(theta))."""
        params = self.get_item_params(question_id)
        prob = sigmoid(params.discrimination * (theta - params.difficulty))
        return (params.discrimination ** 2) * prob * (1.0 - prob)

    def estimate_theta(
        self,
        observations: list[tuple[str, int]],
        initial_theta: float = 0.0,
        max_iter: int = 20,
    ) -> tuple[float, float]:
        """MAP Newton-Raphson estimation of student ability theta and posterior SE."""
        if not observations:
            return self.prior_mean, math.sqrt(self.prior_var)

        theta = max(-3.5, min(3.5, initial_theta))
        inv_var = 1.0 / self.prior_var
        for _ in range(max_iter):
            grad = -(theta - self.prior_mean) * inv_var
            hess = -inv_var
            for qid, is_corr in observations:
                item = self.get_item_params(qid)
                prob = sigmoid(item.discrimination * (theta - item.difficulty))
                grad += item.discrimination * (is_corr - prob)
                hess -= (item.discrimination ** 2) * prob * (1.0 - prob)
            if abs(hess) < 1e-8:
                break
            step = max(-1.2, min(1.2, grad / hess))
            theta = max(-3.5, min(3.5, theta - step))
            if abs(step) < 1e-4:
                break

        info = inv_var + sum(self.fisher_information(theta, qid) for qid, _ in observations)
        return theta, 1.0 / math.sqrt(max(info, 1e-6))

    def fit(
        self,
        questions: list[QuestionRecord],
        responses: list[ResponseRecord],
        epochs: int = 10,
    ) -> None:
        """Fit item (a_j, b_j) and student theta parameters via regularized alternating Newton steps."""
        self.items = {
            q.question_id: IRTItemParameters(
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

        self.student_thetas = {sid: 0.0 for sid in by_student}
        b_reg, a_reg, a_center = 0.35, 0.60, 1.35

        for _ in range(epochs):
            for sid, obs in by_student.items():
                self.student_thetas[sid], _ = self.estimate_theta(
                    obs, initial_theta=self.student_thetas[sid], max_iter=8
                )
            if self.student_thetas:
                mean_t = sum(self.student_thetas.values()) / len(self.student_thetas)
                for sid in self.student_thetas:
                    self.student_thetas[sid] -= mean_t

            for q in questions:
                obs = by_question[q.question_id]
                if len(obs) < 5:
                    continue
                cur = self.items[q.question_id]
                a, b = cur.discrimination, cur.difficulty
                for _inner in range(4):
                    grad_b, hess_b = -b_reg * (b - q.difficulty_prior), -b_reg
                    grad_a, hess_a = -a_reg * (a - a_center), -a_reg
                    for sid, y in obs:
                        diff = self.student_thetas[sid] - b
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
                self.items[q.question_id] = IRTItemParameters(difficulty=round(b, 4), discrimination=round(a, 4))


@dataclass
class StudentKnowledgeState:
    """Mutable or snapshot tracking state for a learner across a diagnostic session."""

    theta: float
    se: float
    theta_grid: tuple[float, ...]
    theta_posterior: list[float]
    concept_mastery: dict[str, float]
    concept_attempts: dict[str, int] = field(default_factory=dict)
    observations: list[tuple[str, int]] = field(default_factory=list)


class KnowledgeTracer:
    """Hybrid BKT + 2PL IRT knowledge tracing engine.

    Combines:
    - Exact Bayesian posterior over a discretized ability grid (for exact EIG calculation).
    - Continuous MAP ability estimate (theta, SE).
    - Per-concept BKT mastery probabilities P(L_c).
    """

    def __init__(
        self,
        irt_weight: float = 0.72,
        grid_min: float = -3.0,
        grid_max: float = 3.0,
        grid_size: int = 25,
        bkt_params: BKTParameters | None = None,
    ) -> None:
        self.irt_weight = max(0.0, min(1.0, irt_weight))
        self.bkt = BKTTracker(default_params=bkt_params)
        self.irt = IRT2PLModel()
        step = (grid_max - grid_min) / (grid_size - 1)
        self.theta_grid: tuple[float, ...] = tuple(round(grid_min + i * step, 4) for i in range(grid_size))
        self.prior_posterior: list[float] = self._build_gaussian_prior()
        self.dataset: DiagnosticDataset | None = None

    def _build_gaussian_prior(self) -> list[float]:
        weights = [math.exp(-0.5 * (t ** 2)) for t in self.theta_grid]
        total = sum(weights)
        return [w / total for w in weights]

    def fit(
        self,
        dataset: DiagnosticDataset,
        responses: list[ResponseRecord] | None = None,
        epochs: int = 10,
    ) -> "KnowledgeTracer":
        """Calibrate both IRT 2PL item parameters and BKT concept priors."""
        self.dataset = dataset
        train_responses = responses if responses is not None else dataset.responses
        self.irt.fit(dataset.questions, train_responses, epochs=epochs)
        self.bkt.fit_priors(dataset, train_responses)
        return self

    def new_state(self) -> StudentKnowledgeState:
        """Create a fresh cold-start knowledge state initialized from calibrated priors."""
        assert self.dataset is not None, "Call fit() before creating student states."
        mastery = {
            cid: self.bkt.get_params(cid).p_init
            for cid in sorted(self.dataset.concepts.keys())
        }
        attempts = {cid: 0 for cid in mastery}
        return StudentKnowledgeState(
            theta=0.0,
            se=1.0,
            theta_grid=self.theta_grid,
            theta_posterior=list(self.prior_posterior),
            concept_mastery=mastery,
            concept_attempts=attempts,
            observations=[],
        )

    def build_state_from_history(self, responses: list[ResponseRecord]) -> StudentKnowledgeState:
        """Replay an ordered list of historical responses into a :class:`StudentKnowledgeState`."""
        state = self.new_state()
        for r in responses:
            state = self.update(state, r.question_id, bool(r.is_correct))
        return state

    def update(
        self,
        state: StudentKnowledgeState,
        question_id: str,
        is_correct: bool,
    ) -> StudentKnowledgeState:
        """Return a new :class:`StudentKnowledgeState` updated with one observed answer."""
        assert self.dataset is not None, "Call fit() before updating states."
        q = self.dataset.questions_by_id[question_id]
        y = 1 if is_correct else 0

        # 1. Exact Bayes update on the discrete ability grid
        new_unnorm: list[float] = []
        for t, prior_p in zip(state.theta_grid, state.theta_posterior):
            lik = self.irt.predict_correct(t, question_id)
            new_unnorm.append(prior_p * (lik if y == 1 else (1.0 - lik)))
        denom = sum(new_unnorm)
        new_post = [w / denom for w in new_unnorm] if denom > 1e-12 else list(state.theta_posterior)

        # 2. Continuous MAP estimate + posterior SE
        new_obs = list(state.observations) + [(question_id, y)]
        theta_hat, se_hat = self.irt.estimate_theta(new_obs, initial_theta=state.theta)

        # 3. Per-concept BKT update
        new_mastery = dict(state.concept_mastery)
        new_attempts = dict(state.concept_attempts)
        prior_m = new_mastery.get(q.concept_id, self.bkt.get_params(q.concept_id).p_init)
        new_mastery[q.concept_id] = round(self.bkt.update(prior_m, is_correct, q.concept_id), 4)
        new_attempts[q.concept_id] = new_attempts.get(q.concept_id, 0) + 1

        return StudentKnowledgeState(
            theta=round(theta_hat, 4),
            se=round(se_hat, 4),
            theta_grid=state.theta_grid,
            theta_posterior=new_post,
            concept_mastery=new_mastery,
            concept_attempts=new_attempts,
            observations=new_obs,
        )

    def predict_correct(self, state: StudentKnowledgeState, question_id: str) -> float:
        """Predict P(correct) blending 2PL IRT (marginalized over posterior) and BKT mastery."""
        assert self.dataset is not None, "Call fit() before predicting."
        q = self.dataset.questions_by_id[question_id]
        # Marginalized IRT probability over posterior grid (better calibrated under uncertainty)
        p_irt = sum(
            prior_p * self.irt.predict_correct(t, question_id)
            for t, prior_p in zip(state.theta_grid, state.theta_posterior)
        )
        m_c = state.concept_mastery.get(q.concept_id, self.bkt.get_params(q.concept_id).p_init)
        p_bkt = self.bkt.predict_correct(m_c, q.concept_id)
        blended = self.irt_weight * p_irt + (1.0 - self.irt_weight) * p_bkt
        return max(1e-4, min(1.0 - 1e-4, blended))

    def predict_all_unanswered(
        self,
        state: StudentKnowledgeState,
        answered_ids: set[str] | None = None,
    ) -> dict[str, float]:
        """Return predicted P(correct) for every unanswered item in the dataset."""
        assert self.dataset is not None, "Call fit() before predicting."
        seen = answered_ids if answered_ids is not None else {qid for qid, _ in state.observations}
        return {
            q.question_id: round(self.predict_correct(state, q.question_id), 4)
            for q in self.dataset.questions
            if q.question_id not in seen
        }

    def ability_entropy(self, state: StudentKnowledgeState, base: float = 2.0) -> float:
        """Shannon entropy of the discrete ability posterior distribution."""
        denom = math.log(base)
        return -sum(p * math.log(max(p, 1e-12)) for p in state.theta_posterior if p > 0.0) / denom

    def concept_mastery_report(self, state: StudentKnowledgeState) -> dict[str, float]:
        """Return current per-concept mastery probabilities."""
        return dict(state.concept_mastery)

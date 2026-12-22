"""Active diagnostic question selector using Expected Information Gain / Mutual Information.

Supports four strategies for controlled benchmarking:
- ``active_eig``: Exact Bayesian Mutual Information I(Theta; Y_q | D) + BKT uncertainty
  sampling + misconception probing + hard/soft topic coverage constraints.
- ``uncertainty``: Uncertainty sampling targeting P(correct) closest to 0.5 and high
  concept mastery entropy.
- ``linear``: Fixed sequential order baseline.
- ``random``: Uniform random baseline.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any

from ml.data_loader import DiagnosticDataset, QuestionRecord, ResponseRecord
from ml.knowledge_tracing import KnowledgeTracer, StudentKnowledgeState, binary_entropy
from ml.misconception_detector import MisconceptionDetector


@dataclass(frozen=True)
class CoverageConstraints:
    """Topic diversity constraints to prevent diagnostic tunnel vision."""

    require_unseen_subjects_first: bool = True
    max_consecutive_same_concept: int = 2
    coverage_bonus_weight: float = 0.14


@dataclass(frozen=True)
class SelectionDecision:
    """Structured output explaining why a specific next question was chosen."""

    question: QuestionRecord
    strategy: str
    expected_information_gain: float  # Mutual Information I(Theta; Y_q | D) in bits
    uncertainty_score: float          # In [0, 1], peaks at P(correct)=0.5 / P(L)=0.5
    coverage_score: float             # In [0, 1], higher for under-assessed concepts
    misconception_probe_score: float  # In [0, 1], higher for suspected misconception probes
    total_score: float
    predicted_p_correct: float
    explanation: str
    projected_candidates: list[dict[str, Any]] = field(default_factory=list)


class ActiveDiagnosticSelector:
    """Picks the single most informative unanswered diagnostic question."""

    def __init__(
        self,
        dataset: DiagnosticDataset,
        knowledge_tracer: KnowledgeTracer,
        misconception_detector: MisconceptionDetector | None = None,
        constraints: CoverageConstraints | None = None,
        eig_weight: float = 0.52,
        uncertainty_weight: float = 0.22,
        misconception_weight: float = 0.12,
    ) -> None:
        self.dataset = dataset
        self.kt = knowledge_tracer
        self.detector = misconception_detector
        self.constraints = constraints or CoverageConstraints()
        self.eig_weight = eig_weight
        self.uncertainty_weight = uncertainty_weight
        self.misconception_weight = misconception_weight

    def compute_expected_information_gain(
        self,
        state: StudentKnowledgeState,
        question_id: str,
    ) -> float:
        """Compute exact Bayesian Mutual Information I(Theta; Y_q | D) in bits.

        I(Theta; Y_q | D) = H(Theta | D) - [ P(Y=1) H(Theta | D, Y=1) + P(Y=0) H(Theta | D, Y=0) ]

        Guaranteed non-negative by Jensen's inequality (ignoring floating point rounding).
        """
        h_prior = self.kt.ability_entropy(state, base=2.0)

        p_correct_by_grid = [self.kt.irt.predict_correct(t, question_id) for t in state.theta_grid]
        p_y1 = sum(p_t * lik for p_t, lik in zip(state.theta_posterior, p_correct_by_grid))
        p_y0 = 1.0 - p_y1

        expected_post_entropy = 0.0
        for p_y, is_one in ((p_y1, True), (p_y0, False)):
            if p_y <= 1e-12:
                continue
            post_unnorm = [
                p_t * (lik if is_one else (1.0 - lik))
                for p_t, lik in zip(state.theta_posterior, p_correct_by_grid)
            ]
            norm = sum(post_unnorm)
            if norm <= 1e-12:
                continue
            h_cond = 0.0
            for w in post_unnorm:
                prob = w / norm
                if prob > 1e-12:
                    h_cond -= prob * math.log2(prob)
            expected_post_entropy += p_y * h_cond

        return max(0.0, h_prior - expected_post_entropy)

    def _apply_coverage_constraints(
        self,
        candidates: list[QuestionRecord],
        state: StudentKnowledgeState,
        answered_ids: set[str],
    ) -> list[QuestionRecord]:
        """Filter candidates softly by subject breadth and consecutive-concept limits."""
        if len(candidates) <= 1:
            return candidates

        pool = candidates
        # 1. Avoid exceeding max consecutive items on the exact same concept
        k = self.constraints.max_consecutive_same_concept
        if k > 0 and len(state.observations) >= k:
            recent_concepts = [
                self.dataset.questions_by_id[qid].concept_id
                for qid, _ in state.observations[-k:]
                if qid in self.dataset.questions_by_id
            ]
            if len(recent_concepts) == k and len(set(recent_concepts)) == 1:
                blocked = recent_concepts[0]
                alt = [q for q in pool if q.concept_id != blocked]
                if alt:
                    pool = alt

        # 2. Encourage covering every subject in the active candidate pool before repeating
        if self.constraints.require_unseen_subjects_first:
            assessed_subjects = {
                self.dataset.questions_by_id[qid].subject
                for qid in answered_ids
                if qid in self.dataset.questions_by_id
            }
            candidate_subjects = {q.subject for q in pool}
            if not candidate_subjects.issubset(assessed_subjects):
                unseen = [q for q in pool if q.subject not in assessed_subjects]
                if unseen:
                    pool = unseen

        return pool

    def _misconception_probe_value(
        self,
        question: QuestionRecord,
        student_history: list[ResponseRecord],
    ) -> float:
        if self.detector is None or not student_history:
            return 0.0
        profile = self.detector.infer_student_misconception_profile(student_history)
        triggered_mids = {
            r.misconception_id
            for r in student_history
            if not r.is_correct and r.misconception_id
        }
        present = {m.misconception_id for m in question.misconception_map.values()}
        score = 0.0
        for mid in present:
            p_m = profile.get(mid, 0.0)
            if mid in triggered_mids:
                score += 0.65 + 0.35 * p_m
            else:
                score += 0.25 * p_m
        return min(1.0, score / 1.2)

    def select_next(
        self,
        state: StudentKnowledgeState,
        answered_ids: set[str] | None = None,
        student_history: list[ResponseRecord] | None = None,
        strategy: str = "active_eig",
        track_filter: str | None = None,
        subject_filter: str | None = None,
        subject_filters: list[str] | None = None,
        seed: int | None = None,
    ) -> SelectionDecision | None:
        """Select the single most informative unanswered question."""
        seen = answered_ids if answered_ids is not None else {qid for qid, _ in state.observations}
        allowed_subjects = (
            set(subject_filters)
            if subject_filters
            else ({subject_filter} if subject_filter and subject_filter != "All Subjects" else None)
        )
        candidates = [
            q for q in self.dataset.questions
            if q.question_id not in seen
            and (not track_filter or track_filter == "All Tracks" or q.track == track_filter)
            and (allowed_subjects is None or q.subject in allowed_subjects)
        ]
        if not candidates:
            return None

        history = student_history or []
        strat = strategy.lower()

        if strat == "random":
            rng = random.Random(seed) if seed is not None else random
            chosen = rng.choice(candidates)
            p_corr = self.kt.predict_correct(state, chosen.question_id)
            eig = self.compute_expected_information_gain(state, chosen.question_id)
            return SelectionDecision(
                question=chosen,
                strategy="random",
                expected_information_gain=round(eig, 5),
                uncertainty_score=round(binary_entropy(p_corr), 4),
                coverage_score=0.0,
                misconception_probe_score=0.0,
                total_score=0.0,
                predicted_p_correct=round(p_corr, 4),
                explanation="Random baseline selection.",
            )

        if strat == "linear":
            chosen = candidates[0]
            p_corr = self.kt.predict_correct(state, chosen.question_id)
            eig = self.compute_expected_information_gain(state, chosen.question_id)
            return SelectionDecision(
                question=chosen,
                strategy="linear",
                expected_information_gain=round(eig, 5),
                uncertainty_score=round(binary_entropy(p_corr), 4),
                coverage_score=0.0,
                misconception_probe_score=0.0,
                total_score=0.0,
                predicted_p_correct=round(p_corr, 4),
                explanation="Fixed linear/sequential baseline order.",
            )

        constrained = self._apply_coverage_constraints(candidates, state, seen)
        scored_rows = []
        max_eig = 1e-9

        for q in constrained:
            eig = self.compute_expected_information_gain(state, q.question_id)
            if eig > max_eig:
                max_eig = eig
            p_corr = self.kt.predict_correct(state, q.question_id)
            m_c = state.concept_mastery.get(q.concept_id, self.kt.bkt.get_params(q.concept_id).p_init)
            # Blend predictive Bernoulli entropy and concept mastery entropy
            unc = 0.55 * binary_entropy(p_corr) + 0.45 * binary_entropy(m_c)
            attempts = state.concept_attempts.get(q.concept_id, 0)
            cov = 1.0 / (1.0 + attempts * 1.5)
            misc_probe = self._misconception_probe_value(q, history)
            scored_rows.append((q, eig, unc, cov, misc_probe, p_corr))

        ranked_candidates: list[SelectionDecision] = []
        for q, eig, unc, cov, misc_probe, p_corr in scored_rows:
            norm_eig = eig / max_eig
            if strat == "uncertainty":
                total = 0.85 * unc + 0.15 * cov
                reason = (
                    f"Uncertainty sampling: P(correct)={p_corr:.2f}, combined entropy={unc:.2f} "
                    f"on {q.concept_name}."
                )
            else:
                total = (
                    self.eig_weight * norm_eig
                    + self.uncertainty_weight * unc
                    + self.misconception_weight * misc_probe
                    + self.constraints.coverage_bonus_weight * cov
                )
                reason = (
                    f"Active EIG ({eig:.3f} bits, norm={norm_eig:.2f}): predicted P(correct)={p_corr:.2f}, "
                    f"uncertainty={unc:.2f}, coverage={cov:.2f}, misconception_probe={misc_probe:.2f}."
                )

            ranked_candidates.append(
                SelectionDecision(
                    question=q,
                    strategy=strat,
                    expected_information_gain=round(eig, 5),
                    uncertainty_score=round(unc, 4),
                    coverage_score=round(cov, 4),
                    misconception_probe_score=round(misc_probe, 4),
                    total_score=round(total, 5),
                    predicted_p_correct=round(p_corr, 4),
                    explanation=reason,
                )
            )

        ranked_candidates.sort(key=lambda d: d.total_score, reverse=True)
        top_decision = ranked_candidates[0]
        projected = [
            {
                "question_id": d.question.question_id,
                "subject": d.question.subject,
                "concept_name": d.question.concept_name,
                "difficulty_b": round(self.kt.irt.get_item_params(d.question.question_id).difficulty, 2),
                "predicted_p_correct": d.predicted_p_correct,
                "expected_information_gain": d.expected_information_gain,
                "total_score": d.total_score,
                "selected": idx == 0,
            }
            for idx, d in enumerate(ranked_candidates[:3])
        ]
        return SelectionDecision(
            question=top_decision.question,
            strategy=top_decision.strategy,
            expected_information_gain=top_decision.expected_information_gain,
            uncertainty_score=top_decision.uncertainty_score,
            coverage_score=top_decision.coverage_score,
            misconception_probe_score=top_decision.misconception_probe_score,
            total_score=top_decision.total_score,
            predicted_p_correct=top_decision.predicted_p_correct,
            explanation=top_decision.explanation,
            projected_candidates=projected,
        )

"""Adaptive question selector supporting Hybrid, IRT-Fisher, BKT-Entropy, and Random strategies."""

from __future__ import annotations

import random
from dataclasses import dataclass

from app.config import SELECTOR_WEIGHTS
from app.data_loader import DiagnosticDataset, QuestionItem
from app.ml.bkt import BKTModel, binary_entropy
from app.ml.irt import IRT2PLModel
from app.ml.misconceptions import MisconceptionBelief, MisconceptionTracker


@dataclass
class SelectionResult:
    question: QuestionItem
    strategy: str
    total_score: float
    predicted_p_correct: float
    components: dict[str, float]
    probed_misconceptions: list[str]
    selection_reason: str


class AdaptiveQuestionSelector:
    """Selects the next highest-value diagnostic MCQ with full explanation."""

    def __init__(
        self,
        dataset: DiagnosticDataset,
        irt_model: IRT2PLModel,
        bkt_model: BKTModel,
        misc_tracker: MisconceptionTracker,
        weights: dict[str, float] | None = None,
    ) -> None:
        self.dataset = dataset
        self.irt = irt_model
        self.bkt = bkt_model
        self.misc_tracker = misc_tracker
        self.weights = weights or dict(SELECTOR_WEIGHTS)

    def select_next(
        self,
        *,
        theta: float,
        concept_mastery: dict[str, float],
        concept_attempts: dict[str, int],
        answered_ids: set[str],
        beliefs: dict[str, MisconceptionBelief],
        subject_filter: str | None = None,
        strategy: str = "hybrid",
        seed: int | None = None,
    ) -> SelectionResult | None:
        candidates = [
            q for q in self.dataset.questions
            if q.question_id not in answered_ids
            and (not subject_filter or subject_filter == "All Subjects" or q.subject == subject_filter)
        ]
        if not candidates:
            return None

        strategy = strategy.lower()
        if strategy == "random":
            rng = random.Random(seed) if seed is not None else random
            chosen = rng.choice(candidates)
            p_corr = self.irt.predict_proba(theta, chosen.question_id)
            return SelectionResult(
                question=chosen,
                strategy="random",
                total_score=0.5,
                predicted_p_correct=round(p_corr, 3),
                components={
                    "fisher_info": round(self.irt.fisher_information(theta, chosen.question_id), 3),
                    "bkt_entropy": round(binary_entropy(concept_mastery.get(chosen.concept_id, 0.35)), 3),
                    "misconception_probe": 0.0,
                    "coverage_bonus": 0.0,
                },
                probed_misconceptions=[],
                selection_reason="Random baseline selection (uniformly sampled from remaining unanswered questions).",
            )

        # Compute raw components across candidates for fair min-max/scale normalization
        raw_rows = []
        max_info = 1e-6
        for q in candidates:
            info = self.irt.fisher_information(theta, q.question_id)
            if info > max_info:
                max_info = info
            p_mastery = concept_mastery.get(q.concept_id, self.bkt.default_params.p_init)
            ent = binary_entropy(p_mastery)
            probe, probed_ids = self.misc_tracker.probe_score(q, beliefs)
            attempts = concept_attempts.get(q.concept_id, 0)
            coverage = 1.0 / (1.0 + attempts * 1.4)
            p_corr = self.irt.predict_proba(theta, q.question_id)
            raw_rows.append((q, info, ent, probe, coverage, probed_ids, p_corr))

        best_result: SelectionResult | None = None
        for q, info, ent, probe, coverage, probed_ids, p_corr in raw_rows:
            norm_info = info / max_info
            if strategy == "irt":
                total = norm_info
            elif strategy == "bkt":
                total = 0.75 * ent + 0.25 * coverage
            else:
                total = (
                    self.weights["fisher_info"] * norm_info
                    + self.weights["bkt_entropy"] * ent
                    + self.weights["misconception_probe"] * probe
                    + self.weights["coverage_bonus"] * coverage
                )
            # Tiny deterministic tie-breaker favoring unassessed concepts and higher discrimination
            item_disc = self.irt.get_item_params(q.question_id).discrimination
            total_with_tie = total + 1e-4 * item_disc

            if best_result is None or total_with_tie > best_result.total_score:
                reason = self._build_reason(
                    strategy=strategy,
                    question=q,
                    p_corr=p_corr,
                    norm_info=norm_info,
                    ent=ent,
                    probe=probe,
                    attempts=concept_attempts.get(q.concept_id, 0),
                    probed_ids=probed_ids,
                    beliefs=beliefs,
                )
                best_result = SelectionResult(
                    question=q,
                    strategy=strategy,
                    total_score=round(total_with_tie, 4),
                    predicted_p_correct=round(p_corr, 3),
                    components={
                        "fisher_info": round(norm_info, 3),
                        "bkt_entropy": round(ent, 3),
                        "misconception_probe": round(probe, 3),
                        "coverage_bonus": round(coverage, 3),
                    },
                    probed_misconceptions=probed_ids,
                    selection_reason=reason,
                )
        return best_result

    @staticmethod
    def _build_reason(
        *,
        strategy: str,
        question: QuestionItem,
        p_corr: float,
        norm_info: float,
        ent: float,
        probe: float,
        attempts: int,
        probed_ids: list[str],
        beliefs: dict[str, MisconceptionBelief],
    ) -> str:
        if strategy == "irt":
            return (
                f"IRT Fisher Information peak ({norm_info:.2f}): calibrated difficulty puts predicted "
                f"success at {p_corr * 100:.0f}%, maximizing precision on your ability estimate."
            )
        if strategy == "bkt":
            return (
                f"BKT uncertainty target (entropy {ent:.2f}): '{question.concept_name}' has the "
                f"highest mastery uncertainty among remaining concepts."
            )

        highlights: list[str] = []
        if probed_ids:
            top_name = beliefs[probed_ids[0]].name if probed_ids[0] in beliefs else probed_ids[0]
            highlights.append(f"actively probes suspected misconception \"{top_name}\"")
        if norm_info >= 0.78:
            highlights.append(f"near optimal challenge ({p_corr * 100:.0f}% predicted success)")
        if ent >= 0.85:
            highlights.append(f"high mastery uncertainty in {question.concept_name}")
        if attempts == 0:
            highlights.append(f"expands diagnostic coverage into {question.subject}")

        if not highlights:
            highlights.append(
                f"best combined diagnostic information across {question.concept_name} ({p_corr * 100:.0f}% predicted success)"
            )
        return "Selected because it " + ", and ".join(highlights[:3]) + "."

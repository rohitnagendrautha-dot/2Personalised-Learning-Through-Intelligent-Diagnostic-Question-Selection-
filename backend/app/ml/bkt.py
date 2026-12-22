"""Per-concept Bayesian Knowledge Tracing (BKT) model."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.config import BKT_P_GUESS, BKT_P_INIT, BKT_P_LEARN, BKT_P_SLIP


@dataclass
class BKTParams:
    p_init: float = BKT_P_INIT
    p_learn: float = BKT_P_LEARN
    p_slip: float = BKT_P_SLIP
    p_guess: float = BKT_P_GUESS


def binary_entropy(p: float) -> float:
    """Normalized Bernoulli entropy in [0, 1], peaking at p = 0.5."""
    p_clamped = max(1e-6, min(1.0 - 1e-6, p))
    return -(p_clamped * math.log2(p_clamped) + (1.0 - p_clamped) * math.log2(1.0 - p_clamped))


class BKTModel:
    """Maintains and updates per-concept mastery probabilities."""

    def __init__(self, default_params: BKTParams | None = None) -> None:
        self.default_params = default_params or BKTParams()

    def update(self, prior_mastery: float, is_correct: bool, params: BKTParams | None = None) -> float:
        """Apply one exact Bayesian BKT update + transition step."""
        cfg = params or self.default_params
        p_l = max(0.01, min(0.99, prior_mastery))

        if is_correct:
            num = p_l * (1.0 - cfg.p_slip)
            den = num + (1.0 - p_l) * cfg.p_guess
        else:
            num = p_l * cfg.p_slip
            den = num + (1.0 - p_l) * (1.0 - cfg.p_guess)

        posterior = num / den if den > 1e-9 else p_l
        # Learning transition opportunity after answering/seeing feedback
        updated = posterior + (1.0 - posterior) * cfg.p_learn
        return round(max(0.01, min(0.99, updated)), 4)

    def replay(self, observations: list[tuple[str, int]], concept_ids: list[str]) -> dict[str, float]:
        """Recompute mastery map for all concepts from ordered (concept_id, is_correct) pairs."""
        mastery = {cid: self.default_params.p_init for cid in concept_ids}
        for cid, is_correct in observations:
            prior = mastery.get(cid, self.default_params.p_init)
            mastery[cid] = self.update(prior, bool(is_correct))
        return mastery

    @staticmethod
    def status_label(mastery: float, attempts: int = 0) -> str:
        if attempts == 0:
            return "Not Assessed"
        if mastery >= 0.78:
            return "Mastered"
        if mastery >= 0.50:
            return "Developing"
        return "Needs Support"

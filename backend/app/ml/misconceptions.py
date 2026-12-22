"""Distractor-aware Bayesian misconception tracker (inspired by NeurIPS 2020 Task 2)."""

from __future__ import annotations

from dataclasses import dataclass

from app.data_loader import DiagnosticDataset, QuestionItem


@dataclass
class MisconceptionBelief:
    misconception_id: str
    name: str
    category: str
    remediation: str
    alpha: float            # evidence supporting misconception presence
    beta: float             # evidence against misconception presence
    times_triggered: int
    times_avoided: int

    @property
    def posterior_prob(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    @property
    def status(self) -> str:
        if self.times_triggered >= 2 and self.posterior_prob >= 0.55:
            return "confirmed"
        if self.times_triggered >= 1 and self.posterior_prob >= 0.35:
            return "suspected"
        if self.times_avoided >= 2 and self.times_triggered == 0:
            return "cleared"
        return "monitoring"


class MisconceptionTracker:
    """Computes cohort priors and tracks individual student misconception beliefs."""

    def __init__(self, dataset: DiagnosticDataset) -> None:
        self.dataset = dataset
        self.cohort_counts: dict[str, int] = {}
        self.cohort_rates: dict[str, float] = {}
        self._fit_priors()

    def _fit_priors(self) -> None:
        exposure: dict[str, int] = {mid: 0 for mid in self.dataset.misconceptions}
        triggers: dict[str, int] = {mid: 0 for mid in self.dataset.misconceptions}

        for r in self.dataset.responses:
            q = self.dataset.questions_by_id.get(r.question_id)
            if not q:
                continue
            unique_misc_on_q = {m.misconception_id for m in q.misconception_map.values()}
            for mid in unique_misc_on_q:
                exposure[mid] = exposure.get(mid, 0) + 1
            if not r.is_correct and r.misconception_id:
                triggers[r.misconception_id] = triggers.get(r.misconception_id, 0) + 1

        self.cohort_counts = triggers
        self.cohort_rates = {
            mid: round((triggers[mid] + 1.0) / (exposure[mid] + 6.0), 4)
            for mid in exposure
        }

    def infer_student_beliefs(
        self,
        responses: list[tuple[str, str, int]],
    ) -> dict[str, MisconceptionBelief]:
        """Compute Beta posterior belief for each misconception from student history.

        responses: list of (question_id, selected_option, is_correct)
        """
        beliefs: dict[str, MisconceptionBelief] = {}
        for mid, info in self.dataset.misconceptions.items():
            # Mildly informative cohort prior (strength = 3 pseudo-observations)
            prior_rate = max(0.08, min(0.45, self.cohort_rates.get(mid, 0.16)))
            alpha0 = prior_rate * 3.0
            beta0 = (1.0 - prior_rate) * 3.0
            beliefs[mid] = MisconceptionBelief(
                misconception_id=mid,
                name=info.name,
                category=info.category,
                remediation=info.remediation,
                alpha=alpha0,
                beta=beta0,
                times_triggered=0,
                times_avoided=0,
            )

        for qid, selected_opt, is_correct in responses:
            q = self.dataset.questions_by_id.get(qid)
            if not q:
                continue
            present_misc = {m.misconception_id for m in q.misconception_map.values()}
            if is_correct:
                for mid in present_misc:
                    if mid in beliefs:
                        beliefs[mid].beta += 0.9
                        beliefs[mid].times_avoided += 1
            else:
                chosen_info = q.misconception_map.get(selected_opt.upper())
                chosen_mid = chosen_info.misconception_id if chosen_info else None
                for mid in present_misc:
                    if mid not in beliefs:
                        continue
                    if mid == chosen_mid:
                        beliefs[mid].alpha += 2.2
                        beliefs[mid].times_triggered += 1
                    else:
                        beliefs[mid].beta += 0.35
        return beliefs

    def probe_score(self, question: QuestionItem, beliefs: dict[str, MisconceptionBelief]) -> tuple[float, list[str]]:
        """Score how well a question probes the student's currently suspected misconceptions.

        Returns (score in [0, 1], list of probed misconception IDs).
        """
        present_misc = sorted({m.misconception_id for m in question.misconception_map.values()})
        if not present_misc:
            return 0.0, []

        probed_ids: list[str] = []
        raw = 0.0
        for mid in present_misc:
            b = beliefs.get(mid)
            if not b:
                continue
            p = b.posterior_prob
            # Highest probe value for suspected (triggered once, not yet confirmed/resolved)
            if b.status == "suspected":
                raw += 0.85 + 0.15 * p
                probed_ids.append(mid)
            elif b.status == "confirmed" and b.times_triggered < 3:
                raw += 0.50 * p
                probed_ids.append(mid)
            elif b.times_avoided == 0 and b.times_triggered == 0:
                # Active exploration: reward exposing previously untested, cohort-prevalent misconceptions
                raw += 0.28 + 0.55 * self.cohort_rates.get(mid, 0.15)
        return min(1.0, raw / 1.15), probed_ids

    def top_detected(
        self,
        beliefs: dict[str, MisconceptionBelief],
        limit: int = 6,
    ) -> list[dict[str, object]]:
        ranked = [
            b for b in beliefs.values()
            if b.times_triggered > 0
        ]
        ranked.sort(key=lambda b: (b.status == "confirmed", b.times_triggered, b.posterior_prob), reverse=True)
        return [
            {
                "misconception_id": b.misconception_id,
                "name": b.name,
                "category": b.category,
                "remediation": b.remediation,
                "confidence": round(b.posterior_prob, 3),
                "times_triggered": b.times_triggered,
                "times_avoided": b.times_avoided,
                "status": b.status,
            }
            for b in ranked[:limit]
        ]

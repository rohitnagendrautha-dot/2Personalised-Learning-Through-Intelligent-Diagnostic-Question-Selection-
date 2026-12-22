"""Joint correctness and distractor/misconception probability predictor.

Combines three complementary signals (inspired by NeurIPS 2020 Task 2):
1. Historical distractor response priors (Dirichlet/Laplace smoothed per question).
2. Student-specific latent misconception posteriors inferred from prior wrong choices.
3. Lightweight lexical & metadata similarity between option text/metadata and the
   student's previously triggered misconceptions (enabling cold-start generalization).
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from ml.data_loader import DiagnosticDataset, OPTION_KEYS, QuestionRecord, ResponseRecord
from ml.knowledge_tracing import KnowledgeTracer, StudentKnowledgeState

STOPWORDS = {
    "the", "and", "for", "with", "that", "from", "what", "which", "option",
    "when", "into", "both", "than", "then", "this", "have", "your", "only",
}


def _tokenize(text: str) -> Counter[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return Counter(t for t in tokens if len(t) >= 2 and t not in STOPWORDS)


def _cosine_similarity(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    return dot / (norm_a * norm_b) if (norm_a > 0 and norm_b > 0) else 0.0


@dataclass(frozen=True)
class MisconceptionPrediction:
    """Ranked probability estimate for a single misconception."""

    misconception_id: str
    name: str
    category: str
    probability: float
    remediation: str


@dataclass(frozen=True)
class DistractorPrediction:
    """Joint correctness, full A-D probability distribution, and misconception ranking."""

    question_id: str
    correct_option: str
    p_correct: float
    option_probabilities: dict[str, float]
    distractor_probabilities: dict[str, float]  # conditioned on being incorrect (sums to 1)
    top_misconceptions: list[MisconceptionPrediction]


class MisconceptionDetector:
    """Predicts answer correctness and likely distractor/misconception probabilities."""

    def __init__(
        self,
        smoothing_alpha: float = 1.5,
        history_boost: float = 2.4,
        text_metadata_weight: float = 0.85,
    ) -> None:
        self.smoothing_alpha = smoothing_alpha
        self.history_boost = history_boost
        self.text_metadata_weight = text_metadata_weight

        self.dataset: DiagnosticDataset | None = None
        self.knowledge_tracer: KnowledgeTracer | None = None
        self.question_option_counts: dict[str, Counter[str]] = {}
        self.question_wrong_counts: dict[str, int] = {}
        self.global_misc_rates: dict[str, float] = {}
        self.option_vectors: dict[tuple[str, str], Counter[str]] = {}
        self.misc_vectors: dict[str, Counter[str]] = {}

    def fit(
        self,
        dataset: DiagnosticDataset,
        responses: list[ResponseRecord] | None = None,
        knowledge_tracer: KnowledgeTracer | None = None,
    ) -> "MisconceptionDetector":
        """Fit historical distractor statistics and precompute option/metadata token vectors."""
        self.dataset = dataset
        self.knowledge_tracer = knowledge_tracer
        train_responses = responses if responses is not None else dataset.responses

        self.question_option_counts = {q.question_id: Counter() for q in dataset.questions}
        self.question_wrong_counts = {q.question_id: 0 for q in dataset.questions}
        misc_exposure: Counter[str] = Counter()
        misc_triggers: Counter[str] = Counter()

        for r in train_responses:
            q = dataset.questions_by_id.get(r.question_id)
            if q is None:
                continue
            self.question_option_counts[q.question_id][r.selected_option] += 1
            for m in q.misconception_map.values():
                misc_exposure[m.misconception_id] += 1
            if not r.is_correct:
                self.question_wrong_counts[q.question_id] += 1
                mid = r.misconception_id
                if not mid and r.selected_option in q.misconception_map:
                    mid = q.misconception_map[r.selected_option].misconception_id
                if mid:
                    misc_triggers[mid] += 1

        self.global_misc_rates = {
            mid: (misc_triggers[mid] + 1.0) / (misc_exposure[mid] + 6.0)
            for mid in dataset.misconceptions
        }

        # Precompute lexical + metadata vectors for every distractor option and misconception
        self.option_vectors = {}
        self.misc_vectors = {}
        for mid, info in dataset.misconceptions.items():
            meta_text = f"{info.category} {info.name} {info.remediation} {' '.join(info.keywords)}"
            self.misc_vectors[mid] = _tokenize(meta_text)

        for q in dataset.questions:
            for opt, m_info in q.misconception_map.items():
                opt_text = (
                    f"{q.subject} {q.concept_name} {q.options[opt]} "
                    f"{m_info.category} {m_info.name}"
                )
                self.option_vectors[(q.question_id, opt)] = _tokenize(opt_text)

        return self

    def infer_student_misconception_profile(
        self,
        student_history: list[ResponseRecord],
    ) -> dict[str, float]:
        """Estimate student-specific Beta posterior probability for each misconception."""
        assert self.dataset is not None, "Call fit() first."
        alpha: dict[str, float] = {}
        beta: dict[str, float] = {}
        for mid in self.dataset.misconceptions:
            prior = max(0.08, min(0.45, self.global_misc_rates.get(mid, 0.16)))
            alpha[mid] = prior * 3.0
            beta[mid] = (1.0 - prior) * 3.0

        for r in student_history:
            q = self.dataset.questions_by_id.get(r.question_id)
            if q is None:
                continue
            present = {m.misconception_id for m in q.misconception_map.values()}
            if r.is_correct:
                for mid in present:
                    if mid in beta:
                        beta[mid] += 0.9
            else:
                chosen_mid = r.misconception_id or (
                    q.misconception_map[r.selected_option].misconception_id
                    if r.selected_option in q.misconception_map
                    else ""
                )
                for mid in present:
                    if mid not in alpha:
                        continue
                    if mid == chosen_mid:
                        alpha[mid] += 2.2
                    else:
                        beta[mid] += 0.35

        return {mid: alpha[mid] / (alpha[mid] + beta[mid]) for mid in alpha}

    def _student_error_text_vector(self, student_history: list[ResponseRecord]) -> Counter[str]:
        """Aggregate token profile from option text & metadata of student's past errors."""
        assert self.dataset is not None
        profile: Counter[str] = Counter()
        for r in student_history:
            if r.is_correct:
                continue
            vec = self.option_vectors.get((r.question_id, r.selected_option))
            if vec:
                profile.update(vec)
        return profile

    def _predict_correctness_fallback(
        self,
        question: QuestionRecord,
        student_history: list[ResponseRecord],
    ) -> float:
        """Empirical accuracy fallback if no :class:`KnowledgeTracer` was supplied."""
        counts = self.question_option_counts.get(question.question_id, Counter())
        total = sum(counts.values())
        q_acc = (counts.get(question.correct_option, 0) + 1.5) / (total + 3.0)
        if not student_history:
            return q_acc
        stu_acc = (sum(r.is_correct for r in student_history) + 1.5) / (len(student_history) + 3.0)
        # Blend in log-odds space
        logit_q = math.log(max(q_acc, 1e-4) / max(1.0 - q_acc, 1e-4))
        logit_s = math.log(max(stu_acc, 1e-4) / max(1.0 - stu_acc, 1e-4))
        z = max(-8.0, min(8.0, 0.55 * logit_q + 0.65 * logit_s))
        return 1.0 / (1.0 + math.exp(-z))

    def predict_question(
        self,
        question_id: str,
        student_history: list[ResponseRecord] | None = None,
        knowledge_state: StudentKnowledgeState | None = None,
    ) -> DistractorPrediction:
        """Predict correctness, full A-D option distribution, and ranked misconceptions."""
        assert self.dataset is not None, "Call fit() before predicting."
        q = self.dataset.questions_by_id[question_id]
        history = student_history or []

        # 1. Answer correctness probability P(correct)
        if self.knowledge_tracer is not None and knowledge_state is not None:
            p_correct = self.knowledge_tracer.predict_correct(knowledge_state, question_id)
        else:
            p_correct = self._predict_correctness_fallback(q, history)
        p_correct = max(0.01, min(0.99, p_correct))

        # 2. Conditional distractor distribution P(opt | wrong)
        counts = self.question_option_counts.get(question_id, Counter())
        wrong_total = self.question_wrong_counts.get(question_id, 0)
        misc_profile = self.infer_student_misconception_profile(history)
        error_text_vec = self._student_error_text_vector(history)

        wrong_opts = list(q.distractor_options)
        raw_weights: dict[str, float] = {}
        for opt in wrong_opts:
            # Historical smoothed rate for this distractor
            emp_p = (counts.get(opt, 0) + self.smoothing_alpha) / (
                wrong_total + self.smoothing_alpha * len(wrong_opts)
            )
            m_info = q.misconception_map.get(opt)
            if m_info is not None:
                mid = m_info.misconception_id
                stu_misc_p = misc_profile.get(mid, self.global_misc_rates.get(mid, 0.16))
                global_p = max(0.05, self.global_misc_rates.get(mid, 0.16))
                # Multiplicative lift when student history supports this misconception
                misc_factor = math.pow(max(stu_misc_p / global_p, 0.25), 0.7 * self.history_boost / 2.0)
                opt_vec = self.option_vectors.get((question_id, opt), Counter())
                text_sim = _cosine_similarity(error_text_vec, opt_vec) if error_text_vec else 0.0
                text_factor = 1.0 + self.text_metadata_weight * text_sim
            else:
                misc_factor = 1.0
                text_factor = 1.0
            raw_weights[opt] = max(1e-6, emp_p * misc_factor * text_factor)

        w_sum = sum(raw_weights.values())
        cond_distractor_probs = {opt: raw_weights[opt] / w_sum for opt in wrong_opts}

        # 3. Full 4-way distribution across A-D summing to 1.0
        p_wrong = 1.0 - p_correct
        option_probs: dict[str, float] = {}
        for opt in OPTION_KEYS:
            if opt == q.correct_option:
                option_probs[opt] = p_correct
            else:
                option_probs[opt] = p_wrong * cond_distractor_probs[opt]

        # 4. Aggregate probabilities by misconception ID (two distractors may share one code)
        misc_probs: dict[str, float] = defaultdict(float)
        for opt in wrong_opts:
            m_info = q.misconception_map.get(opt)
            if m_info is not None:
                misc_probs[m_info.misconception_id] += option_probs[opt]

        ranked_misc = [
            MisconceptionPrediction(
                misconception_id=mid,
                name=self.dataset.misconceptions[mid].name,
                category=self.dataset.misconceptions[mid].category,
                probability=round(prob, 4),
                remediation=self.dataset.misconceptions[mid].remediation,
            )
            for mid, prob in sorted(misc_probs.items(), key=lambda kv: kv[1], reverse=True)
        ]

        return DistractorPrediction(
            question_id=q.question_id,
            correct_option=q.correct_option,
            p_correct=round(p_correct, 4),
            option_probabilities={opt: round(option_probs[opt], 4) for opt in OPTION_KEYS},
            distractor_probabilities={opt: round(cond_distractor_probs[opt], 4) for opt in wrong_opts},
            top_misconceptions=ranked_misc,
        )

    def predict_batch(
        self,
        question_ids: list[str],
        student_history: list[ResponseRecord] | None = None,
        knowledge_state: StudentKnowledgeState | None = None,
    ) -> list[DistractorPrediction]:
        return [
            self.predict_question(qid, student_history=student_history, knowledge_state=knowledge_state)
            for qid in question_ids
        ]

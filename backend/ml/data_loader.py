"""Data loading and synthetic caching for Eedi / NeurIPS 2020 diagnostic datasets.

Loading precedence in :func:`load_dataset`:
1. If real NeurIPS 2020 Education Challenge (Eedi) CSVs exist in ``raw_dir``
   (``train_task_1_2.csv``, ``question_metadata_task_1_2.csv``, ``subject_metadata.csv``),
   parse and return them (optionally bounded by ``max_questions`` / ``max_responses``).
2. Otherwise, if canonical CSV files exist in ``data_dir``
   (``sample_eedi_mini.csv`` and ``sample_student_responses.csv``), load and validate them.
3. Otherwise, generate a reproducible synthetic diagnostic dataset with rich distractor
   misconception mappings, cache it to ``cache_dir``, and return it.
"""

from __future__ import annotations

import ast
import csv
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_RAW_DIR = DEFAULT_DATA_DIR / "raw"
DEFAULT_CACHE_DIR = DEFAULT_DATA_DIR / "cache"
DEFAULT_QUESTIONS_FILENAME = "sample_eedi_mini.csv"
DEFAULT_RESPONSES_FILENAME = "sample_student_responses.csv"

OPTION_KEYS = ("A", "B", "C", "D")
EEDI_ANSWER_MAP = {"1": "A", "2": "B", "3": "C", "4": "D"}


@dataclass(frozen=True)
class MisconceptionRecord:
    """Metadata describing a specific student misconception tied to wrong options."""

    misconception_id: str
    name: str
    category: str
    remediation: str
    keywords: tuple[str, ...] = ()


@dataclass
class QuestionRecord:
    """Canonical representation of a 4-option diagnostic MCQ item."""

    question_id: str
    subject: str
    concept_id: str
    concept_name: str
    question_text: str
    options: dict[str, str]
    correct_option: str
    explanation: str
    misconception_map: dict[str, MisconceptionRecord]
    track: str = "General"
    difficulty_prior: float = 0.0
    discrimination_prior: float = 1.3
    historical_summary: dict[str, Any] = field(default_factory=dict)

    @property
    def distractor_options(self) -> tuple[str, ...]:
        return tuple(opt for opt in OPTION_KEYS if opt != self.correct_option)


@dataclass(frozen=True)
class ResponseRecord:
    """Single historical or live student response event."""

    student_id: str
    question_id: str
    selected_option: str
    is_correct: int
    misconception_id: str
    response_time_ms: int
    timestamp: str


@dataclass
class DiagnosticDataset:
    """Container holding questions, responses, concept hierarchy, and misconceptions."""

    questions: list[QuestionRecord]
    questions_by_id: dict[str, QuestionRecord]
    responses: list[ResponseRecord]
    concepts: dict[str, dict[str, Any]]
    misconceptions: dict[str, MisconceptionRecord]
    subjects: list[str]
    source: str  # "eedi_raw" | "canonical_csv" | "synthetic_cache" | "synthetic_generated"
    tracks: list[str] = field(default_factory=list)
    track_subjects: dict[str, list[str]] = field(default_factory=dict)

    def get_question(self, question_id: str) -> QuestionRecord:
        return self.questions_by_id[question_id]

    def get_concept_questions(self, concept_id: str) -> list[QuestionRecord]:
        return [q for q in self.questions if q.concept_id == concept_id]

    def summary(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "questions": len(self.questions),
            "responses": len(self.responses),
            "students": len({r.student_id for r in self.responses}),
            "concepts": len(self.concepts),
            "subjects": len(self.subjects),
            "misconceptions": len(self.misconceptions),
        }


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _extract_keywords(text: str) -> tuple[str, ...]:
    tokens = []
    for raw in text.lower().replace("/", " ").replace("-", " ").replace("_", " ").split():
        cleaned = "".join(ch for ch in raw if ch.isalnum())
        if len(cleaned) >= 4:
            tokens.append(cleaned)
    return tuple(dict.fromkeys(tokens))[:8]


def _has_real_eedi_files(raw_dir: Path) -> bool:
    required = (
        "train_task_1_2.csv",
        "question_metadata_task_1_2.csv",
        "subject_metadata.csv",
    )
    return all((raw_dir / name).is_file() for name in required)


def _parse_subject_id_list(raw: str) -> list[int]:
    try:
        parsed = ast.literal_eval(raw)
        if isinstance(parsed, list):
            return [int(v) for v in parsed]
    except (ValueError, SyntaxError):
        pass
    return []


def _load_real_eedi_dataset(
    raw_dir: Path,
    max_questions: int = 120,
    max_responses: int = 15000,
    max_responses_per_question: int = 300,
) -> DiagnosticDataset:
    """Load real NeurIPS 2020 Education Challenge (Eedi) CSVs from ``raw_dir``."""
    subject_names: dict[int, str] = {}
    with (raw_dir / "subject_metadata.csv").open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            subject_names[int(row["SubjectId"])] = row["Name"].strip()

    q_subjects: dict[str, list[int]] = {}
    with (raw_dir / "question_metadata_task_1_2.csv").open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            qid = row["QuestionId"].strip()
            q_subjects[qid] = _parse_subject_id_list(row.get("SubjectId", "[]"))

    q_counts: Counter[str] = Counter()
    q_correct: dict[str, str] = {}
    buffered_by_q: dict[str, list[dict[str, str]]] = defaultdict(list)

    with (raw_dir / "train_task_1_2.csv").open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            qid = row["QuestionId"].strip()
            ans = EEDI_ANSWER_MAP.get((row.get("AnswerValue") or "").strip())
            corr = EEDI_ANSWER_MAP.get((row.get("CorrectAnswer") or "").strip())
            if not ans or not corr:
                continue
            q_correct.setdefault(qid, corr)
            q_counts[qid] += 1
            if len(buffered_by_q[qid]) < max_responses_per_question:
                buffered_by_q[qid].append(row)

    selected_qids = [qid for qid, _ in q_counts.most_common(max_questions)]

    questions: list[QuestionRecord] = []
    questions_by_id: dict[str, QuestionRecord] = {}
    concepts: dict[str, dict[str, Any]] = {}
    misconceptions: dict[str, MisconceptionRecord] = {}
    subjects_set: set[str] = set()
    responses: list[ResponseRecord] = []

    for qid in selected_qids:
        sids = q_subjects.get(qid, [])
        subject_name = subject_names.get(sids[0], "Mathematics") if sids else "Mathematics"
        concept_sid = sids[-1] if sids else (sids[0] if sids else 0)
        concept_name = subject_names.get(concept_sid, subject_name)
        concept_id = f"C-EEDI-{concept_sid}"
        canonical_qid = f"EEDI-{qid}"
        correct_opt = q_correct[qid]

        rows = buffered_by_q[qid]
        attempts = len(rows)
        correct_count = sum(int(r["IsCorrect"]) for r in rows) if rows else 0
        acc = correct_count / attempts if attempts else 0.5
        option_counts = Counter(EEDI_ANSWER_MAP[r["AnswerValue"].strip()] for r in rows)

        misc_map: dict[str, MisconceptionRecord] = {}
        for opt in OPTION_KEYS:
            if opt == correct_opt:
                continue
            mid = f"M-EEDI-{qid}-{opt}"
            rec = MisconceptionRecord(
                misconception_id=mid,
                name=f"Distractor pattern {opt} on {concept_name}",
                category=subject_name,
                remediation=f"Review the common reasoning error leading to option {opt} in {concept_name}.",
                keywords=_extract_keywords(f"{subject_name} {concept_name} option {opt}"),
            )
            misc_map[opt] = rec
            misconceptions[mid] = rec

        q_rec = QuestionRecord(
            question_id=canonical_qid,
            subject=subject_name,
            concept_id=concept_id,
            concept_name=concept_name,
            question_text=f"Eedi diagnostic item #{qid} ({concept_name})",
            options={opt: f"Option {opt} ({concept_name})" for opt in OPTION_KEYS},
            correct_option=correct_opt,
            explanation=f"Correct option is {correct_opt}. Consult Eedi item #{qid} teacher notes.",
            misconception_map=misc_map,
            difficulty_prior=round(max(-2.5, min(2.5, (0.5 - acc) * 4.0)), 3),
            discrimination_prior=1.35,
            historical_summary={
                "attempts": attempts,
                "accuracy": round(acc, 4),
                "option_counts": {opt: option_counts.get(opt, 0) for opt in OPTION_KEYS},
            },
        )
        questions.append(q_rec)
        questions_by_id[canonical_qid] = q_rec
        subjects_set.add(subject_name)
        if concept_id not in concepts:
            concepts[concept_id] = {
                "concept_id": concept_id,
                "concept_name": concept_name,
                "subject": subject_name,
                "question_ids": [],
                "misconception_ids": set(),
            }
        concepts[concept_id]["question_ids"].append(canonical_qid)
        concepts[concept_id]["misconception_ids"].update(m.misconception_id for m in misc_map.values())

        for r in rows:
            if len(responses) >= max_responses:
                break
            sel = EEDI_ANSWER_MAP[r["AnswerValue"].strip()]
            is_corr = int(r["IsCorrect"])
            responses.append(
                ResponseRecord(
                    student_id=f"eedi-{r['UserId'].strip()}",
                    question_id=canonical_qid,
                    selected_option=sel,
                    is_correct=is_corr,
                    misconception_id="" if is_corr else f"M-EEDI-{qid}-{sel}",
                    response_time_ms=15000,
                    timestamp="",
                )
            )

    for c in concepts.values():
        c["question_count"] = len(c["question_ids"])
        c["misconception_ids"] = sorted(c["misconception_ids"])

    return DiagnosticDataset(
        questions=questions,
        questions_by_id=questions_by_id,
        responses=responses,
        concepts=concepts,
        misconceptions=misconceptions,
        subjects=sorted(subjects_set),
        source="eedi_raw",
        tracks=["General"],
        track_subjects={"General": sorted(subjects_set)},
    )


def _load_canonical_csv(
    questions_path: Path,
    responses_path: Path,
    source: str = "canonical_csv",
) -> DiagnosticDataset:
    """Load canonical question and response CSV files into a :class:`DiagnosticDataset`."""
    questions: list[QuestionRecord] = []
    questions_by_id: dict[str, QuestionRecord] = {}
    concepts: dict[str, dict[str, Any]] = {}
    misconceptions: dict[str, MisconceptionRecord] = {}
    subjects_set: set[str] = set()
    track_subjects_map: dict[str, set[str]] = defaultdict(set)

    with questions_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            qid = row["question_id"].strip()
            correct = row["correct_option"].strip().upper()
            options = {
                "A": row["option_a"].strip(),
                "B": row["option_b"].strip(),
                "C": row["option_c"].strip(),
                "D": row["option_d"].strip(),
            }
            raw_map = json.loads(row["misconception_map"])
            misc_map: dict[str, MisconceptionRecord] = {}
            for opt_key, meta in raw_map.items():
                opt = opt_key.strip().upper()
                if opt not in OPTION_KEYS or opt == correct:
                    continue
                mid = str(meta.get("misconception_id", f"M-{qid}-{opt}"))
                name = str(meta.get("name", "Conceptual error"))
                category = str(meta.get("category", row["subject"].strip()))
                remediation = str(meta.get("remediation", "Review the worked explanation carefully."))
                rec = MisconceptionRecord(
                    misconception_id=mid,
                    name=name,
                    category=category,
                    remediation=remediation,
                    keywords=_extract_keywords(f"{category} {name} {options[opt]}"),
                )
                misc_map[opt] = rec
                misconceptions[mid] = rec

            hist_summary: dict[str, Any] = {}
            if row.get("historical_response_summary"):
                try:
                    hist_summary = json.loads(row["historical_response_summary"])
                except json.JSONDecodeError:
                    hist_summary = {}

            track_val = (row.get("track") or "School Foundation").strip()
            q_rec = QuestionRecord(
                question_id=qid,
                track=track_val,
                subject=row["subject"].strip(),
                concept_id=row["concept_id"].strip(),
                concept_name=row["concept_name"].strip(),
                question_text=row["question_text"].strip(),
                options=options,
                correct_option=correct,
                explanation=(row.get("explanation") or "").strip(),
                misconception_map=misc_map,
                difficulty_prior=float(row.get("difficulty_prior") or 0.0),
                discrimination_prior=float(row.get("discrimination_prior") or 1.3),
                historical_summary=hist_summary,
            )
            questions.append(q_rec)
            questions_by_id[qid] = q_rec
            subjects_set.add(q_rec.subject)
            track_subjects_map[track_val].add(q_rec.subject)
            if q_rec.concept_id not in concepts:
                concepts[q_rec.concept_id] = {
                    "concept_id": q_rec.concept_id,
                    "concept_name": q_rec.concept_name,
                    "subject": q_rec.subject,
                    "track": track_val,
                    "question_ids": [],
                    "misconception_ids": set(),
                }
            concepts[q_rec.concept_id]["question_ids"].append(qid)
            concepts[q_rec.concept_id]["misconception_ids"].update(
                m.misconception_id for m in misc_map.values()
            )

    for c in concepts.values():
        c["question_count"] = len(c["question_ids"])
        c["misconception_ids"] = sorted(c["misconception_ids"])

    responses: list[ResponseRecord] = []
    if responses_path.is_file():
        with responses_path.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                qid = (row.get("question_id") or "").strip()
                if qid not in questions_by_id:
                    continue
                sel = (row.get("selected_option") or "").strip().upper()
                if sel not in OPTION_KEYS:
                    continue
                is_corr = int(row["is_correct"])
                misc_id = (row.get("misconception_id") or "").strip()
                if not is_corr and not misc_id:
                    m = questions_by_id[qid].misconception_map.get(sel)
                    misc_id = m.misconception_id if m else ""
                responses.append(
                    ResponseRecord(
                        student_id=(row.get("student_id") or "unknown").strip(),
                        question_id=qid,
                        selected_option=sel,
                        is_correct=1 if is_corr else 0,
                        misconception_id=misc_id,
                        response_time_ms=int(float(row.get("response_time_ms") or 15000)),
                        timestamp=(row.get("timestamp") or "").strip(),
                    )
                )

    ordered_tracks = sorted(track_subjects_map.keys())
    return DiagnosticDataset(
        questions=questions,
        questions_by_id=questions_by_id,
        responses=responses,
        concepts=concepts,
        misconceptions=misconceptions,
        subjects=sorted(subjects_set),
        source=source,
        tracks=ordered_tracks,
        track_subjects={t: sorted(track_subjects_map[t]) for t in ordered_tracks},
    )


def generate_and_cache_synthetic_dataset(
    cache_dir: Path = DEFAULT_CACHE_DIR,
    n_students: int = 80,
    n_questions_per_concept: int = 4,
    seed: int = 42,
) -> DiagnosticDataset:
    """Generate a realistic synthetic diagnostic dataset with misconceptions and cache as CSVs.

    The generated data mimics Eedi mathematics diagnostics with calibrated IRT item
    difficulties and latent student misconceptions that strongly govern distractor choice.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    questions_out = cache_dir / DEFAULT_QUESTIONS_FILENAME
    responses_out = cache_dir / DEFAULT_RESPONSES_FILENAME

    rng = random.Random(seed)
    blueprints = [
        (
            "Fractions & Decimals",
            "C-FRAC-ADD",
            "Adding & Subtracting Fractions",
            [
                ("M-FRAC-ADD-DENOM", "Adds numerators and denominators straight across", "Find a common denominator before adding."),
                ("M-FRAC-KEEP-DENOM", "Keeps larger denominator without scaling numerator", "Scale both numerator and denominator together."),
            ],
        ),
        (
            "Algebra & Equations",
            "C-ALG-LIN",
            "Solving Linear Equations",
            [
                ("M-ALG-OP-SAME", "Applies same operation instead of inverse", "Undo operations on both sides using inverses."),
                ("M-ALG-ORDER-INV", "Undoes multiplication before constant term", "Remove the constant term before dividing."),
            ],
        ),
        (
            "Ratios & Percentages",
            "C-PCT-REV",
            "Reverse Percentages",
            [
                ("M-PCT-OFF-NEW", "Applies percentage directly to final value", "Divide by the decimal multiplier instead of subtracting."),
                ("M-PCT-ADD-FIXED", "Treats percentage as a flat additive value", "Convert percent to a multiplier of the base."),
            ],
        ),
        (
            "Number & Geometry",
            "C-NUM-NEG",
            "Negative Number Operations",
            [
                ("M-NUM-NEG-SIGN", "Misapplies sign rule when subtracting negatives", "Subtracting a negative equals adding a positive."),
                ("M-NUM-NEG-MAG", "Adds magnitudes and keeps wrong sign", "Subtract magnitudes and keep the larger magnitude's sign."),
            ],
        ),
    ]

    all_misc_ids: list[str] = []
    raw_questions: list[dict[str, Any]] = []
    q_idx = 1

    for subj, cid, cname, misc_defs in blueprints:
        for m_id, _, _ in misc_defs:
            all_misc_ids.append(m_id)
        for j in range(n_questions_per_concept):
            qid = f"SYN-{q_idx:03d}"
            q_idx += 1
            correct_opt = OPTION_KEYS[(j + q_idx) % 4]
            diff = round(-1.2 + j * (2.4 / max(1, n_questions_per_concept - 1)), 2)
            disc = round(rng.uniform(1.1, 1.8), 2)
            base_val = 2 + j * 3
            options = {correct_opt: f"{base_val * 2} (exact)"}
            misc_map: dict[str, dict[str, str]] = {}
            wrong_opts = [opt for opt in OPTION_KEYS if opt != correct_opt]
            for k, opt in enumerate(wrong_opts):
                m_id, m_name, m_rem = misc_defs[k % len(misc_defs)]
                options[opt] = f"{base_val + k + 1} ({m_id.lower()})"
                misc_map[opt] = {
                    "misconception_id": m_id,
                    "name": m_name,
                    "category": subj,
                    "remediation": m_rem,
                }
            raw_questions.append(
                {
                    "question_id": qid,
                    "subject": subj,
                    "concept_id": cid,
                    "concept_name": cname,
                    "question_text": f"Diagnostic {cname} problem #{j + 1} (scale {base_val}).",
                    "option_a": options["A"],
                    "option_b": options["B"],
                    "option_c": options["C"],
                    "option_d": options["D"],
                    "correct_option": correct_opt,
                    "difficulty_prior": diff,
                    "discrimination_prior": disc,
                    "misconception_map": misc_map,
                    "explanation": f"Apply the standard {cname} rule to reach {options[correct_opt]}.",
                }
            )

    base_time = datetime(2026, 10, 1, 9, 0, tzinfo=timezone.utc)
    responses: list[dict[str, Any]] = []
    stats_by_q: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for s_idx in range(1, n_students + 1):
        sid = f"syn-stu-{s_idx:03d}"
        theta = max(-2.5, min(2.5, rng.gauss(0.0, 1.0)))
        latent_misc = set(rng.sample(all_misc_ids, k=2))
        chosen_qs = rng.sample(raw_questions, k=min(len(raw_questions), max(8, int(len(raw_questions) * 0.85))))
        for step, q in enumerate(chosen_qs):
            p_corr = _sigmoid(q["discrimination_prior"] * (theta - q["difficulty_prior"]))
            has_misc = any(m["misconception_id"] in latent_misc for m in q["misconception_map"].values())
            if has_misc:
                p_corr = max(0.08, p_corr * 0.6)
            is_corr = 1 if rng.random() < p_corr else 0
            if is_corr:
                sel = q["correct_option"]
                misc_id = ""
            else:
                w_opts = list(q["misconception_map"].keys())
                weights = [
                    4.0 if q["misconception_map"][o]["misconception_id"] in latent_misc else 1.0
                    for o in w_opts
                ]
                sel = rng.choices(w_opts, weights=weights, k=1)[0]
                misc_id = q["misconception_map"][sel]["misconception_id"]
            rec = {
                "student_id": sid,
                "question_id": q["question_id"],
                "selected_option": sel,
                "is_correct": is_corr,
                "misconception_id": misc_id,
                "response_time_ms": int(max(4000, rng.gauss(18000, 4500))),
                "timestamp": (base_time + timedelta(days=s_idx % 30, minutes=step * 2)).isoformat(),
            }
            responses.append(rec)
            stats_by_q[q["question_id"]].append(rec)

    with questions_out.open("w", encoding="utf-8", newline="") as f:
        fields = [
            "question_id",
            "subject",
            "concept_id",
            "concept_name",
            "question_text",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "correct_option",
            "difficulty_prior",
            "discrimination_prior",
            "misconception_map",
            "explanation",
            "historical_response_summary",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for q in raw_questions:
            q_rows = stats_by_q[q["question_id"]]
            attempts = len(q_rows)
            acc = sum(r["is_correct"] for r in q_rows) / attempts if attempts else 0.5
            row = dict(q)
            row["misconception_map"] = json.dumps(q["misconception_map"], ensure_ascii=False)
            row["historical_response_summary"] = json.dumps(
                {"attempts": attempts, "accuracy": round(acc, 4)}
            )
            writer.writerow(row)

    with responses_out.open("w", encoding="utf-8", newline="") as f:
        fields = [
            "student_id",
            "question_id",
            "selected_option",
            "is_correct",
            "misconception_id",
            "response_time_ms",
            "timestamp",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(responses)

    return _load_canonical_csv(questions_out, responses_out, source="synthetic_generated")


def load_dataset(
    data_dir: Path = DEFAULT_DATA_DIR,
    raw_dir: Path | None = None,
    cache_dir: Path | None = None,
    max_questions: int = 120,
    max_responses: int = 15000,
    seed: int = 42,
) -> DiagnosticDataset:
    """Load real Eedi CSVs if present, else canonical/cached CSVs, else generate & cache synthetic data."""
    resolved_raw = raw_dir if raw_dir is not None else (data_dir / "raw")
    resolved_cache = cache_dir if cache_dir is not None else (data_dir / "cache")

    if _has_real_eedi_files(resolved_raw):
        return _load_real_eedi_dataset(
            resolved_raw,
            max_questions=max_questions,
            max_responses=max_responses,
        )

    canonical_q = data_dir / DEFAULT_QUESTIONS_FILENAME
    canonical_r = data_dir / DEFAULT_RESPONSES_FILENAME
    if canonical_q.is_file() and canonical_r.is_file():
        return _load_canonical_csv(canonical_q, canonical_r, source="canonical_csv")

    cached_q = resolved_cache / DEFAULT_QUESTIONS_FILENAME
    cached_r = resolved_cache / DEFAULT_RESPONSES_FILENAME
    if cached_q.is_file() and cached_r.is_file():
        return _load_canonical_csv(cached_q, cached_r, source="synthetic_cache")

    return generate_and_cache_synthetic_dataset(cache_dir=resolved_cache, seed=seed)


def split_responses_by_student(
    responses: list[ResponseRecord],
    test_ratio: float = 0.2,
    seed: int = 42,
) -> tuple[list[ResponseRecord], list[ResponseRecord]]:
    """Create a per-student stratified train/test split of historical responses.

    Guarantees every student with at least 2 responses appears in both train and test,
    mirroring real warm-start knowledge tracing and distractor prediction evaluation.
    """
    rng = random.Random(seed)
    by_student: dict[str, list[ResponseRecord]] = defaultdict(list)
    for r in responses:
        by_student[r.student_id].append(r)

    train: list[ResponseRecord] = []
    test: list[ResponseRecord] = []
    for sid in sorted(by_student.keys()):
        rows = list(by_student[sid])
        rng.shuffle(rows)
        if len(rows) < 2:
            train.extend(rows)
            continue
        n_test = max(1, int(round(len(rows) * test_ratio)))
        n_test = min(len(rows) - 1, n_test)
        test.extend(rows[:n_test])
        train.extend(rows[n_test:])
    return train, test

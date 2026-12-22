"""CSV dataset loader, validator, and in-memory catalog structures."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import QUESTIONS_CSV, RESPONSES_CSV


@dataclass(frozen=True)
class MisconceptionInfo:
    misconception_id: str
    name: str
    category: str
    remediation: str


@dataclass
class QuestionItem:
    question_id: str
    subject: str
    concept_id: str
    concept_name: str
    question_text: str
    options: dict[str, str]
    correct_option: str
    explanation: str
    misconception_map: dict[str, MisconceptionInfo]
    track: str = "School Foundation"
    difficulty_prior: float = 0.0
    discrimination_prior: float = 1.3
    historical_summary: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResponseLog:
    student_id: str
    question_id: str
    selected_option: str
    is_correct: int
    misconception_id: str
    response_time_ms: int
    timestamp: str


@dataclass
class DiagnosticDataset:
    questions: list[QuestionItem]
    questions_by_id: dict[str, QuestionItem]
    responses: list[ResponseLog]
    concepts: dict[str, dict[str, Any]]
    misconceptions: dict[str, MisconceptionInfo]
    subjects: list[str]


def _validate_question_row(row: dict[str, str], row_num: int) -> QuestionItem:
    required = [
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
        "misconception_map",
    ]
    missing = [col for col in required if col not in row or not str(row[col]).strip()]
    if missing:
        raise ValueError(f"Row {row_num}: missing required fields {missing}")

    qid = row["question_id"].strip()
    correct = row["correct_option"].strip().upper()
    if correct not in {"A", "B", "C", "D"}:
        raise ValueError(f"Question {qid}: invalid correct_option '{correct}'")

    options = {
        "A": row["option_a"].strip(),
        "B": row["option_b"].strip(),
        "C": row["option_c"].strip(),
        "D": row["option_d"].strip(),
    }

    try:
        raw_map = json.loads(row["misconception_map"])
    except json.JSONDecodeError as exc:
        raise ValueError(f"Question {qid}: invalid JSON in misconception_map") from exc

    misc_map: dict[str, MisconceptionInfo] = {}
    for opt_key, payload in raw_map.items():
        opt = str(opt_key).strip().upper()
        if opt not in {"A", "B", "C", "D"} or opt == correct:
            continue
        misc_map[opt] = MisconceptionInfo(
            misconception_id=str(payload.get("misconception_id", f"M-UNK-{qid}-{opt}")),
            name=str(payload.get("name", "Unspecified misconception")),
            category=str(payload.get("category", row["subject"].strip())),
            remediation=str(payload.get("remediation", "Review the worked solution carefully and retry similar problems.")),
        )

    wrong_opts = {"A", "B", "C", "D"} - {correct}
    for opt in wrong_opts:
        if opt not in misc_map:
            misc_map[opt] = MisconceptionInfo(
                misconception_id=f"M-GEN-{row['concept_id'].strip()}",
                name="General conceptual error",
                category=row["subject"].strip(),
                remediation="Review the concept definition and check each step of your working.",
            )

    hist_summary: dict[str, Any] = {}
    if row.get("historical_response_summary"):
        try:
            hist_summary = json.loads(row["historical_response_summary"])
        except json.JSONDecodeError:
            hist_summary = {}

    diff_prior = float(row.get("difficulty_prior") or 0.0)
    disc_prior = float(row.get("discrimination_prior") or 1.3)

    return QuestionItem(
        question_id=qid,
        track=(row.get("track") or "School Foundation").strip(),
        subject=row["subject"].strip(),
        concept_id=row["concept_id"].strip(),
        concept_name=row["concept_name"].strip(),
        question_text=row["question_text"].strip(),
        options=options,
        correct_option=correct,
        explanation=(row.get("explanation") or "").strip(),
        misconception_map=misc_map,
        difficulty_prior=diff_prior,
        discrimination_prior=max(0.3, min(3.5, disc_prior)),
        historical_summary=hist_summary,
    )


def load_dataset(
    questions_path: Path = QUESTIONS_CSV,
    responses_path: Path = RESPONSES_CSV,
) -> DiagnosticDataset:
    if not questions_path.exists():
        raise FileNotFoundError(f"Questions CSV not found: {questions_path}")

    questions: list[QuestionItem] = []
    questions_by_id: dict[str, QuestionItem] = {}
    concepts: dict[str, dict[str, Any]] = {}
    misconceptions: dict[str, MisconceptionInfo] = {}
    subjects_set: set[str] = set()

    with questions_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=2):
            item = _validate_question_row(row, idx)
            if item.question_id in questions_by_id:
                raise ValueError(f"Duplicate question_id: {item.question_id}")
            questions.append(item)
            questions_by_id[item.question_id] = item
            subjects_set.add(item.subject)
            if item.concept_id not in concepts:
                concepts[item.concept_id] = {
                    "concept_id": item.concept_id,
                    "concept_name": item.concept_name,
                    "subject": item.subject,
                    "track": item.track,
                    "question_ids": [],
                    "misconception_ids": set(),
                }
            concepts[item.concept_id]["question_ids"].append(item.question_id)
            for info in item.misconception_map.values():
                misconceptions[info.misconception_id] = info
                concepts[item.concept_id]["misconception_ids"].add(info.misconception_id)

    for c in concepts.values():
        c["question_count"] = len(c["question_ids"])
        c["misconception_ids"] = sorted(c["misconception_ids"])

    responses: list[ResponseLog] = []
    if responses_path.exists():
        with responses_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                qid = row.get("question_id", "").strip()
                if qid not in questions_by_id:
                    continue
                sel = row.get("selected_option", "").strip().upper()
                if sel not in {"A", "B", "C", "D"}:
                    continue
                raw_correct = row.get("is_correct")
                is_correct = int(raw_correct) if raw_correct not in (None, "") else int(sel == questions_by_id[qid].correct_option)
                misc_id = (row.get("misconception_id") or "").strip()
                if not is_correct and not misc_id:
                    misc_info = questions_by_id[qid].misconception_map.get(sel)
                    misc_id = misc_info.misconception_id if misc_info else ""
                responses.append(
                    ResponseLog(
                        student_id=row.get("student_id", "unknown").strip(),
                        question_id=qid,
                        selected_option=sel,
                        is_correct=1 if is_correct else 0,
                        misconception_id=misc_id,
                        response_time_ms=int(float(row.get("response_time_ms") or 15000)),
                        timestamp=(row.get("timestamp") or "").strip(),
                    )
                )

    return DiagnosticDataset(
        questions=questions,
        questions_by_id=questions_by_id,
        responses=responses,
        concepts=concepts,
        misconceptions=misconceptions,
        subjects=sorted(subjects_set),
    )

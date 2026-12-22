"""Convert real NeurIPS 2020 Education Challenge (Eedi) CSVs into this project's canonical schema.

Expected input files in --raw-dir (default: data/raw):
  - train_task_1_2.csv               (QuestionId, UserId, AnswerId, IsCorrect, CorrectAnswer, AnswerValue)
  - question_metadata_task_1_2.csv   (QuestionId, SubjectId)
  - subject_metadata.csv             (SubjectId, Name, ParentId, Level)

Outputs:
  - data/sample_eedi_mini.csv (or custom --out-questions)
  - data/sample_student_responses.csv (or custom --out-responses)

Usage:
  python backend/scripts/convert_eedi.py --raw-dir data/raw --max-questions 200 --max-responses 25000
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

OPTION_MAP = {"1": "A", "2": "B", "3": "C", "4": "D"}


def parse_subject_ids(raw: str) -> list[int]:
    try:
        vals = ast.literal_eval(raw)
        if isinstance(vals, list):
            return [int(v) for v in vals]
    except (ValueError, SyntaxError):
        pass
    return []


def convert(raw_dir: Path, out_questions: Path, out_responses: Path, max_questions: int, max_responses: int) -> None:
    subjects_file = raw_dir / "subject_metadata.csv"
    qmeta_file = raw_dir / "question_metadata_task_1_2.csv"
    train_file = raw_dir / "train_task_1_2.csv"

    for p in (subjects_file, qmeta_file, train_file):
        if not p.exists():
            raise FileNotFoundError(
                f"Missing required Eedi file: {p}. Download the NeurIPS 2020 Education Challenge dataset first."
            )

    subject_names: dict[int, str] = {}
    with subjects_file.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            subject_names[int(row["SubjectId"])] = row["Name"].strip()

    q_subjects: dict[str, list[int]] = {}
    with qmeta_file.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            q_subjects[row["QuestionId"].strip()] = parse_subject_ids(row.get("SubjectId", "[]"))

    q_counts: Counter[str] = Counter()
    q_correct_opt: dict[str, str] = {}
    responses_by_q: dict[str, list[dict[str, str]]] = defaultdict(list)
    total_kept = 0

    with train_file.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            qid = row["QuestionId"].strip()
            ans = OPTION_MAP.get(row.get("AnswerValue", "").strip())
            corr = OPTION_MAP.get(row.get("CorrectAnswer", "").strip())
            if not ans or not corr:
                continue
            q_correct_opt.setdefault(qid, corr)
            q_counts[qid] += 1
            if total_kept < max_responses and len(responses_by_q[qid]) < 400:
                responses_by_q[qid].append(
                    {
                        "student_id": f"eedi-{row['UserId'].strip()}",
                        "question_id": f"EEDI-{qid}",
                        "selected_option": ans,
                        "is_correct": row["IsCorrect"].strip(),
                        "misconception_id": "" if ans == corr else f"M-EEDI-{qid}-{ans}",
                        "response_time_ms": "15000",
                        "timestamp": "",
                    }
                )
                total_kept += 1

    top_qids = [qid for qid, _ in q_counts.most_common(max_questions)]
    top_set = set(top_qids)

    out_questions.parent.mkdir(parents=True, exist_ok=True)
    with out_questions.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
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
            ],
        )
        writer.writeheader()
        for qid in top_qids:
            sids = q_subjects.get(qid, [])
            subj_name = subject_names.get(sids[0], "Mathematics") if sids else "Mathematics"
            concept_sid = sids[-1] if sids else (sids[0] if sids else 0)
            concept_name = subject_names.get(concept_sid, subj_name)
            corr = q_correct_opt[qid]
            q_rows = responses_by_q[qid]
            attempts = len(q_rows)
            acc = sum(int(r["is_correct"]) for r in q_rows) / attempts if attempts else 0.5
            misc_map = {
                opt: {
                    "misconception_id": f"M-EEDI-{qid}-{opt}",
                    "name": f"Distractor pattern {opt} on {concept_name}",
                    "category": subj_name,
                    "remediation": f"Review the common error behind option {opt} for {concept_name}.",
                }
                for opt in ("A", "B", "C", "D")
                if opt != corr
            }
            writer.writerow(
                {
                    "question_id": f"EEDI-{qid}",
                    "subject": subj_name,
                    "concept_id": f"C-EEDI-{concept_sid}",
                    "concept_name": concept_name,
                    "question_text": f"[Eedi Question #{qid}] Diagnostic item in {concept_name} (attach question image from Eedi pack).",
                    "option_a": "Option A (see Eedi item image)",
                    "option_b": "Option B (see Eedi item image)",
                    "option_c": "Option C (see Eedi item image)",
                    "option_d": "Option D (see Eedi item image)",
                    "correct_option": corr,
                    "difficulty_prior": round(1.0 - 2.0 * acc, 2),
                    "discrimination_prior": 1.3,
                    "misconception_map": json.dumps(misc_map),
                    "explanation": "Refer to Eedi teacher guidance for this diagnostic item.",
                    "historical_response_summary": json.dumps(
                        {"attempts": attempts, "accuracy": round(acc, 4)}
                    ),
                }
            )

    with out_responses.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "student_id",
                "question_id",
                "selected_option",
                "is_correct",
                "misconception_id",
                "response_time_ms",
                "timestamp",
            ],
        )
        writer.writeheader()
        for qid in top_set:
            writer.writerows(responses_by_q[qid])

    print(f"Converted {len(top_qids)} Eedi questions -> {out_questions}")
    print(f"Exported {sum(len(responses_by_q[q]) for q in top_set)} responses -> {out_responses}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert NeurIPS 2020 Eedi CSVs to canonical schema")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--out-questions", type=Path, default=Path("data/eedi_converted_questions.csv"))
    parser.add_argument("--out-responses", type=Path, default=Path("data/eedi_converted_responses.csv"))
    parser.add_argument("--max-questions", type=int, default=200)
    parser.add_argument("--max-responses", type=int, default=25000)
    args = parser.parse_args()
    convert(args.raw_dir, args.out_questions, args.out_responses, args.max_questions, args.max_responses)


if __name__ == "__main__":
    main()

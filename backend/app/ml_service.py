"""Service layer integrating backend/ml/ with SQLite persistence for diagnostic routes."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import DB_PATH, DATA_DIR
from ml.data_loader import DiagnosticDataset, ResponseRecord, load_dataset
from ml.evaluate import run_full_evaluation
from ml.knowledge_tracing import KnowledgeTracer, StudentKnowledgeState
from ml.misconception_detector import MisconceptionDetector
from ml.selector import ActiveDiagnosticSelector, CoverageConstraints


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _mastery_band(mastery: float, attempts: int) -> str:
    if attempts == 0:
        return "Unassessed"
    if mastery >= 0.78:
        return "Mastered"
    if mastery >= 0.50:
        return "Developing"
    return "Needs Support"


class DiagnosticMLService:
    """Orchestrates backend/ml/ models and persists learner sessions in SQLite."""

    def __init__(
        self,
        *,
        data_dir: Path = DATA_DIR,
        db_path: Path = DB_PATH,
    ) -> None:
        self.data_dir = data_dir
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.dataset: DiagnosticDataset = load_dataset(data_dir=self.data_dir)
        self.kt = KnowledgeTracer().fit(self.dataset, epochs=8)
        self.detector = MisconceptionDetector().fit(self.dataset, knowledge_tracer=self.kt)
        self.selector = ActiveDiagnosticSelector(
            self.dataset,
            self.kt,
            misconception_detector=self.detector,
            constraints=CoverageConstraints(
                require_unseen_subjects_first=True,
                max_consecutive_same_concept=2,
            ),
        )
        self.seeded_session_id: str | None = None
        self._init_schema()
        self._seed_startup_data()

    def _connect(self):
        import sqlite3

        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ml_sessions (
                    session_id TEXT PRIMARY KEY,
                    learner_id TEXT NOT NULL,
                    learner_name TEXT NOT NULL,
                    subject_filter TEXT NOT NULL DEFAULT 'All Subjects',
                    strategy TEXT NOT NULL DEFAULT 'active_eig',
                    max_questions INTEGER NOT NULL DEFAULT 10,
                    completed INTEGER NOT NULL DEFAULT 0,
                    current_question_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ml_session_answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    step INTEGER NOT NULL,
                    question_id TEXT NOT NULL,
                    selected_option TEXT NOT NULL,
                    correct_option TEXT NOT NULL,
                    is_correct INTEGER NOT NULL,
                    misconception_id TEXT,
                    response_time_ms INTEGER NOT NULL DEFAULT 12000,
                    theta_after REAL NOT NULL,
                    se_after REAL NOT NULL,
                    concept_mastery_after REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(session_id, question_id),
                    FOREIGN KEY (session_id) REFERENCES ml_sessions(session_id) ON DELETE CASCADE
                );
                """
            )

    def _seed_startup_data(self) -> None:
        """Seed one deterministic sample learner session if no ml_sessions exist yet."""
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) AS c FROM ml_sessions").fetchone()["c"]
            if count > 0:
                row = conn.execute("SELECT session_id FROM ml_sessions ORDER BY created_at ASC LIMIT 1").fetchone()
                self.seeded_session_id = row["session_id"] if row else None
                return

        if not self.dataset.questions:
            return

        # Seed a realistic 3-question completed demo session showing both strength & misconception
        seeded = self.start_session(
            learner_id="seed-maya",
            learner_name="Maya Patel (Seeded Demo)",
            subject_filter="All Subjects",
            max_questions=3,
            strategy="active_eig",
        )
        sid = seeded["session_id"]
        self.seeded_session_id = sid
        q_cur = seeded["next_question"]
        for step_idx in range(3):
            if not q_cur:
                break
            q_rec = self.dataset.questions_by_id[q_cur["question_id"]]
            # Make step 0 wrong (to demonstrate misconception diagnosis) and steps 1-2 correct
            chosen = q_rec.distractor_options[0] if step_idx == 0 else q_rec.correct_option
            res = self.submit_answer(
                sid,
                question_id=q_rec.question_id,
                selected_option=chosen,
                response_time_ms=11000 + step_idx * 1500,
            )
            q_cur = res.get("next_question")

    def health_info(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "dataset_source": self.dataset.source,
            "questions_loaded": len(self.dataset.questions),
            "historical_responses_loaded": len(self.dataset.responses),
            "concepts_count": len(self.dataset.concepts),
            "misconceptions_count": len(self.dataset.misconceptions),
            "subjects": self.dataset.subjects,
            "seeded_session_id": self.seeded_session_id,
        }

    def get_concepts(self) -> dict[str, Any]:
        concepts_out = []
        for cid, meta in sorted(self.dataset.concepts.items(), key=lambda kv: (kv[1]["subject"], kv[1]["concept_name"])):
            bkt_cfg = self.kt.bkt.get_params(cid)
            linked_misc = [
                {
                    "misconception_id": mid,
                    "name": self.dataset.misconceptions[mid].name,
                    "category": self.dataset.misconceptions[mid].category,
                    "remediation": self.dataset.misconceptions[mid].remediation,
                }
                for mid in meta["misconception_ids"]
                if mid in self.dataset.misconceptions
            ]
            concepts_out.append(
                {
                    "concept_id": cid,
                    "concept_name": meta["concept_name"],
                    "subject": meta["subject"],
                    "question_count": meta["question_count"],
                    "bkt_parameters": {
                        "p_init": bkt_cfg.p_init,
                        "p_learn": bkt_cfg.p_learn,
                        "p_slip": bkt_cfg.p_slip,
                        "p_guess": bkt_cfg.p_guess,
                    },
                    "mastery_thresholds": {
                        "needs_support_below": 0.50,
                        "developing_range": [0.50, 0.78],
                        "mastered_at_or_above": 0.78,
                    },
                    "misconceptions": linked_misc,
                }
            )
        return {
            "subjects": self.dataset.subjects,
            "total_concepts": len(concepts_out),
            "total_misconceptions": len(self.dataset.misconceptions),
            "concepts": concepts_out,
        }

    def _load_session_and_state(
        self, session_id: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]], StudentKnowledgeState, list[ResponseRecord], set[str]]:
        with self._connect() as conn:
            sess_row = conn.execute("SELECT * FROM ml_sessions WHERE session_id = ?", (session_id,)).fetchone()
            if not sess_row:
                raise KeyError(f"Session not found: {session_id}")
            ans_rows = conn.execute(
                "SELECT * FROM ml_session_answers WHERE session_id = ? ORDER BY step ASC",
                (session_id,),
            ).fetchall()

        sess = dict(sess_row)
        rows = [dict(r) for r in ans_rows]
        history: list[ResponseRecord] = []
        answered_ids: set[str] = set()
        state = self.kt.new_state()

        for r in rows:
            answered_ids.add(r["question_id"])
            rec = ResponseRecord(
                student_id=sess["learner_id"],
                question_id=r["question_id"],
                selected_option=r["selected_option"],
                is_correct=int(r["is_correct"]),
                misconception_id=r["misconception_id"] or "",
                response_time_ms=int(r["response_time_ms"]),
                timestamp=r["created_at"],
            )
            history.append(rec)
            state = self.kt.update(state, r["question_id"], bool(r["is_correct"]))
        return sess, rows, state, history, answered_ids

    def _format_question_payload(self, decision, state: StudentKnowledgeState, history: list[ResponseRecord], step_number: int, max_questions: int) -> dict[str, Any]:
        q = decision.question
        params = self.kt.irt.get_item_params(q.question_id)
        pred = self.detector.predict_question(q.question_id, student_history=history, knowledge_state=state)
        return {
            "question_id": q.question_id,
            "step_number": step_number,
            "total_questions": max_questions,
            "subject": q.subject,
            "concept_id": q.concept_id,
            "concept_name": q.concept_name,
            "question_text": q.question_text,
            "options": q.options,
            "difficulty_b": round(params.difficulty, 3),
            "discrimination_a": round(params.discrimination, 3),
            "predicted_p_correct": round(decision.predicted_p_correct, 4),
            "expected_information_gain_bits": round(decision.expected_information_gain, 5),
            "likely_misconceptions": [
                {
                    "misconception_id": m.misconception_id,
                    "name": m.name,
                    "probability": m.probability,
                }
                for m in pred.top_misconceptions[:2]
            ],
            "selection_rationale": {
                "strategy": decision.strategy,
                "expected_information_gain": decision.expected_information_gain,
                "uncertainty_score": decision.uncertainty_score,
                "coverage_score": decision.coverage_score,
                "misconception_probe_score": decision.misconception_probe_score,
                "total_score": decision.total_score,
                "explanation": decision.explanation,
            },
        }

    def start_session(
        self,
        *,
        learner_id: str | None = None,
        learner_name: str = "Learner",
        subject_filter: str = "All Subjects",
        max_questions: int = 8,
        strategy: str = "active_eig",
    ) -> dict[str, Any]:
        available = [
            q for q in self.dataset.questions
            if subject_filter == "All Subjects" or q.subject == subject_filter
        ]
        if not available:
            raise ValueError(f"No questions available for subject_filter='{subject_filter}'.")

        capped = max(1, min(max_questions, len(available)))
        session_id = f"diag-{uuid.uuid4().hex[:10]}"
        lid = learner_id.strip() if learner_id else f"lrn-{uuid.uuid4().hex[:8]}"
        state = self.kt.new_state()
        decision = self.selector.select_next(
            state,
            answered_ids=set(),
            student_history=[],
            strategy=strategy,
            subject_filter=subject_filter,
        )
        assert decision is not None

        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ml_sessions (
                    session_id, learner_id, learner_name, subject_filter, strategy,
                    max_questions, completed, current_question_id, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    session_id,
                    lid,
                    learner_name.strip() or "Learner",
                    subject_filter,
                    strategy,
                    capped,
                    decision.question.question_id,
                    now,
                    now,
                ),
            )

        return {
            "session_id": session_id,
            "learner_id": lid,
            "learner_name": learner_name.strip() or "Learner",
            "subject_filter": subject_filter,
            "strategy": strategy,
            "max_questions": capped,
            "ability_theta": round(state.theta, 4),
            "ability_se": round(state.se, 4),
            "ability_entropy_bits": round(self.kt.ability_entropy(state), 4),
            "next_question": self._format_question_payload(decision, state, [], 1, capped),
        }

    def submit_answer(
        self,
        session_id: str,
        *,
        question_id: str | None,
        selected_option: str,
        response_time_ms: int = 12000,
    ) -> dict[str, Any]:
        sess, rows, state_before, history, answered_ids = self._load_session_and_state(session_id)
        if sess["completed"] or len(rows) >= sess["max_questions"]:
            raise ValueError(f"Session {session_id} is already completed.")

        qid = question_id or sess["current_question_id"]
        if not qid or qid not in self.dataset.questions_by_id:
            raise ValueError(f"Invalid or unknown question_id: {qid}")
        if qid in answered_ids:
            raise ValueError(f"Question {qid} has already been answered in session {session_id}.")

        q = self.dataset.questions_by_id[qid]
        opt = selected_option.upper()
        if opt not in ("A", "B", "C", "D"):
            raise ValueError(f"selected_option must be one of A, B, C, D (got '{opt}').")

        is_correct = opt == q.correct_option
        misc_info = q.misconception_map.get(opt) if not is_correct else None
        misc_id = misc_info.misconception_id if misc_info else None

        mastery_before = state_before.concept_mastery.get(q.concept_id, self.kt.bkt.get_params(q.concept_id).p_init)
        state_after = self.kt.update(state_before, qid, is_correct)
        mastery_after = state_after.concept_mastery.get(q.concept_id, mastery_before)

        new_rec = ResponseRecord(
            student_id=sess["learner_id"],
            question_id=qid,
            selected_option=opt,
            is_correct=int(is_correct),
            misconception_id=misc_id or "",
            response_time_ms=response_time_ms,
            timestamp=_utc_now(),
        )
        new_history = history + [new_rec]
        new_answered = answered_ids | {qid}
        step = len(rows) + 1

        next_decision = None
        if step < sess["max_questions"]:
            next_decision = self.selector.select_next(
                state_after,
                answered_ids=new_answered,
                student_history=new_history,
                strategy=sess["strategy"],
                subject_filter=sess["subject_filter"],
            )

        completed = next_decision is None or step >= sess["max_questions"]
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ml_session_answers (
                    session_id, step, question_id, selected_option, correct_option,
                    is_correct, misconception_id, response_time_ms,
                    theta_after, se_after, concept_mastery_after, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    step,
                    qid,
                    opt,
                    q.correct_option,
                    int(is_correct),
                    misc_id,
                    response_time_ms,
                    state_after.theta,
                    state_after.se,
                    mastery_after,
                    now,
                ),
            )
            conn.execute(
                """
                UPDATE ml_sessions
                SET completed = ?, current_question_id = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (
                    int(completed),
                    None if completed else next_decision.question.question_id,
                    now,
                    session_id,
                ),
            )

        misc_profile = self.detector.infer_student_misconception_profile(new_history)
        diagnosis = {
            "question_id": qid,
            "selected_option": opt,
            "correct_option": q.correct_option,
            "is_correct": is_correct,
            "explanation": q.explanation,
            "concept_id": q.concept_id,
            "concept_name": q.concept_name,
            "mastery_before": round(mastery_before, 4),
            "mastery_after": round(mastery_after, 4),
            "mastery_band": _mastery_band(mastery_after, state_after.concept_attempts.get(q.concept_id, 1)),
            "theta_before": round(state_before.theta, 4),
            "theta_after": round(state_after.theta, 4),
            "se_before": round(state_before.se, 4),
            "se_after": round(state_after.se, 4),
            "ability_entropy_bits": round(self.kt.ability_entropy(state_after), 4),
            "detected_misconception": (
                {
                    "misconception_id": misc_info.misconception_id,
                    "name": misc_info.name,
                    "category": misc_info.category,
                    "remediation": misc_info.remediation,
                    "posterior_probability": round(misc_profile.get(misc_info.misconception_id, 0.5), 4),
                }
                if misc_info
                else None
            ),
        }

        completion_summary = None
        next_question_payload = None
        if completed:
            correct_count = sum(r.is_correct for r in new_history)
            completion_summary = {
                "completed": True,
                "questions_answered": step,
                "correct_count": correct_count,
                "accuracy": round(correct_count / step, 4),
                "final_theta": round(state_after.theta, 4),
                "final_se": round(state_after.se, 4),
                "report_url": f"/sessions/{session_id}/report",
            }
        else:
            next_question_payload = self._format_question_payload(
                next_decision, state_after, new_history, step + 1, sess["max_questions"]
            )

        return {
            "session_id": session_id,
            "step": step,
            "completed": completed,
            "diagnosis": diagnosis,
            "next_question": next_question_payload,
            "completion_summary": completion_summary,
        }

    def get_report(self, session_id: str) -> dict[str, Any]:
        sess, rows, state, history, _ = self._load_session_and_state(session_id)
        misc_profile = self.detector.infer_student_misconception_profile(history)

        # Count how many times each misconception was triggered in this session
        trigger_counts: dict[str, int] = {}
        for r in history:
            if not r.is_correct and r.misconception_id:
                trigger_counts[r.misconception_id] = trigger_counts.get(r.misconception_id, 0) + 1

        concept_breakdown = []
        for cid, meta in sorted(self.dataset.concepts.items()):
            attempts = state.concept_attempts.get(cid, 0)
            mastery = state.concept_mastery.get(cid, self.kt.bkt.get_params(cid).p_init)
            concept_breakdown.append(
                {
                    "concept_id": cid,
                    "concept_name": meta["concept_name"],
                    "subject": meta["subject"],
                    "attempts": attempts,
                    "mastery_probability": round(mastery, 4),
                    "status": _mastery_band(mastery, attempts),
                }
            )

        assessed = [c for c in concept_breakdown if c["attempts"] > 0]
        weak_concepts = sorted(
            [c for c in assessed if c["mastery_probability"] < 0.65],
            key=lambda x: x["mastery_probability"],
        )
        strong_concepts = sorted(
            [c for c in assessed if c["mastery_probability"] >= 0.65],
            key=lambda x: x["mastery_probability"],
            reverse=True,
        )

        misconceptions_detected = []
        for mid, count in sorted(
            trigger_counts.items(),
            key=lambda kv: (kv[1], misc_profile.get(kv[0], 0.0)),
            reverse=True,
        ):
            info = self.dataset.misconceptions.get(mid)
            if not info:
                continue
            misconceptions_detected.append(
                {
                    "misconception_id": mid,
                    "name": info.name,
                    "category": info.category,
                    "remediation": info.remediation,
                    "times_triggered": count,
                    "posterior_probability": round(misc_profile.get(mid, 0.5), 4),
                    "severity": "High" if count >= 2 else "Moderate",
                }
            )

        # Build personalised learning pathway & recommended practice order
        pathway: list[dict[str, Any]] = []
        recommended_order: list[str] = []
        order_idx = 1

        for m in misconceptions_detected:
            pathway.append(
                {
                    "order": order_idx,
                    "phase": "Remediate Misconception",
                    "target_id": m["misconception_id"],
                    "title": m["name"],
                    "priority": "High" if m["severity"] == "High" else "Medium",
                    "rationale": f"Triggered {m['times_triggered']}× (posterior {int(m['posterior_probability']*100)}%).",
                    "recommended_action": m["remediation"],
                }
            )
            recommended_order.append(f"Remediate: {m['name']}")
            order_idx += 1

        for c in weak_concepts:
            pathway.append(
                {
                    "order": order_idx,
                    "phase": "Rebuild Concept Mastery",
                    "target_id": c["concept_id"],
                    "title": c["concept_name"],
                    "priority": "High" if c["mastery_probability"] < 0.40 else "Medium",
                    "rationale": f"Estimated mastery {int(c['mastery_probability']*100)}% after {c['attempts']} attempt(s).",
                    "recommended_action": f"Practice 4–5 scaffolded {c['subject']} items on {c['concept_name']}.",
                }
            )
            recommended_order.append(f"Practice: {c['concept_name']}")
            order_idx += 1

        unassessed = [c for c in concept_breakdown if c["attempts"] == 0]
        if unassessed:
            next_c = unassessed[0]
            pathway.append(
                {
                    "order": order_idx,
                    "phase": "Expand Coverage",
                    "target_id": next_c["concept_id"],
                    "title": next_c["concept_name"],
                    "priority": "Low",
                    "rationale": "Not yet assessed in this diagnostic session.",
                    "recommended_action": f"Include {next_c['concept_name']} in your next adaptive diagnostic.",
                }
            )
            recommended_order.append(f"Assess: {next_c['concept_name']}")

        correct_count = sum(r.is_correct for r in history)
        total_q = len(history)
        return {
            "session_id": session_id,
            "learner_id": sess["learner_id"],
            "learner_name": sess["learner_name"],
            "strategy": sess["strategy"],
            "completed": bool(sess["completed"]),
            "questions_answered": total_q,
            "accuracy": round(correct_count / total_q, 4) if total_q else 0.0,
            "ability_theta": round(state.theta, 4),
            "ability_se": round(state.se, 4),
            "ability_entropy_bits": round(self.kt.ability_entropy(state), 4),
            "weak_concepts": weak_concepts,
            "strong_concepts": strong_concepts,
            "all_concepts": concept_breakdown,
            "misconceptions_detected": misconceptions_detected,
            "personalised_learning_pathway": pathway,
            "recommended_practice_order": recommended_order,
        }

    def run_benchmark(
        self,
        *,
        test_ratio: float = 0.2,
        n_sim_students: int = 32,
        horizon: int = 10,
        seed: int = 42,
    ) -> dict[str, Any]:
        report = run_full_evaluation(
            dataset=self.dataset,
            test_ratio=test_ratio,
            n_sim_students=n_sim_students,
            horizon=horizon,
            seed=seed,
        )
        return report.to_dict()

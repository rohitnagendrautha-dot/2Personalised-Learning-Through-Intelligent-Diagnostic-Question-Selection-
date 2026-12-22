"""Stateful application engine unifying dataset, ML models, and SQLite persistence."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from app.config import DB_PATH, QUESTIONS_CSV, RESPONSES_CSV
from app.data_loader import DiagnosticDataset, load_dataset
from app.db import Database
from app.ml.bkt import BKTModel
from app.ml.evaluator import evaluate_irt_predictive_metrics, run_benchmark
from app.ml.irt import IRT2PLModel
from app.ml.misconceptions import MisconceptionTracker
from app.ml.selector import AdaptiveQuestionSelector


class DiagnosticEngine:
    """Central service coordinator injected into FastAPI routers via app.state."""

    def __init__(
        self,
        questions_path: Path = QUESTIONS_CSV,
        responses_path: Path = RESPONSES_CSV,
        db_path: Path = DB_PATH,
    ) -> None:
        self.questions_path = questions_path
        self.responses_path = responses_path
        self.db = Database(db_path=db_path)
        self.dataset: DiagnosticDataset
        self.irt = IRT2PLModel()
        self.bkt = BKTModel()
        self.misc_tracker: MisconceptionTracker
        self.selector: AdaptiveQuestionSelector
        self.predictive_metrics: dict[str, float] = {}
        self.reload()

    def reload(self) -> None:
        self.dataset = load_dataset(self.questions_path, self.responses_path)
        self.irt = IRT2PLModel()
        self.irt.fit(self.dataset.questions, self.dataset.responses, epochs=10)
        self.misc_tracker = MisconceptionTracker(self.dataset)
        self.selector = AdaptiveQuestionSelector(self.dataset, self.irt, self.bkt, self.misc_tracker)
        self.predictive_metrics = evaluate_irt_predictive_metrics(self.dataset)

    def create_session(
        self,
        *,
        student_id: str | None,
        display_name: str,
        grade_level: str,
        subject_filter: str,
        max_questions: int,
        strategy: str,
    ) -> dict[str, Any]:
        sid = student_id.strip() if student_id else f"stu-{uuid.uuid4().hex[:8]}"
        student = self.db.upsert_student(sid, display_name.strip() or "Guest Learner", grade_level)
        # Filter max_questions against available bank size
        available_count = len([
            q for q in self.dataset.questions
            if subject_filter == "All Subjects" or q.subject == subject_filter
        ])
        capped_max = max(1, min(max_questions, available_count))
        init_mastery = {cid: self.bkt.default_params.p_init for cid in sorted(self.dataset.concepts.keys())}
        session_id = f"sess-{uuid.uuid4().hex[:10]}"
        self.db.create_session(
            session_id=session_id,
            student_id=student["student_id"],
            subject_filter=subject_filter,
            strategy=strategy,
            max_questions=capped_max,
            initial_mastery=init_mastery,
        )
        return self.get_session_state(session_id)

    def _compute_session_context(self, session_id: str) -> dict[str, Any]:
        sess = self.db.get_session_raw(session_id)
        if not sess:
            raise KeyError(f"Session not found: {session_id}")
        rows = self.db.get_session_responses(session_id)
        concept_mastery: dict[str, float] = json.loads(sess["concept_mastery_json"])
        concept_attempts: dict[str, int] = {cid: 0 for cid in self.dataset.concepts}
        answered_ids: set[str] = set()
        misc_obs: list[tuple[str, str, int]] = []
        irt_obs: list[tuple[str, int]] = []

        for r in rows:
            qid = r["question_id"]
            answered_ids.add(qid)
            q = self.dataset.questions_by_id.get(qid)
            if q:
                concept_attempts[q.concept_id] = concept_attempts.get(q.concept_id, 0) + 1
            misc_obs.append((qid, r["selected_option"], r["is_correct"]))
            irt_obs.append((qid, r["is_correct"]))

        beliefs = self.misc_tracker.infer_student_beliefs(misc_obs)
        return {
            "session": sess,
            "rows": rows,
            "concept_mastery": concept_mastery,
            "concept_attempts": concept_attempts,
            "answered_ids": answered_ids,
            "beliefs": beliefs,
            "irt_obs": irt_obs,
        }

    def get_session_state(self, session_id: str) -> dict[str, Any]:
        ctx = self._compute_session_context(session_id)
        sess = ctx["session"]
        rows = ctx["rows"]
        concept_mastery = ctx["concept_mastery"]
        concept_attempts = ctx["concept_attempts"]

        trajectory = [{"step": 0, "theta": 0.0, "se": 1.0}]
        history = []
        correct_total = 0
        for r in rows:
            correct_total += r["is_correct"]
            q = self.dataset.questions_by_id.get(r["question_id"])
            misc_id = r["misconception_id"] or None
            misc_name = self.dataset.misconceptions[misc_id].name if (misc_id and misc_id in self.dataset.misconceptions) else None
            trajectory.append({"step": r["step"], "theta": round(r["theta_after"], 3), "se": round(r["se_after"], 3)})
            history.append(
                {
                    "step": r["step"],
                    "question_id": r["question_id"],
                    "concept_id": q.concept_id if q else "",
                    "concept_name": q.concept_name if q else "",
                    "subject": q.subject if q else "",
                    "question_text": q.question_text if q else "",
                    "selected_option": r["selected_option"],
                    "correct_option": q.correct_option if q else "",
                    "is_correct": bool(r["is_correct"]),
                    "response_time_ms": r["response_time_ms"],
                    "misconception_id": misc_id,
                    "misconception_name": misc_name,
                    "theta_after": round(r["theta_after"], 3),
                    "se_after": round(r["se_after"], 3),
                    "explanation": q.explanation if q else "",
                }
            )

        mastery_list = [
            {
                "concept_id": cid,
                "concept_name": meta["concept_name"],
                "subject": meta["subject"],
                "mastery": round(concept_mastery.get(cid, self.bkt.default_params.p_init), 3),
                "attempts": concept_attempts.get(cid, 0),
                "status": self.bkt.status_label(
                    concept_mastery.get(cid, self.bkt.default_params.p_init),
                    concept_attempts.get(cid, 0),
                ),
            }
            for cid, meta in sorted(self.dataset.concepts.items())
        ]

        return {
            "session_id": sess["session_id"],
            "student_id": sess["student_id"],
            "display_name": sess["display_name"],
            "grade_level": sess["grade_level"],
            "subject_filter": sess["subject_filter"],
            "strategy": sess["strategy"],
            "max_questions": sess["max_questions"],
            "questions_answered": len(rows),
            "completed": bool(sess["completed"]) or len(rows) >= sess["max_questions"],
            "theta": round(sess["theta"], 3),
            "se": round(sess["se"], 3),
            "accuracy": round(correct_total / len(rows), 3) if rows else 0.0,
            "theta_trajectory": trajectory,
            "concept_mastery": mastery_list,
            "detected_misconceptions": self.misc_tracker.top_detected(ctx["beliefs"], limit=8),
            "history": history,
            "created_at": sess["created_at"],
        }

    def get_next_question(self, session_id: str) -> dict[str, Any]:
        ctx = self._compute_session_context(session_id)
        sess = ctx["session"]
        answered = ctx["answered_ids"]
        step = len(answered) + 1

        if sess["completed"] or len(answered) >= sess["max_questions"]:
            return {
                "completed": True,
                "step_number": len(answered),
                "total_questions": sess["max_questions"],
            }

        sel = self.selector.select_next(
            theta=sess["theta"],
            concept_mastery=ctx["concept_mastery"],
            concept_attempts=ctx["concept_attempts"],
            answered_ids=answered,
            beliefs=ctx["beliefs"],
            subject_filter=sess["subject_filter"],
            strategy=sess["strategy"],
        )
        if sel is None:
            return {
                "completed": True,
                "step_number": len(answered),
                "total_questions": sess["max_questions"],
            }

        q = sel.question
        params = self.irt.get_item_params(q.question_id)
        return {
            "completed": False,
            "step_number": step,
            "total_questions": sess["max_questions"],
            "question_id": q.question_id,
            "subject": q.subject,
            "concept_id": q.concept_id,
            "concept_name": q.concept_name,
            "question_text": q.question_text,
            "options": q.options,
            "difficulty_b": round(params.difficulty, 2),
            "discrimination_a": round(params.discrimination, 2),
            "rationale": {
                "strategy": sel.strategy,
                "total_score": sel.total_score,
                "predicted_p_correct": sel.predicted_p_correct,
                "components": sel.components,
                "probed_misconceptions": sel.probed_misconceptions,
                "selection_reason": sel.selection_reason,
            },
        }

    def submit_answer(
        self,
        session_id: str,
        *,
        question_id: str,
        selected_option: str,
        response_time_ms: int,
    ) -> dict[str, Any]:
        ctx = self._compute_session_context(session_id)
        sess = ctx["session"]
        q = self.dataset.questions_by_id.get(question_id)
        if q is None:
            raise ValueError(f"Unknown question_id: {question_id}")
        if question_id in ctx["answered_ids"]:
            raise ValueError(f"Question {question_id} already answered in this session.")

        selected_opt = selected_option.upper()
        is_correct = selected_opt == q.correct_option
        theta_before = float(sess["theta"])
        se_before = float(sess["se"])

        obs_irt = list(ctx["irt_obs"]) + [(question_id, int(is_correct))]
        theta_after, se_after = self.irt.estimate_theta(obs_irt, initial_theta=theta_before)

        concept_mastery = dict(ctx["concept_mastery"])
        mastery_before = float(concept_mastery.get(q.concept_id, self.bkt.default_params.p_init))
        mastery_after = self.bkt.update(mastery_before, is_correct)
        concept_mastery[q.concept_id] = mastery_after

        triggered_misc = None
        misc_id: str | None = None
        if not is_correct:
            info = q.misconception_map.get(selected_opt)
            if info:
                misc_id = info.misconception_id
                misc_obs = [(r["question_id"], r["selected_option"], r["is_correct"]) for r in ctx["rows"]]
                misc_obs.append((question_id, selected_opt, 0))
                updated_beliefs = self.misc_tracker.infer_student_beliefs(misc_obs)
                b = updated_beliefs[misc_id]
                triggered_misc = {
                    "misconception_id": b.misconception_id,
                    "name": b.name,
                    "category": b.category,
                    "remediation": b.remediation,
                    "confidence": round(b.posterior_prob, 3),
                    "times_triggered": b.times_triggered,
                    "times_avoided": b.times_avoided,
                    "status": b.status,
                }

        step = len(ctx["rows"]) + 1
        completed = step >= sess["max_questions"]
        self.db.record_response(
            session_id=session_id,
            step=step,
            question_id=question_id,
            selected_option=selected_opt,
            is_correct=int(is_correct),
            misconception_id=misc_id,
            response_time_ms=response_time_ms,
            theta_after=round(theta_after, 4),
            se_after=round(se_after, 4),
            mastery_after=mastery_after,
            concept_mastery=concept_mastery,
            completed=completed,
        )

        return {
            "session_id": session_id,
            "question_id": question_id,
            "selected_option": selected_opt,
            "correct_option": q.correct_option,
            "is_correct": is_correct,
            "explanation": q.explanation,
            "triggered_misconception": triggered_misc,
            "theta_before": round(theta_before, 3),
            "theta_after": round(theta_after, 3),
            "se_before": round(se_before, 3),
            "se_after": round(se_after, 3),
            "concept_id": q.concept_id,
            "concept_name": q.concept_name,
            "mastery_before": round(mastery_before, 3),
            "mastery_after": round(mastery_after, 3),
            "questions_answered": step,
            "max_questions": sess["max_questions"],
            "completed": completed,
        }

    def get_report(self, session_id: str) -> dict[str, Any]:
        state = self.get_session_state(session_id)
        assessed = [c for c in state["concept_mastery"] if c["attempts"] > 0]
        strengths = sorted([c for c in assessed if c["mastery"] >= 0.65], key=lambda x: x["mastery"], reverse=True)
        gaps = sorted([c for c in assessed if c["mastery"] < 0.65], key=lambda x: x["mastery"])

        avg_rt = (
            sum(h["response_time_ms"] for h in state["history"]) / len(state["history"]) / 1000.0
            if state["history"]
            else 0.0
        )
        # Convert theta in [-3, 3] blended with accuracy into a 0-100 readiness score
        theta_norm = max(0.0, min(1.0, (state["theta"] + 2.5) / 5.0))
        readiness = int(round((0.6 * theta_norm + 0.4 * state["accuracy"]) * 100))

        study_plan = []
        priority = 1
        for m in state["detected_misconceptions"][:3]:
            study_plan.append(
                {
                    "priority": priority,
                    "focus_type": "misconception",
                    "title": m["name"],
                    "detail": f"Detected {m['times_triggered']}× ({m['status'].title()}, {int(m['confidence']*100)}% confidence) in {m['category']}.",
                    "action": m["remediation"],
                    "urgency": "High" if m["status"] == "confirmed" else "Medium",
                }
            )
            priority += 1
        for g in gaps[:3]:
            study_plan.append(
                {
                    "priority": priority,
                    "focus_type": "concept",
                    "title": f"Strengthen {g['concept_name']}",
                    "detail": f"Current estimated mastery is {int(g['mastery']*100)}% across {g['attempts']} question(s).",
                    "action": f"Complete a focused 5-question practice set on {g['subject']} targeting {g['concept_name']}.",
                    "urgency": "High" if g["mastery"] < 0.35 else "Medium",
                }
            )
            priority += 1
        if not study_plan:
            study_plan.append(
                {
                    "priority": 1,
                    "focus_type": "concept",
                    "title": "Advance to challenge items",
                    "detail": "Strong performance across all assessed concepts with no recurring misconceptions.",
                    "action": "Try a longer cross-subject diagnostic or higher-difficulty problem set to stretch fluency.",
                    "urgency": "Low",
                }
            )

        return {
            "session_id": state["session_id"],
            "student_id": state["student_id"],
            "display_name": state["display_name"],
            "strategy": state["strategy"],
            "subject_filter": state["subject_filter"],
            "readiness_score": readiness,
            "theta": state["theta"],
            "se": state["se"],
            "accuracy": state["accuracy"],
            "questions_answered": state["questions_answered"],
            "avg_response_time_sec": round(avg_rt, 1),
            "concept_mastery": state["concept_mastery"],
            "strengths": strengths,
            "gaps": gaps,
            "detected_misconceptions": state["detected_misconceptions"],
            "study_plan": study_plan,
            "history": state["history"],
            "theta_trajectory": state["theta_trajectory"],
        }

    def get_analytics_overview(self) -> dict[str, Any]:
        ds = self.dataset
        total_resp = len(ds.responses)
        unique_students = len({r.student_id for r in ds.responses})
        overall_acc = sum(r.is_correct for r in ds.responses) / total_resp if total_resp else 0.0

        # Misconception frequency ranking
        misc_list = []
        for mid, info in ds.misconceptions.items():
            cnt = self.misc_tracker.cohort_counts.get(mid, 0)
            rate = self.misc_tracker.cohort_rates.get(mid, 0.0)
            misc_list.append(
                {
                    "misconception_id": mid,
                    "name": info.name,
                    "category": info.category,
                    "remediation": info.remediation,
                    "count": cnt,
                    "rate": round(rate * 100, 1),
                }
            )
        misc_list.sort(key=lambda x: x["count"], reverse=True)

        # Concept stats
        c_totals: dict[str, list[int]] = {cid: [] for cid in ds.concepts}
        s_totals: dict[str, list[int]] = {subj: [] for subj in ds.subjects}
        for r in ds.responses:
            q = ds.questions_by_id.get(r.question_id)
            if not q:
                continue
            c_totals[q.concept_id].append(r.is_correct)
            s_totals[q.subject].append(r.is_correct)

        concept_stats = []
        for cid, meta in sorted(ds.concepts.items()):
            vals = c_totals[cid]
            q_diffs = [self.irt.get_item_params(qid).difficulty for qid in meta["question_ids"]]
            concept_stats.append(
                {
                    "concept_id": cid,
                    "concept_name": meta["concept_name"],
                    "subject": meta["subject"],
                    "attempts": len(vals),
                    "accuracy": round((sum(vals) / len(vals)) * 100, 1) if vals else 0.0,
                    "avg_difficulty": round(sum(q_diffs) / len(q_diffs), 2) if q_diffs else 0.0,
                    "question_count": meta["question_count"],
                }
            )
        concept_stats.sort(key=lambda x: x["accuracy"])

        subject_stats = [
            {
                "subject": subj,
                "attempts": len(vals),
                "accuracy": round((sum(vals) / len(vals)) * 100, 1) if vals else 0.0,
                "error_rate": round((1 - sum(vals) / len(vals)) * 100, 1) if vals else 0.0,
            }
            for subj, vals in sorted(s_totals.items())
        ]

        item_calibration = []
        for q in ds.questions:
            params = self.irt.get_item_params(q.question_id)
            item_calibration.append(
                {
                    "question_id": q.question_id,
                    "subject": q.subject,
                    "concept_name": q.concept_name,
                    "difficulty_b": round(params.difficulty, 2),
                    "discrimination_a": round(params.discrimination, 2),
                    "accuracy": round(q.historical_summary.get("accuracy", 0.0) * 100, 1),
                    "attempts": q.historical_summary.get("attempts", 0),
                }
            )

        return {
            "kpis": {
                "total_questions": len(ds.questions),
                "total_concepts": len(ds.concepts),
                "total_misconceptions": len(ds.misconceptions),
                "historical_students": unique_students,
                "historical_responses": total_resp,
                "live_responses": self.db.get_total_live_responses(),
                "cohort_accuracy": round(overall_acc * 100, 1),
                "model_roc_auc": self.predictive_metrics.get("roc_auc", 0.5),
                "top_misconception": misc_list[0]["name"] if misc_list else "None",
            },
            "top_misconceptions": misc_list[:10],
            "concept_stats": concept_stats,
            "subject_stats": subject_stats,
            "item_calibration": item_calibration,
        }

    def get_benchmark(self, refresh: bool = False) -> dict[str, Any]:
        if not refresh:
            cached = self.db.get_benchmark_cache()
            if cached is not None:
                return cached
        result = run_benchmark(self.dataset, self.irt, self.bkt, self.misc_tracker)
        self.db.save_benchmark_cache(result)
        return result

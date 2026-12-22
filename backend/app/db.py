"""SQLite persistence layer (zero external ORM dependency, safe across Python 3.14)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import DB_PATH, DEMO_STUDENTS


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Thin repository wrapper around SQLite for students, sessions, responses, and benchmarks."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_demo_students()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS students (
                    student_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    grade_level TEXT NOT NULL DEFAULT 'Year 8',
                    archetype TEXT NOT NULL DEFAULT 'Adaptive Learner',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    student_id TEXT NOT NULL,
                    subject_filter TEXT NOT NULL DEFAULT 'All Subjects',
                    strategy TEXT NOT NULL DEFAULT 'hybrid',
                    max_questions INTEGER NOT NULL DEFAULT 10,
                    completed INTEGER NOT NULL DEFAULT 0,
                    theta REAL NOT NULL DEFAULT 0.0,
                    se REAL NOT NULL DEFAULT 1.0,
                    concept_mastery_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (student_id) REFERENCES students(student_id)
                );

                CREATE TABLE IF NOT EXISTS session_responses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    step INTEGER NOT NULL,
                    question_id TEXT NOT NULL,
                    selected_option TEXT NOT NULL,
                    is_correct INTEGER NOT NULL,
                    misconception_id TEXT,
                    response_time_ms INTEGER NOT NULL,
                    theta_after REAL NOT NULL,
                    se_after REAL NOT NULL,
                    mastery_after REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(session_id, question_id),
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS benchmark_cache (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_demo_students(self) -> None:
        now = utc_now_iso()
        with self._connect() as conn:
            for stu in DEMO_STUDENTS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO students (student_id, display_name, grade_level, archetype, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (stu["student_id"], stu["display_name"], stu["grade_level"], stu["archetype"], now),
                )

    def upsert_student(
        self,
        student_id: str,
        display_name: str,
        grade_level: str = "Year 8",
        archetype: str = "Adaptive Learner",
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
            if existing:
                return dict(existing)
            conn.execute(
                """
                INSERT INTO students (student_id, display_name, grade_level, archetype, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (student_id, display_name, grade_level, archetype, now),
            )
            return dict(conn.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone())

    def get_student(self, student_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
            return dict(row) if row else None

    def list_students(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    s.student_id,
                    s.display_name,
                    s.grade_level,
                    s.archetype,
                    COUNT(DISTINCT se.session_id) AS sessions_count,
                    COUNT(sr.id) AS total_answers,
                    COALESCE(AVG(sr.is_correct), 0.0) AS overall_accuracy,
                    (
                        SELECT se2.theta FROM sessions se2
                        WHERE se2.student_id = s.student_id
                        ORDER BY se2.updated_at DESC
                        LIMIT 1
                    ) AS latest_theta
                FROM students s
                LEFT JOIN sessions se ON se.student_id = s.student_id
                LEFT JOIN session_responses sr ON sr.session_id = se.session_id
                GROUP BY s.student_id
                ORDER BY s.created_at ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def create_session(
        self,
        *,
        session_id: str,
        student_id: str,
        subject_filter: str,
        strategy: str,
        max_questions: int,
        initial_mastery: dict[str, float],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, student_id, subject_filter, strategy, max_questions,
                    completed, theta, se, concept_mastery_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 0, 0.0, 1.0, ?, ?, ?)
                """,
                (session_id, student_id, subject_filter, strategy, max_questions, json.dumps(initial_mastery), now, now),
            )
            return self.get_session_raw(session_id, conn=conn)  # type: ignore[return-value]

    def get_session_raw(self, session_id: str, conn: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        if conn is not None:
            row = conn.execute(
                """
                SELECT se.*, st.display_name, st.grade_level
                FROM sessions se
                JOIN students st ON st.student_id = se.student_id
                WHERE se.session_id = ?
                """,
                (session_id,),
            ).fetchone()
            return dict(row) if row else None
        with self._connect() as c:
            return self.get_session_raw(session_id, conn=c)

    def get_session_responses(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM session_responses WHERE session_id = ? ORDER BY step ASC",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_response(
        self,
        *,
        session_id: str,
        step: int,
        question_id: str,
        selected_option: str,
        is_correct: int,
        misconception_id: str | None,
        response_time_ms: int,
        theta_after: float,
        se_after: float,
        mastery_after: float,
        concept_mastery: dict[str, float],
        completed: bool,
    ) -> None:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO session_responses (
                    session_id, step, question_id, selected_option, is_correct,
                    misconception_id, response_time_ms, theta_after, se_after,
                    mastery_after, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    step,
                    question_id,
                    selected_option,
                    is_correct,
                    misconception_id,
                    response_time_ms,
                    theta_after,
                    se_after,
                    mastery_after,
                    now,
                ),
            )
            conn.execute(
                """
                UPDATE sessions
                SET theta = ?, se = ?, concept_mastery_json = ?, completed = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (theta_after, se_after, json.dumps(concept_mastery), int(completed), now, session_id),
            )

    def get_total_live_responses(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM session_responses").fetchone()
            return int(row["cnt"]) if row else 0

    def get_benchmark_cache(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload_json FROM benchmark_cache WHERE id = 1").fetchone()
            if not row:
                return None
            return json.loads(row["payload_json"])

    def save_benchmark_cache(self, payload: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO benchmark_cache (id, payload_json, created_at)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET payload_json = excluded.payload_json, created_at = excluded.created_at
                """,
                (json.dumps(payload), now),
            )

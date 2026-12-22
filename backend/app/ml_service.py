"""Service layer integrating backend/ml/ with SQLite persistence for diagnostic routes."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    AUTH_SECRET,
    DB_PATH,
    DATA_DIR,
    SUPABASE_KEY,
    SUPABASE_URL,
)
from app.security import create_access_token, hash_password, verify_password
from app.supabase_client import SupabaseStore
from ml.data_loader import DiagnosticDataset, MisconceptionRecord, QuestionRecord, ResponseRecord, load_dataset
from ml.evaluate import run_full_evaluation
from ml.knowledge_tracing import IRTItemParameters, KnowledgeTracer, StudentKnowledgeState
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
        supabase_store: SupabaseStore | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if supabase_store is not None:
            self.supabase = supabase_store
        else:
            # Avoid polluting the live Supabase project during isolated pytest temp-db runs
            is_default_db = Path(db_path).resolve() == Path(DB_PATH).resolve()
            self.supabase = SupabaseStore(
                url=SUPABASE_URL,
                key=SUPABASE_KEY,
                enabled=is_default_db,
            )
            if self.supabase.enabled:
                self.supabase.ping()
        self.cloud_only = bool(self.supabase.enabled)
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
        self._benchmark_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
        if not self.cloud_only:
            self._init_schema()
        self._seed_admin_user()
        self._load_custom_questions()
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
                    track_filter TEXT NOT NULL DEFAULT 'All Tracks',
                    subject_filter TEXT NOT NULL DEFAULT 'All Subjects',
                    subject_filters_json TEXT NOT NULL DEFAULT '[]',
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

                CREATE TABLE IF NOT EXISTS ml_users (
                    user_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE CHECK(length(trim(email)) > 0),
                    password_hash TEXT NOT NULL CHECK(length(trim(password_hash)) > 0),
                    role TEXT NOT NULL DEFAULT 'user',
                    learning_goal TEXT NOT NULL DEFAULT '',
                    preferred_track TEXT NOT NULL DEFAULT 'All Tracks',
                    preferred_subjects_json TEXT NOT NULL DEFAULT '[]',
                    created_by TEXT NOT NULL DEFAULT 'self',
                    created_at TEXT NOT NULL,
                    last_login_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ml_custom_questions (
                    question_id TEXT PRIMARY KEY,
                    track TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    concept_id TEXT NOT NULL,
                    concept_name TEXT NOT NULL,
                    question_text TEXT NOT NULL,
                    options_json TEXT NOT NULL,
                    correct_option TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    misconception_name TEXT NOT NULL,
                    created_by TEXT NOT NULL DEFAULT 'user',
                    created_at TEXT NOT NULL
                );
                """
            )
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(ml_sessions)").fetchall()}
            if "track_filter" not in cols:
                conn.execute("ALTER TABLE ml_sessions ADD COLUMN track_filter TEXT NOT NULL DEFAULT 'All Tracks'")
            if "subject_filters_json" not in cols:
                conn.execute("ALTER TABLE ml_sessions ADD COLUMN subject_filters_json TEXT NOT NULL DEFAULT '[]'")
            ucols = {row["name"] for row in conn.execute("PRAGMA table_info(ml_users)").fetchall()}
            if "email" not in ucols:
                conn.execute("ALTER TABLE ml_users ADD COLUMN email TEXT")
                conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ml_users_email ON ml_users(email)")
            if "password_hash" not in ucols:
                conn.execute("ALTER TABLE ml_users ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''")
            if "role" not in ucols:
                conn.execute("ALTER TABLE ml_users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")

    def _public_user_dict(self, row: Any, *, sessions_count: int = 0) -> dict[str, Any]:
        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "email": row["email"] or "",
            "role": row["role"] or "user",
            "learning_goal": row["learning_goal"] or "",
            "preferred_track": row["preferred_track"] or "All Tracks",
            "preferred_subjects": json.loads(row["preferred_subjects_json"] or "[]"),
            "sessions_count": sessions_count,
            "last_login_at": row["last_login_at"],
        }

    def _issue_auth_response(self, row: Any, *, sessions_count: int = 0) -> dict[str, Any]:
        user = self._public_user_dict(row, sessions_count=sessions_count)
        token = create_access_token(
            user_id=user["user_id"],
            username=user["username"],
            email=user["email"],
            role=user["role"],
            secret=AUTH_SECRET,
        )
        return {"token": token, "token_type": "bearer", "user": user}

    def _seed_admin_user(self) -> None:
        if not ADMIN_EMAIL or not ADMIN_PASSWORD:
            return
        now = _utc_now()
        if self.cloud_only:
            users = self.supabase.select("ml_users", {"select": "*"})
            existing = next(
                (
                    u for u in users
                    if (u.get("email") or "").lower() == ADMIN_EMAIL.lower()
                    or (u.get("username") or "").lower() == ADMIN_USERNAME.lower()
                ),
                None,
            )
            if existing:
                if existing.get("role") != "admin" or not existing.get("password_hash"):
                    self.supabase.update(
                        "ml_users",
                        {"user_id": existing["user_id"]},
                        {"role": "admin", "email": ADMIN_EMAIL.lower(), "password_hash": hash_password(ADMIN_PASSWORD)},
                    )
                return
            self.supabase.upsert(
                "ml_users",
                {
                    "user_id": "usr-admin-seed",
                    "username": ADMIN_USERNAME,
                    "email": ADMIN_EMAIL.lower(),
                    "password_hash": hash_password(ADMIN_PASSWORD),
                    "role": "admin",
                    "learning_goal": "Platform administration & learner analytics",
                    "preferred_track": "All Tracks",
                    "preferred_subjects_json": "[]",
                    "created_by": "system",
                    "created_at": now,
                    "last_login_at": now,
                },
                on_conflict="user_id",
            )
            return

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM ml_users WHERE lower(email) = ? OR lower(username) = ?",
                (ADMIN_EMAIL.lower(), ADMIN_USERNAME.lower()),
            ).fetchone()
            if existing:
                if existing["role"] != "admin" or not existing["password_hash"]:
                    conn.execute(
                        "UPDATE ml_users SET role = 'admin', email = ?, password_hash = ? WHERE user_id = ?",
                        (ADMIN_EMAIL.lower(), hash_password(ADMIN_PASSWORD), existing["user_id"]),
                    )
                return
            user_id = "usr-admin-seed"
            pw_hash = hash_password(ADMIN_PASSWORD)
            conn.execute(
                """
                INSERT INTO ml_users (
                    user_id, username, email, password_hash, role,
                    learning_goal, preferred_track, preferred_subjects_json,
                    created_by, created_at, last_login_at
                )
                VALUES (?, ?, ?, ?, 'admin', 'Platform administration & learner analytics', 'All Tracks', '[]', 'system', ?, ?)
                """,
                (user_id, ADMIN_USERNAME, ADMIN_EMAIL.lower(), pw_hash, now, now),
            )
            row = conn.execute("SELECT * FROM ml_users WHERE user_id = ?", (user_id,)).fetchone()

        self.supabase.upsert(
            "ml_users",
            {
                "user_id": row["user_id"],
                "username": row["username"],
                "email": row["email"],
                "password_hash": row["password_hash"],
                "role": row["role"],
                "learning_goal": row["learning_goal"],
                "preferred_track": row["preferred_track"],
                "preferred_subjects_json": row["preferred_subjects_json"],
                "created_by": row["created_by"],
                "created_at": row["created_at"],
                "last_login_at": row["last_login_at"],
            },
            on_conflict="user_id",
        )

    def register_user(
        self,
        *,
        username: str,
        email: str,
        password: str,
        learning_goal: str = "",
        preferred_track: str = "All Tracks",
        preferred_subjects: list[str] | None = None,
    ) -> dict[str, Any]:
        clean_name = " ".join(username.strip().split())
        clean_email = email.strip().lower()
        if len(clean_name) < 2:
            raise ValueError("Username must be at least 2 characters.")
        if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
            raise ValueError("Please provide a valid email address.")
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters.")

        clean_subjects = [s.strip() for s in (preferred_subjects or []) if s and s.strip()]
        now = _utc_now()
        user_id = f"usr-{uuid.uuid4().hex[:8]}"
        pw_hash = hash_password(password)

        if self.cloud_only:
            users = self.supabase.select("ml_users", {"select": "user_id,username,email"})
            if any((u.get("email") or "").lower() == clean_email for u in users):
                raise ValueError("An account with this email already exists.")
            if any((u.get("username") or "").lower() == clean_name.lower() for u in users):
                raise ValueError("This username is already taken.")
            row = {
                "user_id": user_id,
                "username": clean_name,
                "email": clean_email,
                "password_hash": pw_hash,
                "role": "user",
                "learning_goal": learning_goal.strip(),
                "preferred_track": preferred_track or "All Tracks",
                "preferred_subjects_json": json.dumps(clean_subjects),
                "created_by": "self",
                "created_at": now,
                "last_login_at": now,
            }
            if not self.supabase.upsert("ml_users", row, on_conflict="user_id"):
                raise RuntimeError(f"Failed to save user to Supabase: {self.supabase.last_error}")
            return self._issue_auth_response(row, sessions_count=0)

        with self._connect() as conn:
            dup_email = conn.execute("SELECT 1 FROM ml_users WHERE lower(email) = ?", (clean_email,)).fetchone()
            if dup_email:
                raise ValueError("An account with this email already exists.")
            dup_name = conn.execute("SELECT 1 FROM ml_users WHERE lower(username) = ?", (clean_name.lower(),)).fetchone()
            if dup_name:
                raise ValueError("This username is already taken.")

            conn.execute(
                """
                INSERT INTO ml_users (
                    user_id, username, email, password_hash, role,
                    learning_goal, preferred_track, preferred_subjects_json,
                    created_by, created_at, last_login_at
                )
                VALUES (?, ?, ?, ?, 'user', ?, ?, ?, 'self', ?, ?)
                """,
                (
                    user_id,
                    clean_name,
                    clean_email,
                    pw_hash,
                    learning_goal.strip(),
                    preferred_track or "All Tracks",
                    json.dumps(clean_subjects),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM ml_users WHERE user_id = ?", (user_id,)).fetchone()

        self.supabase.upsert(
            "ml_users",
            {
                "user_id": row["user_id"],
                "username": row["username"],
                "email": row["email"],
                "password_hash": row["password_hash"],
                "role": row["role"],
                "learning_goal": row["learning_goal"],
                "preferred_track": row["preferred_track"],
                "preferred_subjects_json": row["preferred_subjects_json"],
                "created_by": row["created_by"],
                "created_at": row["created_at"],
                "last_login_at": row["last_login_at"],
            },
            on_conflict="user_id",
        )
        return self._issue_auth_response(row, sessions_count=0)

    def authenticate_user(self, *, identifier: str, password: str) -> dict[str, Any]:
        clean = identifier.strip().lower()
        if not clean or not password:
            raise ValueError("Email/username and password are required.")

        now = _utc_now()
        if self.cloud_only:
            users = self.supabase.select("ml_users", {"select": "*"})
            row = next(
                (
                    u for u in users
                    if (u.get("email") or "").lower() == clean
                    or (u.get("username") or "").lower() == clean
                ),
                None,
            )
            if not row or not verify_password(password, row.get("password_hash") or ""):
                raise PermissionError("Invalid email/username or password.")
            self.supabase.update("ml_users", {"user_id": row["user_id"]}, {"last_login_at": now})
            row = {**row, "last_login_at": now}
            sessions = self.supabase.select("ml_sessions", {"select": "session_id,learner_id,learner_name"})
            sessions_cnt = sum(
                1 for s in sessions
                if s.get("learner_id") == row["user_id"] or (s.get("learner_name") or "").lower() == row["username"].lower()
            )
            return self._issue_auth_response(row, sessions_count=sessions_cnt)

        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM ml_users WHERE lower(email) = ? OR lower(username) = ?",
                (clean, clean),
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                raise PermissionError("Invalid email/username or password.")
            conn.execute("UPDATE ml_users SET last_login_at = ? WHERE user_id = ?", (now, row["user_id"]))
            row = conn.execute("SELECT * FROM ml_users WHERE user_id = ?", (row["user_id"],)).fetchone()
            sessions_cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM ml_sessions WHERE learner_id = ? OR lower(learner_name) = ?",
                (row["user_id"], row["username"].lower()),
            ).fetchone()["c"]

        self.supabase.update("ml_users", {"user_id": row["user_id"]}, {"last_login_at": now})
        return self._issue_auth_response(row, sessions_count=sessions_cnt)

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        if self.cloud_only:
            rows = self.supabase.select("ml_users", {"select": "*", "user_id": f"eq.{user_id}", "limit": "1"})
            if not rows:
                return None
            row = rows[0]
            sessions = self.supabase.select("ml_sessions", {"select": "session_id,learner_id,learner_name"})
            sessions_cnt = sum(
                1 for s in sessions
                if s.get("learner_id") == row["user_id"] or (s.get("learner_name") or "").lower() == (row.get("username") or "").lower()
            )
            return self._public_user_dict(row, sessions_count=sessions_cnt)

        with self._connect() as conn:
            row = conn.execute("SELECT * FROM ml_users WHERE user_id = ?", (user_id,)).fetchone()
            if not row:
                return None
            sessions_cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM ml_sessions WHERE learner_id = ? OR lower(learner_name) = ?",
                (row["user_id"], row["username"].lower()),
            ).fetchone()["c"]
        return self._public_user_dict(row, sessions_count=sessions_cnt)

    def _register_question_in_memory(self, q_rec: QuestionRecord, difficulty: float = 0.0) -> None:
        if q_rec.question_id in self.dataset.questions_by_id:
            return
        self.dataset.questions.append(q_rec)
        self.dataset.questions_by_id[q_rec.question_id] = q_rec
        if q_rec.subject not in self.dataset.subjects:
            self.dataset.subjects.append(q_rec.subject)
            self.dataset.subjects.sort()
        if q_rec.track not in self.dataset.tracks:
            self.dataset.tracks.append(q_rec.track)
            self.dataset.tracks.sort()
        ts_list = self.dataset.track_subjects.setdefault(q_rec.track, [])
        if q_rec.subject not in ts_list:
            ts_list.append(q_rec.subject)
            ts_list.sort()
        if q_rec.concept_id not in self.dataset.concepts:
            self.dataset.concepts[q_rec.concept_id] = {
                "concept_id": q_rec.concept_id,
                "concept_name": q_rec.concept_name,
                "subject": q_rec.subject,
                "track": q_rec.track,
                "question_ids": [],
                "misconception_ids": [],
                "question_count": 0,
            }
        c_meta = self.dataset.concepts[q_rec.concept_id]
        c_meta["question_ids"].append(q_rec.question_id)
        c_meta["question_count"] = len(c_meta["question_ids"])
        for m in q_rec.misconception_map.values():
            self.dataset.misconceptions[m.misconception_id] = m
            if m.misconception_id not in c_meta["misconception_ids"]:
                c_meta["misconception_ids"].append(m.misconception_id)
        self.kt.irt.items[q_rec.question_id] = IRTItemParameters(difficulty=difficulty, discrimination=1.35)

    def _load_custom_questions(self) -> None:
        if self.cloud_only:
            rows = self.supabase.select("ml_custom_questions", {"select": "*", "order": "created_at.asc"})
        else:
            with self._connect() as conn:
                rows = conn.execute("SELECT * FROM ml_custom_questions ORDER BY created_at ASC").fetchall()
        for r in rows:
            options = json.loads(r["options_json"])
            correct = r["correct_option"]
            mid = f"M-CUSTOM-{r['question_id']}"
            m_rec = MisconceptionRecord(
                misconception_id=mid,
                name=r["misconception_name"],
                category=r["subject"],
                remediation=r["explanation"] or "Review the worked solution carefully.",
            )
            mmap = {opt: m_rec for opt in ("A", "B", "C", "D") if opt != correct}
            q_rec = QuestionRecord(
                question_id=r["question_id"],
                track=r["track"],
                subject=r["subject"],
                concept_id=r["concept_id"],
                concept_name=r["concept_name"],
                question_text=r["question_text"],
                options=options,
                correct_option=correct,
                explanation=r["explanation"],
                misconception_map=mmap,
            )
            self._register_question_in_memory(q_rec)

    def login_user(
        self,
        *,
        username: str,
        learning_goal: str = "",
        preferred_track: str = "All Tracks",
        preferred_subjects: list[str] | None = None,
    ) -> dict[str, Any]:
        clean_name = " ".join(username.strip().split())
        if not clean_name:
            raise ValueError("Username cannot be empty.")
        clean_subjects = [s.strip() for s in (preferred_subjects or []) if s and s.strip()]
        now = _utc_now()
        key = clean_name.lower()

        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM ml_users WHERE lower(username) = ?", (key,)).fetchone()
            if existing:
                user_id = existing["user_id"]
                new_goal = learning_goal.strip() if learning_goal.strip() else existing["learning_goal"]
                new_track = preferred_track if preferred_track else existing["preferred_track"]
                new_subj_json = json.dumps(clean_subjects) if clean_subjects else existing["preferred_subjects_json"]
                conn.execute(
                    """
                    UPDATE ml_users
                    SET username = ?, learning_goal = ?, preferred_track = ?,
                        preferred_subjects_json = ?, last_login_at = ?
                    WHERE user_id = ?
                    """,
                    (clean_name, new_goal, new_track, new_subj_json, now, user_id),
                )
            else:
                user_id = f"usr-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    """
                    INSERT INTO ml_users (
                        user_id, username, learning_goal, preferred_track,
                        preferred_subjects_json, created_by, created_at, last_login_at
                    )
                    VALUES (?, ?, ?, ?, ?, 'self', ?, ?)
                    """,
                    (user_id, clean_name, learning_goal.strip(), preferred_track, json.dumps(clean_subjects), now, now),
                )
            row = conn.execute("SELECT * FROM ml_users WHERE user_id = ?", (user_id,)).fetchone()
            sessions_cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM ml_sessions WHERE learner_name = ? OR learner_id = ?",
                (clean_name, user_id),
            ).fetchone()["c"]

        self.supabase.upsert(
            "ml_users",
            {
                "user_id": row["user_id"],
                "username": row["username"],
                "learning_goal": row["learning_goal"],
                "preferred_track": row["preferred_track"],
                "preferred_subjects_json": row["preferred_subjects_json"],
                "created_by": row["created_by"],
                "created_at": row["created_at"],
                "last_login_at": row["last_login_at"],
            },
            on_conflict="user_id",
        )

        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "learning_goal": row["learning_goal"],
            "preferred_track": row["preferred_track"],
            "preferred_subjects": json.loads(row["preferred_subjects_json"] or "[]"),
            "sessions_count": sessions_cnt,
            "last_login_at": row["last_login_at"],
        }

    def list_users(self) -> list[dict[str, Any]]:
        if self.cloud_only:
            rows = self.supabase.select("ml_users", {"select": "*", "order": "last_login_at.desc", "limit": "12"})
        else:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM ml_users ORDER BY last_login_at DESC LIMIT 12"
                ).fetchall()
        return [
            {
                "user_id": r["user_id"],
                "username": r["username"],
                "learning_goal": r["learning_goal"],
                "preferred_track": r["preferred_track"],
                "preferred_subjects": json.loads(r["preferred_subjects_json"] or "[]"),
                "last_login_at": r["last_login_at"],
            }
            for r in rows
        ]

    def add_custom_question(
        self,
        *,
        track: str,
        subject: str,
        concept_name: str,
        question_text: str,
        options: dict[str, str],
        correct_option: str,
        explanation: str,
        misconception_name: str,
        created_by: str = "user",
    ) -> dict[str, Any]:
        qid = f"CUST-{uuid.uuid4().hex[:6].upper()}"
        concept_slug = "".join(ch if ch.isalnum() else "-" for ch in concept_name.upper()).strip("-")[:14] or "TOPIC"
        cid = f"C-CUST-{concept_slug}"
        clean_opts = {k.upper(): v.strip() for k, v in options.items()}
        corr = correct_option.upper()
        if set(clean_opts.keys()) != {"A", "B", "C", "D"} or any(not v for v in clean_opts.values()):
            raise ValueError("All four options A, B, C, and D must be non-empty.")
        if corr not in clean_opts:
            raise ValueError("correct_option must be A, B, C, or D.")

        now = _utc_now()
        if not self.cloud_only:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO ml_custom_questions (
                        question_id, track, subject, concept_id, concept_name,
                        question_text, options_json, correct_option, explanation,
                        misconception_name, created_by, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        qid,
                        track.strip(),
                        subject.strip(),
                        cid,
                        concept_name.strip(),
                        question_text.strip(),
                        json.dumps(clean_opts, ensure_ascii=False),
                        corr,
                        explanation.strip() or f"Option {corr} is correct.",
                        misconception_name.strip() or f"Common error on {concept_name.strip()}",
                        created_by.strip() or "user",
                        now,
                    ),
                )

        self.supabase.upsert(
            "ml_custom_questions",
            {
                "question_id": qid,
                "track": track.strip(),
                "subject": subject.strip(),
                "concept_id": cid,
                "concept_name": concept_name.strip(),
                "question_text": question_text.strip(),
                "options_json": json.dumps(clean_opts, ensure_ascii=False),
                "correct_option": corr,
                "explanation": explanation.strip() or f"Option {corr} is correct.",
                "misconception_name": misconception_name.strip() or f"Common error on {concept_name.strip()}",
                "created_by": created_by.strip() or "user",
                "created_at": now,
            },
            on_conflict="question_id",
        )

        mid = f"M-CUSTOM-{qid}"
        m_rec = MisconceptionRecord(
            misconception_id=mid,
            name=misconception_name.strip() or f"Common error on {concept_name.strip()}",
            category=subject.strip(),
            remediation=explanation.strip() or "Review the worked solution carefully.",
        )
        q_rec = QuestionRecord(
            question_id=qid,
            track=track.strip(),
            subject=subject.strip(),
            concept_id=cid,
            concept_name=concept_name.strip(),
            question_text=question_text.strip(),
            options=clean_opts,
            correct_option=corr,
            explanation=explanation.strip() or f"Option {corr} is correct.",
            misconception_map={opt: m_rec for opt in ("A", "B", "C", "D") if opt != corr},
        )
        self._register_question_in_memory(q_rec)
        return {
            "question_id": qid,
            "track": q_rec.track,
            "subject": q_rec.subject,
            "concept_id": q_rec.concept_id,
            "concept_name": q_rec.concept_name,
            "question_text": q_rec.question_text,
        }

    def _seed_startup_data(self) -> None:
        """Seed one deterministic sample learner session if no ml_sessions exist yet."""
        if self.cloud_only:
            rows = self.supabase.select("ml_sessions", {"select": "session_id", "order": "created_at.asc", "limit": "1"})
            if rows:
                self.seeded_session_id = rows[0]["session_id"]
                return
        else:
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
            "tracks": self.dataset.tracks,
            "track_subjects": self.dataset.track_subjects,
            "subjects": self.dataset.subjects,
            "seeded_session_id": self.seeded_session_id,
            "storage_mode": "supabase_cloud_only" if self.cloud_only else "sqlite_local",
            "supabase": self.supabase.status_info(),
        }

    def get_concepts(self) -> dict[str, Any]:
        concepts_out = []
        for cid, meta in sorted(self.dataset.concepts.items(), key=lambda kv: (kv[1].get("track", ""), kv[1]["subject"], kv[1]["concept_name"])):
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
                    "track": meta.get("track", "School Foundation"),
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
            "tracks": self.dataset.tracks,
            "track_subjects": self.dataset.track_subjects,
            "subjects": self.dataset.subjects,
            "total_concepts": len(concepts_out),
            "total_misconceptions": len(self.dataset.misconceptions),
            "concepts": concepts_out,
        }

    def _load_session_and_state(
        self, session_id: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]], StudentKnowledgeState, list[ResponseRecord], set[str]]:
        if self.cloud_only:
            sess_rows = self.supabase.select("ml_sessions", {"select": "*", "session_id": f"eq.{session_id}", "limit": "1"})
            if not sess_rows:
                raise KeyError(f"Session not found: {session_id}")
            sess = dict(sess_rows[0])
            ans_rows = self.supabase.select(
                "ml_session_answers",
                {"select": "*", "session_id": f"eq.{session_id}", "order": "step.asc"},
            )
            rows = [dict(r) for r in ans_rows]
        else:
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
            "track": q.track,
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
                "projected_candidates": decision.projected_candidates,
            },
        }

    def start_session(
        self,
        *,
        learner_id: str | None = None,
        learner_name: str = "Learner",
        track_filter: str = "All Tracks",
        subject_filter: str = "All Subjects",
        subject_filters: list[str] | None = None,
        max_questions: int = 8,
        strategy: str = "active_eig",
    ) -> dict[str, Any]:
        clean_subjects = [s.strip() for s in (subject_filters or []) if s and s.strip() and s.strip() != "All Subjects"]
        allowed_subjects = (
            set(clean_subjects)
            if clean_subjects
            else ({subject_filter} if subject_filter and subject_filter != "All Subjects" else None)
        )
        available = [
            q for q in self.dataset.questions
            if (track_filter == "All Tracks" or q.track == track_filter)
            and (allowed_subjects is None or q.subject in allowed_subjects)
        ]
        if not available:
            raise ValueError(
                f"No questions available for track='{track_filter}' and subjects={clean_subjects or subject_filter}."
            )

        scope_label = ", ".join(clean_subjects) if clean_subjects else subject_filter
        capped = max(1, min(max_questions, len(available)))
        session_id = f"diag-{uuid.uuid4().hex[:10]}"
        lid = learner_id.strip() if learner_id else f"lrn-{uuid.uuid4().hex[:8]}"
        state = self.kt.new_state()
        decision = self.selector.select_next(
            state,
            answered_ids=set(),
            student_history=[],
            strategy=strategy,
            track_filter=track_filter,
            subject_filter=subject_filter,
            subject_filters=clean_subjects or None,
        )
        assert decision is not None

        now = _utc_now()
        if not self.cloud_only:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO ml_sessions (
                        session_id, learner_id, learner_name, track_filter, subject_filter,
                        subject_filters_json, strategy, max_questions, completed, current_question_id,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                    """,
                    (
                        session_id,
                        lid,
                        learner_name.strip() or "Learner",
                        track_filter,
                        scope_label,
                        json.dumps(clean_subjects),
                        strategy,
                        capped,
                        decision.question.question_id,
                        now,
                        now,
                    ),
                )

        self.supabase.upsert(
            "ml_sessions",
            {
                "session_id": session_id,
                "learner_id": lid,
                "learner_name": learner_name.strip() or "Learner",
                "track_filter": track_filter,
                "subject_filter": scope_label,
                "subject_filters_json": json.dumps(clean_subjects),
                "strategy": strategy,
                "max_questions": capped,
                "completed": 0,
                "current_question_id": decision.question.question_id,
                "created_at": now,
                "updated_at": now,
            },
            on_conflict="session_id",
        )

        return {
            "session_id": session_id,
            "learner_id": lid,
            "learner_name": learner_name.strip() or "Learner",
            "track_filter": track_filter,
            "subject_filter": scope_label,
            "subject_filters": clean_subjects,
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
            saved_subjects = json.loads(sess.get("subject_filters_json") or "[]")
            next_decision = self.selector.select_next(
                state_after,
                answered_ids=new_answered,
                student_history=new_history,
                strategy=sess["strategy"],
                track_filter=sess.get("track_filter", "All Tracks"),
                subject_filter=sess["subject_filter"],
                subject_filters=saved_subjects or None,
            )

        completed = next_decision is None or step >= sess["max_questions"]
        now = _utc_now()
        if not self.cloud_only:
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

        self.supabase.upsert(
            "ml_session_answers",
            {
                "session_id": session_id,
                "step": step,
                "question_id": qid,
                "selected_option": opt,
                "correct_option": q.correct_option,
                "is_correct": int(is_correct),
                "misconception_id": misc_id,
                "response_time_ms": response_time_ms,
                "theta_after": state_after.theta,
                "se_after": state_after.se,
                "concept_mastery_after": mastery_after,
                "created_at": now,
            },
            on_conflict="session_id,question_id",
        )
        self.supabase.update(
            "ml_sessions",
            {"session_id": session_id},
            {
                "completed": int(completed),
                "current_question_id": None if completed else next_decision.question.question_id,
                "updated_at": now,
            },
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
                    "track": meta.get("track", "School Foundation"),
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

        track_filter = sess.get("track_filter", "All Tracks")
        saved_subjects = set(json.loads(sess.get("subject_filters_json") or "[]"))
        unassessed = [
            c for c in concept_breakdown
            if c["attempts"] == 0
            and (track_filter == "All Tracks" or c["track"] == track_filter)
            and (not saved_subjects or c["subject"] in saved_subjects)
        ]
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
            "track_filter": track_filter,
            "subject_filter": sess["subject_filter"],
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
        cache_key = (round(test_ratio, 3), int(n_sim_students), int(horizon), int(seed), len(self.dataset.questions))
        if cache_key in self._benchmark_cache:
            return self._benchmark_cache[cache_key]
        report = run_full_evaluation(
            dataset=self.dataset,
            test_ratio=test_ratio,
            n_sim_students=n_sim_students,
            horizon=horizon,
            seed=seed,
        )
        result = report.to_dict()
        self._benchmark_cache[cache_key] = result
        return result

    def get_admin_overview(self) -> dict[str, Any]:
        if self.cloud_only:
            users = self.supabase.select("ml_users", {"select": "*", "order": "last_login_at.desc"})
            sessions = self.supabase.select("ml_sessions", {"select": "*", "order": "updated_at.desc"})
            answers = self.supabase.select("ml_session_answers", {"select": "*", "order": "created_at.desc"})
        else:
            with self._connect() as conn:
                users = conn.execute("SELECT * FROM ml_users ORDER BY last_login_at DESC").fetchall()
                sessions = conn.execute("SELECT * FROM ml_sessions ORDER BY updated_at DESC").fetchall()
                answers = conn.execute("SELECT * FROM ml_session_answers ORDER BY created_at DESC").fetchall()

        total_users = sum(1 for u in users if (u["role"] or "user") != "admin")
        total_sessions = len(sessions)
        completed_sessions = sum(1 for s in sessions if s["completed"])
        total_answers = len(answers)
        correct_answers = sum(1 for a in answers if a["is_correct"])
        avg_accuracy = round((correct_answers / total_answers) * 100, 1) if total_answers else 0.0

        latest_theta_by_session: dict[str, float] = {}
        for a in answers:
            latest_theta_by_session.setdefault(a["session_id"], float(a["theta_after"]))
        avg_theta = (
            round(sum(latest_theta_by_session.values()) / len(latest_theta_by_session), 2)
            if latest_theta_by_session
            else 0.0
        )

        # Accuracy by track & subject
        track_stats: dict[str, list[int]] = {}
        subject_stats: dict[str, list[int]] = {}
        question_stats: dict[str, dict[str, Any]] = {}
        misc_counts: dict[str, int] = {}

        for a in answers:
            q = self.dataset.questions_by_id.get(a["question_id"])
            corr = int(a["is_correct"])
            if q:
                ts = track_stats.setdefault(q.track, [0, 0])
                ts[0] += corr
                ts[1] += 1
                ss = subject_stats.setdefault(q.subject, [0, 0])
                ss[0] += corr
                ss[1] += 1
                qs = question_stats.setdefault(
                    q.question_id,
                    {
                        "question_id": q.question_id,
                        "track": q.track,
                        "subject": q.subject,
                        "concept_name": q.concept_name,
                        "question_text": q.question_text,
                        "attempts": 0,
                        "correct": 0,
                    },
                )
                qs["attempts"] += 1
                qs["correct"] += corr
            mid = a["misconception_id"]
            if mid:
                misc_counts[mid] = misc_counts.get(mid, 0) + 1

        accuracy_by_track = sorted(
            [
                {"track": k, "accuracy": round((v[0] / v[1]) * 100, 1), "attempts": v[1]}
                for k, v in track_stats.items()
            ],
            key=lambda x: x["attempts"],
            reverse=True,
        )
        accuracy_by_subject = sorted(
            [
                {"subject": k, "accuracy": round((v[0] / v[1]) * 100, 1), "attempts": v[1]}
                for k, v in subject_stats.items()
            ],
            key=lambda x: x["accuracy"],
        )[:10]

        hardest_questions = sorted(
            [
                {
                    **qs,
                    "accuracy": round((qs["correct"] / qs["attempts"]) * 100, 1),
                }
                for qs in question_stats.values()
            ],
            key=lambda x: (x["accuracy"], -x["attempts"]),
        )[:8]

        top_misconceptions = []
        for mid, count in sorted(misc_counts.items(), key=lambda kv: kv[1], reverse=True)[:8]:
            m = self.dataset.misconceptions.get(mid)
            top_misconceptions.append(
                {
                    "misconception_id": mid,
                    "name": m.name if m else mid,
                    "category": m.category if m else "General",
                    "count": count,
                    "remediation": m.remediation if m else "",
                }
            )

        session_ans_map: dict[str, list[Any]] = {}
        for a in answers:
            session_ans_map.setdefault(a["session_id"], []).append(a)

        recent_sessions = []
        for s in sessions[:10]:
            s_ans = session_ans_map.get(s["session_id"], [])
            s_acc = round((sum(int(a["is_correct"]) for a in s_ans) / len(s_ans)) * 100, 1) if s_ans else 0.0
            recent_sessions.append(
                {
                    "session_id": s["session_id"],
                    "learner_id": s["learner_id"],
                    "learner_name": s["learner_name"],
                    "track_filter": s["track_filter"],
                    "subject_filter": s["subject_filter"],
                    "strategy": s["strategy"],
                    "questions_answered": len(s_ans),
                    "accuracy": s_acc,
                    "latest_theta": round(latest_theta_by_session.get(s["session_id"], 0.0), 2),
                    "completed": bool(s["completed"]),
                    "updated_at": s["updated_at"],
                }
            )

        return {
            "totals": {
                "total_users": total_users,
                "total_sessions": total_sessions,
                "completed_sessions": completed_sessions,
                "total_answers": total_answers,
                "avg_accuracy": avg_accuracy,
                "avg_theta": avg_theta,
                "misconceptions_caught": sum(misc_counts.values()),
            },
            "accuracy_by_track": accuracy_by_track,
            "accuracy_by_subject": accuracy_by_subject,
            "top_misconceptions": top_misconceptions,
            "hardest_questions": hardest_questions,
            "recent_sessions": recent_sessions,
        }

    def get_admin_users(self) -> list[dict[str, Any]]:
        if self.cloud_only:
            users = self.supabase.select("ml_users", {"select": "*", "order": "last_login_at.desc"})
            sessions = self.supabase.select("ml_sessions", {"select": "*", "order": "updated_at.desc"})
            answers = self.supabase.select("ml_session_answers", {"select": "*", "order": "created_at.desc"})
        else:
            with self._connect() as conn:
                users = conn.execute("SELECT * FROM ml_users ORDER BY last_login_at DESC").fetchall()
                sessions = conn.execute("SELECT * FROM ml_sessions ORDER BY updated_at DESC").fetchall()
                answers = conn.execute("SELECT * FROM ml_session_answers ORDER BY created_at DESC").fetchall()

        ans_by_session: dict[str, list[Any]] = {}
        for a in answers:
            ans_by_session.setdefault(a["session_id"], []).append(a)

        out: list[dict[str, Any]] = []
        seen_learner_keys: set[str] = set()

        for u in users:
            uid = u["user_id"]
            uname = u["username"]
            seen_learner_keys.add(uid)
            seen_learner_keys.add(uname.lower())
            u_sessions = [
                s for s in sessions
                if s["learner_id"] == uid or (s["learner_name"] or "").lower() == uname.lower()
            ]
            u_answers = [a for s in u_sessions for a in ans_by_session.get(s["session_id"], [])]
            u_answers.sort(key=lambda r: r["created_at"], reverse=True)
            total_a = len(u_answers)
            correct_a = sum(int(a["is_correct"]) for a in u_answers)
            misc_cnt = sum(1 for a in u_answers if a["misconception_id"])
            last_active = u_sessions[0]["updated_at"] if u_sessions else u["last_login_at"]
            out.append(
                {
                    "user_id": uid,
                    "username": uname,
                    "email": u["email"] or "",
                    "role": u["role"] or "user",
                    "learning_goal": u["learning_goal"] or "",
                    "preferred_track": u["preferred_track"] or "All Tracks",
                    "preferred_subjects": json.loads(u["preferred_subjects_json"] or "[]"),
                    "sessions_count": len(u_sessions),
                    "answers_count": total_a,
                    "accuracy": round((correct_a / total_a) * 100, 1) if total_a else 0.0,
                    "latest_theta": round(float(u_answers[0]["theta_after"]), 2) if u_answers else None,
                    "misconceptions_count": misc_cnt,
                    "last_active": last_active,
                    "registered": True,
                }
            )

        # Include guest/seeded learners who have sessions in ml_sessions
        guest_groups: dict[str, list[Any]] = {}
        for s in sessions:
            lid = s["learner_id"]
            lname = (s["learner_name"] or "").lower()
            if lid in seen_learner_keys or lname in seen_learner_keys:
                continue
            guest_groups.setdefault(lid, []).append(s)

        for lid, g_sessions in guest_groups.items():
            g_answers = [a for s in g_sessions for a in ans_by_session.get(s["session_id"], [])]
            g_answers.sort(key=lambda r: r["created_at"], reverse=True)
            total_a = len(g_answers)
            correct_a = sum(int(a["is_correct"]) for a in g_answers)
            misc_cnt = sum(1 for a in g_answers if a["misconception_id"])
            out.append(
                {
                    "user_id": lid,
                    "username": g_sessions[0]["learner_name"],
                    "email": "",
                    "role": "guest",
                    "learning_goal": "",
                    "preferred_track": g_sessions[0]["track_filter"],
                    "preferred_subjects": json.loads(g_sessions[0]["subject_filters_json"] or "[]"),
                    "sessions_count": len(g_sessions),
                    "answers_count": total_a,
                    "accuracy": round((correct_a / total_a) * 100, 1) if total_a else 0.0,
                    "latest_theta": round(float(g_answers[0]["theta_after"]), 2) if g_answers else None,
                    "misconceptions_count": misc_cnt,
                    "last_active": g_sessions[0]["updated_at"],
                    "registered": False,
                }
            )

        out.sort(key=lambda r: (r["role"] == "admin", r["last_active"] or ""), reverse=False)
        out.sort(key=lambda r: r["sessions_count"], reverse=True)
        return out

    def get_admin_user_insights(self, user_id: str) -> dict[str, Any]:
        if self.cloud_only:
            u_rows = self.supabase.select("ml_users", {"select": "*", "user_id": f"eq.{user_id}", "limit": "1"})
            u = u_rows[0] if u_rows else None
            all_sessions = self.supabase.select("ml_sessions", {"select": "*", "order": "updated_at.desc"})
            all_answers = self.supabase.select("ml_session_answers", {"select": "*", "order": "created_at.desc"})
        else:
            with self._connect() as conn:
                u = conn.execute("SELECT * FROM ml_users WHERE user_id = ?", (user_id,)).fetchone()
                all_sessions = conn.execute("SELECT * FROM ml_sessions ORDER BY updated_at DESC").fetchall()
                all_answers = conn.execute("SELECT * FROM ml_session_answers ORDER BY created_at DESC").fetchall()

        if u:
            uname = u["username"]
            u_sessions = [
                s for s in all_sessions
                if s["learner_id"] == user_id or (s["learner_name"] or "").lower() == uname.lower()
            ]
            profile = self._public_user_dict(u, sessions_count=len(u_sessions))
        else:
            u_sessions = [s for s in all_sessions if s["learner_id"] == user_id]
            if not u_sessions:
                raise KeyError(f"User '{user_id}' not found.")
            profile = {
                "user_id": user_id,
                "username": u_sessions[0]["learner_name"],
                "email": "",
                "role": "guest",
                "learning_goal": "",
                "preferred_track": u_sessions[0]["track_filter"],
                "preferred_subjects": json.loads(u_sessions[0]["subject_filters_json"] or "[]"),
                "sessions_count": len(u_sessions),
                "last_login_at": u_sessions[0]["updated_at"],
            }

        ans_by_session: dict[str, list[Any]] = {}
        for a in all_answers:
            ans_by_session.setdefault(a["session_id"], []).append(a)

        sessions_out = []
        concept_latest: dict[str, dict[str, Any]] = {}
        misc_map: dict[str, dict[str, Any]] = {}
        total_answers = 0
        correct_answers = 0

        for s in u_sessions:
            s_ans = sorted(ans_by_session.get(s["session_id"], []), key=lambda r: r["step"])
            s_corr = sum(int(a["is_correct"]) for a in s_ans)
            total_answers += len(s_ans)
            correct_answers += s_corr
            sessions_out.append(
                {
                    "session_id": s["session_id"],
                    "track_filter": s["track_filter"],
                    "subject_filter": s["subject_filter"],
                    "strategy": s["strategy"],
                    "questions_answered": len(s_ans),
                    "accuracy": round((s_corr / len(s_ans)) * 100, 1) if s_ans else 0.0,
                    "latest_theta": round(float(s_ans[-1]["theta_after"]), 2) if s_ans else 0.0,
                    "completed": bool(s["completed"]),
                    "updated_at": s["updated_at"],
                }
            )
            for a in s_ans:
                q = self.dataset.questions_by_id.get(a["question_id"])
                if q:
                    entry = concept_latest.setdefault(
                        q.concept_id,
                        {
                            "concept_id": q.concept_id,
                            "concept_name": q.concept_name,
                            "subject": q.subject,
                            "track": q.track,
                            "attempts": 0,
                            "correct": 0,
                            "mastery": float(a["concept_mastery_after"]),
                        },
                    )
                    entry["attempts"] += 1
                    entry["correct"] += int(a["is_correct"])
                    entry["mastery"] = float(a["concept_mastery_after"])
                mid = a["misconception_id"]
                if mid:
                    m = self.dataset.misconceptions.get(mid)
                    m_entry = misc_map.setdefault(
                        mid,
                        {
                            "misconception_id": mid,
                            "name": m.name if m else mid,
                            "category": m.category if m else "General",
                            "remediation": m.remediation if m else "",
                            "count": 0,
                        },
                    )
                    m_entry["count"] += 1

        concept_mastery = sorted(
            [
                {
                    **c,
                    "mastery_pct": round(c["mastery"] * 100, 1),
                    "band": _mastery_band(c["mastery"], c["attempts"]),
                }
                for c in concept_latest.values()
            ],
            key=lambda x: x["mastery_pct"],
        )

        misconceptions_caught = sorted(misc_map.values(), key=lambda x: x["count"], reverse=True)
        latest_pathway = []
        if u_sessions:
            try:
                rep = self.get_report(u_sessions[0]["session_id"])
                latest_pathway = rep.get("personalised_learning_pathway", [])
            except Exception:
                latest_pathway = []

        return {
            "user": profile,
            "summary": {
                "sessions_count": len(u_sessions),
                "answers_count": total_answers,
                "accuracy": round((correct_answers / total_answers) * 100, 1) if total_answers else 0.0,
                "latest_theta": sessions_out[0]["latest_theta"] if sessions_out else None,
                "misconceptions_count": sum(m["count"] for m in misconceptions_caught),
            },
            "sessions": sessions_out,
            "concept_mastery": concept_mastery,
            "misconceptions_caught": misconceptions_caught,
            "recommended_pathway": latest_pathway,
        }

"""Exact diagnostic REST endpoints powered by backend/ml/."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import AUTH_SECRET
from app.security import decode_access_token

router = APIRouter(tags=["Diagnostic Engine"])

SelectorStrategy = Literal["active_eig", "uncertainty", "linear", "random"]


class StartSessionPayload(BaseModel):
    learner_id: str | None = Field(default=None, max_length=64)
    learner_name: str = Field(default="Guest Learner", min_length=1, max_length=80)
    track_filter: str = Field(default="All Tracks", min_length=1, max_length=80)
    subject_filter: str = Field(default="All Subjects", min_length=1, max_length=160)
    subject_filters: list[str] | None = Field(default=None)
    max_questions: int = Field(default=8, ge=1, le=25)
    strategy: SelectorStrategy = Field(default="active_eig")


class SubmitAnswerPayload(BaseModel):
    question_id: str | None = Field(default=None, max_length=64)
    selected_option: Literal["A", "B", "C", "D"]
    response_time_ms: int = Field(default=12000, ge=500, le=600000)


class BenchmarkPayload(BaseModel):
    test_ratio: float = Field(default=0.2, ge=0.1, le=0.4)
    n_sim_students: int = Field(default=32, ge=5, le=100)
    horizon: int = Field(default=10, ge=3, le=20)
    seed: int = Field(default=42, ge=0, le=999999)


class RegisterPayload(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    learning_goal: str = Field(default="", max_length=200)
    preferred_track: str = Field(default="All Tracks", min_length=1, max_length=80)
    preferred_subjects: list[str] = Field(default_factory=list)


class LoginPayload(BaseModel):
    identifier: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token, secret=AUTH_SECRET)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    user = request.app.state.ml_service.get_user_by_id(str(payload.get("sub", "")))
    if not user:
        raise HTTPException(status_code=401, detail="User account no longer exists.")
    return user


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return user


class CustomQuestionPayload(BaseModel):
    track: str = Field(min_length=1, max_length=80)
    subject: str = Field(min_length=1, max_length=80)
    concept_name: str = Field(min_length=1, max_length=80)
    question_text: str = Field(min_length=3, max_length=400)
    options: dict[str, str]
    correct_option: Literal["A", "B", "C", "D"]
    explanation: str = Field(default="", max_length=300)
    misconception_name: str = Field(default="", max_length=160)
    created_by: str = Field(default="user", max_length=80)


@router.post("/auth/register", status_code=201)
def register_user(payload: RegisterPayload, request: Request) -> dict[str, Any]:
    """Self-register a learner account (role='user') and return a signed JWT token."""
    try:
        return request.app.state.ml_service.register_user(
            username=payload.username,
            email=payload.email,
            password=payload.password,
            learning_goal=payload.learning_goal,
            preferred_track=payload.preferred_track,
            preferred_subjects=payload.preferred_subjects,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/auth/login")
def login_user(payload: LoginPayload, request: Request) -> dict[str, Any]:
    """Authenticate an admin or user with email/username + password."""
    try:
        return request.app.state.ml_service.authenticate_user(
            identifier=payload.identifier,
            password=payload.password,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/auth/me")
def get_me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Return the currently authenticated user profile."""
    return user


@router.get("/auth/users")
def list_users(
    request: Request,
    _admin: dict[str, Any] = Depends(require_admin),
) -> list[dict[str, Any]]:
    """List saved learner profiles (admin only)."""
    return request.app.state.ml_service.list_users()


@router.get("/admin/overview")
def admin_overview(
    request: Request,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """Platform-wide KPIs, track/subject accuracy, top misconceptions, and hardest items."""
    return request.app.state.ml_service.get_admin_overview()


@router.get("/admin/users")
def admin_users(
    request: Request,
    _admin: dict[str, Any] = Depends(require_admin),
) -> list[dict[str, Any]]:
    """All users and learners with sessions count, accuracy, latest θ, and last active."""
    return request.app.state.ml_service.get_admin_users()


@router.get("/admin/users/{user_id}/insights")
def admin_user_insights(
    user_id: str,
    request: Request,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """Per-user drill-down: sessions, concept mastery bars, misconceptions, and pathway."""
    try:
        return request.app.state.ml_service.get_admin_user_insights(user_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/questions/custom", status_code=201)
def create_custom_question(payload: CustomQuestionPayload, request: Request) -> dict[str, Any]:
    """Add a custom diagnostic question into the live adaptive bank."""
    try:
        return request.app.state.ml_service.add_custom_question(
            track=payload.track,
            subject=payload.subject,
            concept_name=payload.concept_name,
            question_text=payload.question_text,
            options=payload.options,
            correct_option=payload.correct_option,
            explanation=payload.explanation,
            misconception_name=payload.misconception_name,
            created_by=payload.created_by,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    """Service liveness, dataset source, and startup seed status."""
    return request.app.state.ml_service.health_info()


@router.get("/concepts")
def concepts(request: Request) -> dict[str, Any]:
    """Concept mastery definitions, BKT parameters, thresholds, and linked misconceptions."""
    return request.app.state.ml_service.get_concepts()


@router.post("/sessions/start", status_code=201)
def start_session(payload: StartSessionPayload, request: Request) -> dict[str, Any]:
    """Create a learner diagnostic session and return the initial adaptive question."""
    service = request.app.state.ml_service
    try:
        return service.start_session(
            learner_id=payload.learner_id,
            learner_name=payload.learner_name,
            track_filter=payload.track_filter,
            subject_filter=payload.subject_filter,
            subject_filters=payload.subject_filters,
            max_questions=payload.max_questions,
            strategy=payload.strategy,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/answer")
def answer_question(session_id: str, payload: SubmitAnswerPayload, request: Request) -> dict[str, Any]:
    """Record selected option, update mastery & misconceptions, return diagnosis + next question or summary."""
    service = request.app.state.ml_service
    try:
        return service.submit_answer(
            session_id,
            question_id=payload.question_id,
            selected_option=payload.selected_option,
            response_time_ms=payload.response_time_ms,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/report")
def session_report(session_id: str, request: Request) -> dict[str, Any]:
    """Return personalised learning pathway, weak concepts, misconceptions, and recommended practice order."""
    service = request.app.state.ml_service
    try:
        return service.get_report(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/evaluate/benchmark")
def evaluate_benchmark(request: Request, payload: BenchmarkPayload | None = None) -> dict[str, Any]:
    """Run baseline vs. adaptive selector comparison and return chart-ready evaluation metrics."""
    cfg = payload or BenchmarkPayload()
    return request.app.state.ml_service.run_benchmark(
        test_ratio=cfg.test_ratio,
        n_sim_students=cfg.n_sim_students,
        horizon=cfg.horizon,
        seed=cfg.seed,
    )

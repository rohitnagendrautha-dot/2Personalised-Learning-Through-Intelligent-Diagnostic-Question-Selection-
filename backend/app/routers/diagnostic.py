"""Exact diagnostic REST endpoints powered by backend/ml/."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter(tags=["Diagnostic Engine"])

SelectorStrategy = Literal["active_eig", "uncertainty", "linear", "random"]


class StartSessionPayload(BaseModel):
    learner_id: str | None = Field(default=None, max_length=64)
    learner_name: str = Field(default="Guest Learner", min_length=1, max_length=80)
    subject_filter: str = Field(default="All Subjects", min_length=1, max_length=80)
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
            subject_filter=payload.subject_filter,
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

"""Adaptive diagnostic session lifecycle endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.schemas import (
    CreateSessionRequest,
    DiagnosticReportResponse,
    NextQuestionResponse,
    SessionStateResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
)

router = APIRouter(prefix="/api/sessions", tags=["Sessions"])


@router.post("", response_model=SessionStateResponse, status_code=201)
def create_session(payload: CreateSessionRequest, request: Request) -> SessionStateResponse:
    engine = request.app.state.engine
    state = engine.create_session(
        student_id=payload.student_id,
        display_name=payload.display_name,
        grade_level=payload.grade_level,
        subject_filter=payload.subject_filter,
        max_questions=payload.max_questions,
        strategy=payload.strategy,
    )
    return SessionStateResponse(**state)


@router.get("/{session_id}", response_model=SessionStateResponse)
def get_session(session_id: str, request: Request) -> SessionStateResponse:
    engine = request.app.state.engine
    try:
        return SessionStateResponse(**engine.get_session_state(session_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{session_id}/next-question", response_model=NextQuestionResponse)
def next_question(session_id: str, request: Request) -> NextQuestionResponse:
    engine = request.app.state.engine
    try:
        return NextQuestionResponse(**engine.get_next_question(session_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{session_id}/answer", response_model=SubmitAnswerResponse)
def submit_answer(session_id: str, payload: SubmitAnswerRequest, request: Request) -> SubmitAnswerResponse:
    engine = request.app.state.engine
    try:
        res = engine.submit_answer(
            session_id,
            question_id=payload.question_id,
            selected_option=payload.selected_option,
            response_time_ms=payload.response_time_ms,
        )
        return SubmitAnswerResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{session_id}/report", response_model=DiagnosticReportResponse)
def session_report(session_id: str, request: Request) -> DiagnosticReportResponse:
    engine = request.app.state.engine
    try:
        return DiagnosticReportResponse(**engine.get_report(session_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas import HealthResponse

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    engine = request.app.state.engine
    ds = engine.dataset
    return HealthResponse(
        status="ok",
        questions_loaded=len(ds.questions),
        historical_responses_loaded=len(ds.responses),
        concepts_count=len(ds.concepts),
        misconceptions_count=len(ds.misconceptions),
        subjects=ds.subjects,
    )

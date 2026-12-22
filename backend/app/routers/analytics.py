"""Cohort misconception analytics, offline benchmark lab, and dataset reload endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from app.schemas import AnalyticsOverviewResponse

router = APIRouter(prefix="/api", tags=["Analytics"])


@router.get("/analytics/overview", response_model=AnalyticsOverviewResponse)
def analytics_overview(request: Request) -> AnalyticsOverviewResponse:
    engine = request.app.state.engine
    return AnalyticsOverviewResponse(**engine.get_analytics_overview())


@router.get("/analytics/benchmark")
def analytics_benchmark(
    request: Request,
    refresh: bool = Query(default=False, description="Force fresh simulation run instead of cached result"),
) -> dict[str, Any]:
    engine = request.app.state.engine
    return engine.get_benchmark(refresh=refresh)


@router.post("/dataset/reload")
def reload_dataset(request: Request) -> dict[str, Any]:
    engine = request.app.state.engine
    engine.reload()
    bench = engine.get_benchmark(refresh=True)
    return {
        "status": "reloaded",
        "questions_loaded": len(engine.dataset.questions),
        "responses_loaded": len(engine.dataset.responses),
        "predictive_metrics": bench["predictive_metrics"],
    }

"""FastAPI entrypoint for PS-EDU-04 Diagnostic Learning Engine."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, CORS_ORIGINS, DATA_DIR, DB_PATH, QUESTIONS_CSV, RESPONSES_CSV
from app.engine import DiagnosticEngine
from app.ml_service import DiagnosticMLService
from app.routers import analytics, catalog, diagnostic, health, sessions


def create_app(
    *,
    data_dir: Path = DATA_DIR,
    questions_path: Path = QUESTIONS_CSV,
    responses_path: Path = RESPONSES_CSV,
    db_path: Path = DB_PATH,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = DiagnosticEngine(
            questions_path=questions_path,
            responses_path=responses_path,
            db_path=db_path,
        )
        app.state.ml_service = DiagnosticMLService(
            data_dir=data_dir,
            db_path=db_path,
        )
        yield

    app = FastAPI(
        title="PS-EDU-04: Adaptive Diagnostic Learning API",
        description="Intelligent diagnostic question selection inspired by the NeurIPS 2020 Education Challenge (Eedi).",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(diagnostic.router)
    app.include_router(health.router)
    app.include_router(catalog.router)
    app.include_router(sessions.router)
    app.include_router(analytics.router)

    frontend_dist = BASE_DIR / "frontend" / "dist"
    if (frontend_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
    else:
        @app.get("/")
        def root() -> dict[str, str]:
            return {
                "service": "PS-EDU-04 Adaptive Diagnostic Learning API",
                "docs": "/docs",
                "health": "/api/health",
            }

    return app


app = create_app()

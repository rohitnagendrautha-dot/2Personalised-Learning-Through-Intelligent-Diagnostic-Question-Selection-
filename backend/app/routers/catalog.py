"""Catalog endpoints for concepts, questions, misconceptions, and students."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.schemas import ConceptsResponse, QuestionCatalogItem, StudentSummary

router = APIRouter(prefix="/api", tags=["Catalog"])


@router.get("/concepts", response_model=ConceptsResponse)
def list_concepts(request: Request) -> ConceptsResponse:
    engine = request.app.state.engine
    ds = engine.dataset
    concepts = [
        {
            "concept_id": c["concept_id"],
            "concept_name": c["concept_name"],
            "subject": c["subject"],
            "question_count": c["question_count"],
            "misconception_ids": c["misconception_ids"],
        }
        for c in sorted(ds.concepts.values(), key=lambda x: (x["subject"], x["concept_name"]))
    ]
    misconceptions = [
        {
            "misconception_id": m.misconception_id,
            "name": m.name,
            "category": m.category,
            "remediation": m.remediation,
            "cohort_count": engine.misc_tracker.cohort_counts.get(m.misconception_id, 0),
            "cohort_rate": engine.misc_tracker.cohort_rates.get(m.misconception_id, 0.0),
        }
        for m in sorted(ds.misconceptions.values(), key=lambda x: x.category)
    ]
    return ConceptsResponse(subjects=ds.subjects, concepts=concepts, misconceptions=misconceptions)


@router.get("/questions", response_model=list[QuestionCatalogItem])
def list_questions(
    request: Request,
    track: str | None = Query(default=None),
    subject: str | None = Query(default=None),
    concept_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> list[QuestionCatalogItem]:
    engine = request.app.state.engine
    results: list[QuestionCatalogItem] = []
    q_search = search.strip().lower() if search else None

    for q in engine.dataset.questions:
        if track and track != "All Tracks" and q.track != track:
            continue
        if subject and subject != "All Subjects" and q.subject != subject:
            continue
        if concept_id and q.concept_id != concept_id:
            continue
        if q_search and q_search not in q.question_text.lower() and q_search not in q.concept_name.lower() and q_search not in q.question_id.lower() and q_search not in q.track.lower():
            continue
        params = engine.irt.get_item_params(q.question_id)
        summary = q.historical_summary
        results.append(
            QuestionCatalogItem(
                question_id=q.question_id,
                track=q.track,
                subject=q.subject,
                concept_id=q.concept_id,
                concept_name=q.concept_name,
                question_text=q.question_text,
                options=q.options,
                correct_option=q.correct_option,
                difficulty_b=round(params.difficulty, 2),
                discrimination_a=round(params.discrimination, 2),
                attempts=int(summary.get("attempts", 0)),
                accuracy=round(float(summary.get("accuracy", 0.0)) * 100, 1),
                top_misconception_id=str(summary.get("top_misconception_id", "")),
                explanation=q.explanation,
            )
        )
    return results


@router.get("/students", response_model=list[StudentSummary])
def list_students(request: Request) -> list[StudentSummary]:
    engine = request.app.state.engine
    rows = engine.db.list_students()
    return [
        StudentSummary(
            student_id=r["student_id"],
            display_name=r["display_name"],
            grade_level=r["grade_level"],
            archetype=r["archetype"],
            sessions_count=int(r["sessions_count"]),
            total_answers=int(r["total_answers"]),
            overall_accuracy=round(float(r["overall_accuracy"]) * 100, 1),
            latest_theta=round(float(r["latest_theta"]), 3) if r["latest_theta"] is not None else None,
        )
        for r in rows
    ]

"""Pydantic v2 request and response schemas for the Diagnostic API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

StrategyType = Literal["hybrid", "irt", "bkt", "random"]


class HealthResponse(BaseModel):
    status: str
    questions_loaded: int
    historical_responses_loaded: int
    concepts_count: int
    misconceptions_count: int
    subjects: list[str]


class ConceptSummary(BaseModel):
    concept_id: str
    concept_name: str
    subject: str
    question_count: int
    misconception_ids: list[str]


class MisconceptionTaxonomyItem(BaseModel):
    misconception_id: str
    name: str
    category: str
    remediation: str
    cohort_count: int
    cohort_rate: float


class ConceptsResponse(BaseModel):
    subjects: list[str]
    concepts: list[ConceptSummary]
    misconceptions: list[MisconceptionTaxonomyItem]


class QuestionCatalogItem(BaseModel):
    question_id: str
    track: str = "School Foundation"
    subject: str
    concept_id: str
    concept_name: str
    question_text: str
    options: dict[str, str]
    correct_option: str
    difficulty_b: float
    discrimination_a: float
    attempts: int
    accuracy: float
    top_misconception_id: str
    explanation: str


class StudentSummary(BaseModel):
    student_id: str
    display_name: str
    grade_level: str
    archetype: str
    sessions_count: int
    total_answers: int
    overall_accuracy: float
    latest_theta: float | None


class CreateSessionRequest(BaseModel):
    student_id: str | None = Field(default=None, description="Existing student ID or omit to create a new learner")
    display_name: str = Field(default="Guest Learner", min_length=1, max_length=80)
    grade_level: str = Field(default="Year 8", max_length=32)
    subject_filter: str = Field(default="All Subjects")
    max_questions: int = Field(default=10, ge=3, le=25)
    strategy: StrategyType = Field(default="hybrid")


class ConceptMasteryState(BaseModel):
    concept_id: str
    concept_name: str
    subject: str
    mastery: float
    attempts: int
    status: str


class DetectedMisconception(BaseModel):
    misconception_id: str
    name: str
    category: str
    remediation: str
    confidence: float
    times_triggered: int
    times_avoided: int
    status: str


class SessionHistoryEntry(BaseModel):
    step: int
    question_id: str
    concept_id: str
    concept_name: str
    subject: str
    question_text: str
    selected_option: str
    correct_option: str
    is_correct: bool
    response_time_ms: int
    misconception_id: str | None
    misconception_name: str | None
    theta_after: float
    se_after: float
    explanation: str


class SessionStateResponse(BaseModel):
    session_id: str
    student_id: str
    display_name: str
    grade_level: str
    subject_filter: str
    strategy: StrategyType
    max_questions: int
    questions_answered: int
    completed: bool
    theta: float
    se: float
    accuracy: float
    theta_trajectory: list[dict[str, float]]
    concept_mastery: list[ConceptMasteryState]
    detected_misconceptions: list[DetectedMisconception]
    history: list[SessionHistoryEntry]
    created_at: str


class SelectionRationale(BaseModel):
    strategy: StrategyType
    total_score: float
    predicted_p_correct: float
    components: dict[str, float]
    probed_misconceptions: list[str]
    selection_reason: str


class NextQuestionResponse(BaseModel):
    completed: bool
    step_number: int
    total_questions: int
    question_id: str | None = None
    subject: str | None = None
    concept_id: str | None = None
    concept_name: str | None = None
    question_text: str | None = None
    options: dict[str, str] | None = None
    difficulty_b: float | None = None
    discrimination_a: float | None = None
    rationale: SelectionRationale | None = None


class SubmitAnswerRequest(BaseModel):
    question_id: str
    selected_option: Literal["A", "B", "C", "D"]
    response_time_ms: int = Field(default=12000, ge=500, le=600000)


class SubmitAnswerResponse(BaseModel):
    session_id: str
    question_id: str
    selected_option: str
    correct_option: str
    is_correct: bool
    explanation: str
    triggered_misconception: DetectedMisconception | None
    theta_before: float
    theta_after: float
    se_before: float
    se_after: float
    concept_id: str
    concept_name: str
    mastery_before: float
    mastery_after: float
    questions_answered: int
    max_questions: int
    completed: bool


class StudyPlanItem(BaseModel):
    priority: int
    focus_type: Literal["misconception", "concept"]
    title: str
    detail: str
    action: str
    urgency: Literal["High", "Medium", "Low"]


class DiagnosticReportResponse(BaseModel):
    session_id: str
    student_id: str
    display_name: str
    strategy: StrategyType
    subject_filter: str
    readiness_score: int
    theta: float
    se: float
    accuracy: float
    questions_answered: int
    avg_response_time_sec: float
    concept_mastery: list[ConceptMasteryState]
    strengths: list[ConceptMasteryState]
    gaps: list[ConceptMasteryState]
    detected_misconceptions: list[DetectedMisconception]
    study_plan: list[StudyPlanItem]
    history: list[SessionHistoryEntry]
    theta_trajectory: list[dict[str, float]]


class AnalyticsOverviewResponse(BaseModel):
    kpis: dict[str, Any]
    top_misconceptions: list[dict[str, Any]]
    concept_stats: list[dict[str, Any]]
    subject_stats: list[dict[str, Any]]
    item_calibration: list[dict[str, Any]]

"""Modular ML package for PS-EDU-04 Adaptive Diagnostic Question Selection.

Components:
  - data_loader: Real NeurIPS 2020 Eedi CSV ingestion + cached synthetic dataset fallback
  - knowledge_tracing: Unified BKT + 2PL IRT tracker for mastery & P(correct) prediction
  - misconception_detector: Correctness + distractor/misconception distribution predictor
  - selector: Active Expected Information Gain / Mutual Information selector with coverage constraints
  - evaluate: Response AUC/accuracy, distractor Top-1/MRR, and convergence vs. baselines
"""

from ml.data_loader import (
    DiagnosticDataset,
    MisconceptionRecord,
    QuestionRecord,
    ResponseRecord,
    generate_and_cache_synthetic_dataset,
    load_dataset,
    split_responses_by_student,
)
from ml.evaluate import (
    EvaluationReport,
    compute_mrr,
    compute_roc_auc,
    evaluate_distractor_prediction,
    evaluate_response_prediction,
    evaluate_selection_convergence,
    run_full_evaluation,
)
from ml.knowledge_tracing import (
    BKTParameters,
    BKTTracker,
    IRT2PLModel,
    IRTItemParameters,
    KnowledgeTracer,
    StudentKnowledgeState,
)
from ml.misconception_detector import (
    DistractorPrediction,
    MisconceptionDetector,
    MisconceptionPrediction,
)
from ml.selector import (
    ActiveDiagnosticSelector,
    CoverageConstraints,
    SelectionDecision,
)

__all__ = [
    "ActiveDiagnosticSelector",
    "BKTParameters",
    "BKTTracker",
    "CoverageConstraints",
    "DiagnosticDataset",
    "DistractorPrediction",
    "EvaluationReport",
    "IRT2PLModel",
    "IRTItemParameters",
    "KnowledgeTracer",
    "MisconceptionDetector",
    "MisconceptionPrediction",
    "MisconceptionRecord",
    "QuestionRecord",
    "ResponseRecord",
    "SelectionDecision",
    "StudentKnowledgeState",
    "compute_mrr",
    "compute_roc_auc",
    "evaluate_distractor_prediction",
    "evaluate_response_prediction",
    "evaluate_selection_convergence",
    "generate_and_cache_synthetic_dataset",
    "load_dataset",
    "run_full_evaluation",
    "split_responses_by_student",
]

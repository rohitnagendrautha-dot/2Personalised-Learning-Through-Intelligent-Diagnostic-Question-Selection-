import React, { useState } from 'react';
import { AlertTriangleIcon, ArrowRightIcon, CheckCircleIcon, ClockIcon } from './Icons.jsx';

const CONFIDENCE_LEVELS = [
  { id: 'guessing', label: 'Guessing', pct: '25%' },
  { id: 'unsure', label: 'Unsure', pct: '50%' },
  { id: 'confident', label: 'Confident', pct: '75%' },
  { id: 'certain', label: 'Certain', pct: '95%' },
];

function getCalibrationBadge(confidence, isCorrect) {
  if (!confidence) return null;
  const highConf = confidence === 'confident' || confidence === 'certain';
  if (highConf && !isCorrect) {
    return {
      label: 'High-confidence misconception',
      note: 'Strong certainty paired with an incorrect option signals an entrenched error',
      className: 'border border-warn-border bg-warn-soft text-warn',
    };
  }
  if (!highConf && isCorrect) {
    return {
      label: 'Tentative correct answer',
      note: 'Correct with low confidence — a follow-up item will confirm mastery',
      className: 'border border-hairline-strong bg-raised text-ink-secondary',
    };
  }
  if (highConf && isCorrect) {
    return {
      label: 'Well-calibrated mastery',
      note: 'High confidence matched the correct answer',
      className: 'border border-accent-border bg-accent-soft text-accent',
    };
  }
  return {
    label: 'Accurate self-awareness',
    note: 'You recognized uncertainty on a difficult concept',
    className: 'border border-hairline bg-raised text-ink-secondary',
  };
}

export default function QuestionCard({
  question,
  selectedOption,
  onSelectOption,
  confidence,
  onSelectConfidence,
  onSubmit,
  onNext,
  feedback,
  submitting,
  elapsedSec,
}) {
  const [showEigDetail, setShowEigDetail] = useState(false);

  const stepNum = question.step_number;
  const totalQ = question.total_questions;
  const progressPct = Math.round(((stepNum - (feedback ? 0 : 1)) / totalQ) * 100);
  const eigBits = Number(question.expected_information_gain_bits ?? question.selection_rationale?.expected_information_gain ?? 0);
  const rationale = question.selection_rationale;
  const diffLabel =
    question.difficulty_b < -0.5 ? 'Foundational' : question.difficulty_b > 0.6 ? 'Challenging' : 'Standard';

  const diagnosis = feedback?.diagnosis;
  const calibration = diagnosis ? getCalibrationBadge(confidence, diagnosis.is_correct) : null;

  return (
    <div className="card overflow-hidden">
      <div className="h-1 w-full bg-raised">
        <div
          className="h-full bg-accent"
          style={{ width: `${Math.min(100, Math.max(4, progressPct))}%` }}
        />
      </div>

      <div className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono font-medium text-ink tabular-nums">
              {stepNum} / {totalQ}
            </span>
            <span className="text-ink-muted">·</span>
            <span className="text-ink-secondary">{question.concept_name}</span>
            <span className="tag-neutral font-mono tabular-nums">
              {diffLabel} · b={question.difficulty_b.toFixed(2)}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setShowEigDetail((v) => !v)}
              className="font-mono text-xs text-accent transition-opacity duration-150 ease-ui hover:opacity-80"
              title="Inspect why this item was selected"
            >
              EIG +{eigBits.toFixed(3)} bits
            </button>
            <span className="inline-flex items-center gap-1 font-mono text-xs text-ink-muted tabular-nums">
              <ClockIcon className="h-3.5 w-3.5" />
              {elapsedSec}s
            </span>
          </div>
        </div>

        {showEigDetail && rationale ? (
          <div className="mt-4 rounded-lg border border-hairline bg-deepest p-4 text-xs text-ink-secondary">
            <p className="font-medium text-ink">Selection explanation</p>
            <p className="mt-1 leading-relaxed">{rationale.explanation}</p>
            <div className="mt-2.5 flex flex-wrap gap-4 font-mono text-ink-muted tabular-nums">
              <span>EIG {eigBits.toFixed(3)} bits</span>
              <span>P(correct) {Math.round(question.predicted_p_correct * 100)}%</span>
              <span>Uncertainty {Number(rationale.uncertainty_score).toFixed(2)}</span>
              <span>Coverage {Number(rationale.coverage_score).toFixed(2)}</span>
            </div>
          </div>
        ) : null}

        <h2 className="mt-6 text-xl font-medium leading-snug text-ink">
          {question.question_text}
        </h2>
        <p className="mt-2 font-mono text-xs text-ink-muted">
          {question.subject} · {question.question_id} · Predicted {Math.round(question.predicted_p_correct * 100)}%
        </p>

        {/* Options A-D */}
        <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {Object.entries(question.options).map(([key, value]) => {
            const isSelected = selectedOption === key;
            let stateClasses = 'border-hairline bg-deepest text-ink hover:border-hairline-strong hover:bg-raised';
            if (diagnosis) {
              if (key === diagnosis.correct_option) {
                stateClasses = 'border-accent-border bg-accent-soft text-ink';
              } else if (key === diagnosis.selected_option && !diagnosis.is_correct) {
                stateClasses = 'border-danger-border bg-danger-soft text-ink';
              } else {
                stateClasses = 'border-hairline bg-deepest text-ink-muted';
              }
            } else if (isSelected) {
              stateClasses = 'border-accent bg-accent-soft text-ink';
            }

            return (
              <button
                key={key}
                type="button"
                disabled={Boolean(diagnosis) || submitting}
                onClick={() => onSelectOption(key)}
                className={`flex items-center gap-3 rounded-lg border p-4 text-left transition-colors duration-150 ease-ui focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${stateClasses}`}
              >
                <span
                  className={`keycap h-7 w-7 shrink-0 ${
                    diagnosis && key === diagnosis.correct_option
                      ? 'border-accent bg-accent text-deepest'
                      : diagnosis && key === diagnosis.selected_option && !diagnosis.is_correct
                        ? 'border-danger bg-danger text-ink'
                        : isSelected && !diagnosis
                          ? 'border-accent bg-accent text-deepest'
                          : ''
                  }`}
                >
                  {key}
                </span>
                <span className="text-sm font-normal">{value}</span>
              </button>
            );
          })}
        </div>

        {/* Confidence Selector */}
        {!diagnosis ? (
          <div className="mt-5 rounded-lg border border-hairline bg-deepest p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-ink-secondary">Confidence</span>
              <span className="text-xs text-ink-muted">Used to detect high-confidence misconceptions</span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {CONFIDENCE_LEVELS.map((lvl) => {
                const active = confidence === lvl.id;
                return (
                  <button
                    key={lvl.id}
                    type="button"
                    onClick={() => onSelectConfidence(lvl.id)}
                    className={`rounded-lg border px-3 py-2 text-xs transition-colors duration-150 ease-ui ${
                      active
                        ? 'border-hairline-strong bg-raised text-ink'
                        : 'border-hairline bg-surface text-ink-muted hover:text-ink-secondary'
                    }`}
                  >
                    <span className="block font-medium">{lvl.label}</span>
                    <span className="font-mono text-[11px] opacity-80 tabular-nums">{lvl.pct}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        {/* Feedback */}
        {diagnosis ? (
          <div
            className={`mt-6 rounded-lg border p-4 ${
              diagnosis.is_correct
                ? 'border-accent-border bg-accent-soft'
                : 'border-danger-border bg-danger-soft'
            }`}
          >
            <div className="flex items-start gap-3">
              {diagnosis.is_correct ? (
                <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
              ) : (
                <AlertTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
              )}
              <div className="flex-1 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className={`text-sm font-medium ${diagnosis.is_correct ? 'text-accent' : 'text-danger'}`}>
                    {diagnosis.is_correct
                      ? 'Correct — mastery estimate increased'
                      : `Incorrect — option ${diagnosis.selected_option} selected (key: ${diagnosis.correct_option})`}
                  </p>
                  <div className="flex flex-wrap gap-3 font-mono text-xs text-ink-secondary tabular-nums">
                    <span>θ {diagnosis.theta_before.toFixed(2)} → {diagnosis.theta_after.toFixed(2)}</span>
                    <span>Mastery {Math.round(diagnosis.mastery_before * 100)}% → {Math.round(diagnosis.mastery_after * 100)}%</span>
                  </div>
                </div>

                {calibration ? (
                  <div className={`inline-flex flex-wrap items-center gap-2 rounded-md px-2.5 py-1 text-xs ${calibration.className}`}>
                    <span className="font-medium">{calibration.label}</span>
                    <span className="opacity-85">· {calibration.note}</span>
                  </div>
                ) : null}

                <p className="text-sm leading-relaxed text-ink">
                  <span className="text-ink-secondary">Explanation: </span>
                  {diagnosis.explanation}
                </p>

                {diagnosis.detected_misconception ? (
                  <div className="rounded-lg border border-warn-border bg-warn-soft p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-medium text-warn">
                        Misconception detected · Option {diagnosis.selected_option}
                      </span>
                      <span className="font-mono text-warn tabular-nums">
                        Posterior {Math.round(diagnosis.detected_misconception.posterior_probability * 100)}%
                      </span>
                    </div>
                    <p className="mt-1 text-sm font-medium text-ink">
                      {diagnosis.detected_misconception.name}
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                      {diagnosis.detected_misconception.remediation}
                    </p>
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}

        {/* Footer */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-4">
          <div className="flex items-center gap-2 text-xs text-ink-muted">
            {diagnosis ? (
              <span>
                {feedback.completed
                  ? 'Session complete — open your learning pathway'
                  : 'Next item selected by expected information gain'}
              </span>
            ) : (
              <>
                <span className="keycap">A</span>
                <span>–</span>
                <span className="keycap">D</span>
                <span>to select,</span>
                <span className="keycap">Enter</span>
                <span>to submit</span>
              </>
            )}
          </div>
          {!diagnosis ? (
            <button
              type="button"
              disabled={!selectedOption || submitting}
              onClick={onSubmit}
              className="h-10 rounded-lg bg-ink px-5 text-sm font-medium text-deepest transition-opacity duration-150 ease-ui hover:opacity-90 active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-raised disabled:text-ink-muted"
            >
              {submitting ? 'Diagnosing...' : 'Submit answer'}
            </button>
          ) : (
            <button
              type="button"
              onClick={onNext}
              className="inline-flex h-10 items-center gap-2 rounded-lg bg-accent px-5 text-sm font-medium text-deepest transition-opacity duration-150 ease-ui hover:opacity-90 active:scale-[0.98]"
            >
              <span>{feedback.completed ? 'View pathway' : 'Next question'}</span>
              <ArrowRightIcon className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

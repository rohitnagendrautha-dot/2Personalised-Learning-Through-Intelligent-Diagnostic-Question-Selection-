import React, { useState } from 'react';
import { AlertTriangleIcon, ArrowRightIcon, CheckCircleIcon, ClockIcon, SparkIcon } from './Icons.jsx';

const CONFIDENCE_LEVELS = [
  { id: 'guessing', label: 'Guessing', pct: '25%', activeClass: 'border-slate-500 bg-slate-100 text-slate-900' },
  { id: 'unsure', label: 'Unsure', pct: '50%', activeClass: 'border-amber-500 bg-amber-50 text-amber-900' },
  { id: 'confident', label: 'Confident', pct: '75%', activeClass: 'border-brand-600 bg-brand-50 text-brand-900' },
  { id: 'certain', label: 'Certain', pct: '95%', activeClass: 'border-emerald-600 bg-emerald-50 text-emerald-900' },
];

function getCalibrationBadge(confidence, isCorrect) {
  if (!confidence) return null;
  const highConf = confidence === 'confident' || confidence === 'certain';
  if (highConf && !isCorrect) {
    return {
      label: 'High-Confidence Misconception',
      note: 'You felt sure here, which signals an entrenched misconception — ideal to fix right now.',
      className: 'bg-rose-100 text-rose-800',
    };
  }
  if (!highConf && isCorrect) {
    return {
      label: 'Tentative Correct Answer',
      note: 'Right answer with lower confidence — a quick follow-up will confirm mastery.',
      className: 'bg-amber-100 text-amber-800',
    };
  }
  if (highConf && isCorrect) {
    return {
      label: 'Well-Calibrated Mastery',
      note: 'High confidence matched with the correct solution.',
      className: 'bg-emerald-100 text-emerald-800',
    };
  }
  return {
    label: 'Good Self-Awareness',
    note: 'You recognized uncertainty on a tricky concept.',
    className: 'bg-slate-200 text-slate-800',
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
  const diffStyle =
    question.difficulty_b < -0.5
      ? 'bg-emerald-50 text-emerald-700'
      : question.difficulty_b > 0.6
        ? 'bg-rose-50 text-rose-700'
        : 'bg-amber-50 text-amber-700';

  const diagnosis = feedback?.diagnosis;
  const calibration = diagnosis ? getCalibrationBadge(confidence, diagnosis.is_correct) : null;

  return (
    <div className="card overflow-hidden">
      {/* Progress bar */}
      <div className="h-1.5 w-full bg-slate-100">
        <div
          className="h-full bg-gradient-to-r from-brand-600 to-teal-500 transition-all duration-300"
          style={{ width: `${Math.min(100, Math.max(4, progressPct))}%` }}
        />
      </div>

      <div className="p-5 sm:p-7">
        {/* Top meta + Information Gain badge */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-slate-900 px-2.5 py-1 font-semibold text-white tabular-nums">
              Q{stepNum} / {totalQ}
            </span>
            <span className="rounded-full bg-brand-50 px-2.5 py-1 font-medium text-brand-700">
              {question.concept_name}
            </span>
            <span className={`rounded-full px-2.5 py-1 font-medium ${diffStyle}`}>
              {diffLabel} · b={question.difficulty_b.toFixed(2)}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowEigDetail((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
              title="Click to inspect why the AI selected this question"
            >
              <SparkIcon className="h-3.5 w-3.5" />
              <span className="tabular-nums">Information Gain: +{eigBits.toFixed(3)} bits</span>
            </button>
            <div className="flex items-center gap-1 text-slate-500 tabular-nums">
              <ClockIcon className="h-3.5 w-3.5" />
              <span>{elapsedSec}s</span>
            </div>
          </div>
        </div>

        {/* Expandable inline "Why AI chose this question" explanation */}
        {showEigDetail && rationale ? (
          <div className="mt-3 rounded-xl border border-indigo-100 bg-indigo-50/60 p-3.5 text-xs text-slate-700">
            <p className="font-semibold text-indigo-900">Why the AI selected this question:</p>
            <p className="mt-1 leading-relaxed">{rationale.explanation}</p>
            <div className="mt-2 flex flex-wrap gap-3 font-medium text-indigo-800 tabular-nums">
              <span>EIG: {eigBits.toFixed(3)} bits</span>
              <span>Predicted P(correct): {Math.round(question.predicted_p_correct * 100)}%</span>
              <span>Uncertainty: {Number(rationale.uncertainty_score).toFixed(2)}</span>
              <span>Coverage: {Number(rationale.coverage_score).toFixed(2)}</span>
            </div>
          </div>
        ) : null}

        {/* Question text */}
        <h2 className="mt-5 text-lg font-semibold leading-snug text-slate-900 sm:text-xl">
          {question.question_text}
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          Subject: {question.subject} · Item {question.question_id} · Predicted success:{' '}
          <span className="font-semibold text-slate-700 tabular-nums">
            {Math.round(question.predicted_p_correct * 100)}%
          </span>
        </p>

        {/* Options A-D */}
        <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {Object.entries(question.options).map(([key, value]) => {
            const isSelected = selectedOption === key;
            let stateClasses =
              'border-slate-200 bg-white text-slate-800 hover:border-brand-300 hover:bg-brand-50/40';
            if (diagnosis) {
              if (key === diagnosis.correct_option) {
                stateClasses = 'border-emerald-500 bg-emerald-50 text-emerald-950';
              } else if (key === diagnosis.selected_option && !diagnosis.is_correct) {
                stateClasses = 'border-rose-400 bg-rose-50 text-rose-950';
              } else {
                stateClasses = 'border-slate-200 bg-slate-50 text-slate-400';
              }
            } else if (isSelected) {
              stateClasses = 'border-brand-600 bg-brand-50 text-brand-950 ring-1 ring-brand-600';
            }

            return (
              <button
                key={key}
                type="button"
                disabled={Boolean(diagnosis) || submitting}
                onClick={() => onSelectOption(key)}
                className={`flex items-center gap-3 rounded-xl border p-4 text-left transition ${stateClasses}`}
              >
                <span
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-sm font-bold ${
                    diagnosis && key === diagnosis.correct_option
                      ? 'bg-emerald-600 text-white'
                      : diagnosis && key === diagnosis.selected_option && !diagnosis.is_correct
                        ? 'bg-rose-600 text-white'
                        : isSelected && !diagnosis
                          ? 'bg-brand-600 text-white'
                          : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {key}
                </span>
                <span className="text-sm font-medium sm:text-base">{value}</span>
              </button>
            );
          })}
        </div>

        {/* Confidence Selector */}
        {!diagnosis ? (
          <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-700">
                How confident are you in your answer?
              </span>
              <span className="text-[11px] text-slate-500">
                Helps spot high-confidence misconceptions
              </span>
            </div>
            <div className="mt-2.5 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {CONFIDENCE_LEVELS.map((lvl) => {
                const active = confidence === lvl.id;
                return (
                  <button
                    key={lvl.id}
                    type="button"
                    onClick={() => onSelectConfidence(lvl.id)}
                    className={`rounded-lg border px-2.5 py-2 text-xs font-medium transition ${
                      active
                        ? `${lvl.activeClass} ring-1 ring-current`
                        : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'
                    }`}
                  >
                    <span className="block font-semibold">{lvl.label}</span>
                    <span className="text-[10px] opacity-75 tabular-nums">{lvl.pct}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        {/* Instant Diagnostic Feedback */}
        {diagnosis ? (
          <div
            className={`mt-6 rounded-xl border p-4 sm:p-5 ${
              diagnosis.is_correct
                ? 'border-emerald-200 bg-emerald-50/80'
                : 'border-rose-200 bg-rose-50/80'
            }`}
          >
            <div className="flex items-start gap-3">
              {diagnosis.is_correct ? (
                <CheckCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
              ) : (
                <AlertTriangleIcon className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
              )}
              <div className="flex-1 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className={`text-sm font-bold ${diagnosis.is_correct ? 'text-emerald-900' : 'text-rose-900'}`}>
                    {diagnosis.is_correct
                      ? 'Correct! Concept mastery reinforced.'
                      : `Incorrect — option ${diagnosis.selected_option} reveals a diagnostic pattern (key: ${diagnosis.correct_option}).`}
                  </p>
                  <div className="flex flex-wrap gap-1.5 text-[11px] font-semibold tabular-nums">
                    <span className="rounded-full bg-white/90 px-2.5 py-0.5 text-slate-700">
                      θ {diagnosis.theta_before.toFixed(2)} → {diagnosis.theta_after.toFixed(2)}
                    </span>
                    <span className="rounded-full bg-white/90 px-2.5 py-0.5 text-slate-700">
                      Mastery {Math.round(diagnosis.mastery_before * 100)}% → {Math.round(diagnosis.mastery_after * 100)}%
                    </span>
                  </div>
                </div>

                {calibration ? (
                  <div className={`inline-flex flex-wrap items-center gap-2 rounded-lg px-2.5 py-1 text-xs ${calibration.className}`}>
                    <span className="font-bold">{calibration.label}:</span>
                    <span>{calibration.note}</span>
                  </div>
                ) : null}

                <p className="text-sm text-slate-700">
                  <span className="font-semibold text-slate-900">Worked Solution:</span> {diagnosis.explanation}
                </p>

                {diagnosis.detected_misconception ? (
                  <div className="rounded-xl border border-rose-200 bg-white p-3.5 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="rounded bg-rose-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-rose-700">
                        Why Option {diagnosis.selected_option} Signals a Misconception
                      </span>
                      <span className="text-[11px] font-semibold text-rose-700 tabular-nums">
                        Posterior: {Math.round(diagnosis.detected_misconception.posterior_probability * 100)}%
                      </span>
                    </div>
                    <p className="mt-1.5 text-sm font-semibold text-slate-900">
                      {diagnosis.detected_misconception.name}
                    </p>
                    <p className="mt-1 text-xs text-slate-600">
                      <span className="font-semibold text-slate-800">How to fix it:</span>{' '}
                      {diagnosis.detected_misconception.remediation}
                    </p>
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}

        {/* Action footer */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
          <p className="text-xs text-slate-500">
            {diagnosis
              ? feedback.completed
                ? 'Diagnostic complete! Open your personalised pathway report.'
                : 'Ready — next question already selected by Expected Information Gain.'
              : 'Tip: Press A–D to choose an option and Enter to submit.'}
          </p>
          {!diagnosis ? (
            <button
              type="button"
              disabled={!selectedOption || submitting}
              onClick={onSubmit}
              className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {submitting ? 'Diagnosing...' : 'Submit Answer'}
            </button>
          ) : (
            <button
              type="button"
              onClick={onNext}
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800"
            >
              <span>{feedback.completed ? 'View Learning Pathway' : 'Next Optimal Question'}</span>
              <ArrowRightIcon className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

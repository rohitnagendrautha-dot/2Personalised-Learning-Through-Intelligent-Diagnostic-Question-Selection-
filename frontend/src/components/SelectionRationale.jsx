import React from 'react';
import { SparkIcon } from './Icons.jsx';

const METRICS = [
  { key: 'expected_information_gain', label: 'Mutual Info (EIG)', max: 0.6, color: 'bg-brand-600', fmt: (v) => `${v.toFixed(3)} bits` },
  { key: 'uncertainty_score', label: 'Uncertainty Sampling', max: 1.0, color: 'bg-teal-500', fmt: (v) => v.toFixed(2) },
  { key: 'misconception_probe_score', label: 'Misconception Probe', max: 1.0, color: 'bg-rose-500', fmt: (v) => v.toFixed(2) },
  { key: 'coverage_score', label: 'Topic Coverage Bonus', max: 1.0, color: 'bg-amber-500', fmt: (v) => v.toFixed(2) },
];

export default function SelectionRationale({ rationale, predictedPCorrect }) {
  if (!rationale) return null;

  return (
    <div className="card p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-50 text-indigo-700">
            <SparkIcon className="h-4 w-4" />
          </div>
          <h3 className="text-sm font-semibold text-slate-900">Why AI Selected This</h3>
        </div>
        <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-bold uppercase text-indigo-700">
          {rationale.strategy.replace('_', ' ')}
        </span>
      </div>

      <p className="mt-2.5 text-xs leading-relaxed text-slate-600">{rationale.explanation}</p>

      <div className="mt-3 flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs">
        <span className="text-slate-500">Predicted P(correct)</span>
        <span className="font-bold text-slate-900 tabular-nums">
          {Math.round((predictedPCorrect ?? 0.5) * 100)}%
        </span>
      </div>

      <div className="mt-3 space-y-2.5">
        {METRICS.map(({ key, label, max, color, fmt }) => {
          const val = Number(rationale[key] ?? 0);
          const pct = Math.min(100, Math.round((val / max) * 100));
          return (
            <div key={key}>
              <div className="flex justify-between text-[11px] text-slate-600">
                <span>{label}</span>
                <span className="font-semibold text-slate-800 tabular-nums">{fmt(val)}</span>
              </div>
              <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full transition-all duration-300 ${color}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

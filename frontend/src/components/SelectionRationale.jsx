import React from 'react';

const METRICS = [
  { key: 'expected_information_gain', label: 'Mutual information (EIG)', max: 0.6, color: 'bg-accent', fmt: (v) => `${v.toFixed(3)} bits` },
  { key: 'uncertainty_score', label: 'Uncertainty sampling', max: 1.0, color: 'bg-ink-secondary', fmt: (v) => v.toFixed(2) },
  { key: 'misconception_probe_score', label: 'Misconception probe', max: 1.0, color: 'bg-warn', fmt: (v) => v.toFixed(2) },
  { key: 'coverage_score', label: 'Topic coverage', max: 1.0, color: 'bg-ink-muted', fmt: (v) => v.toFixed(2) },
];

export default function SelectionRationale({ rationale, predictedPCorrect }) {
  if (!rationale) return null;

  const projected = rationale.projected_candidates || [];

  return (
    <div className="card p-5">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-medium text-ink">Selection rationale</h3>
        <span className="font-mono text-xs text-ink-muted">
          {rationale.strategy.replace('_', ' ')}
        </span>
      </div>

      <p className="mt-2 text-xs leading-relaxed text-ink-secondary">{rationale.explanation}</p>

      <div className="mt-4 flex items-center justify-between rounded-lg border border-hairline bg-deepest px-3 py-2 text-xs">
        <span className="text-ink-secondary">Predicted P(correct)</span>
        <span className="font-mono font-medium text-accent tabular-nums">
          {Math.round((predictedPCorrect ?? 0.5) * 100)}%
        </span>
      </div>

      <div className="mt-4 space-y-3">
        {METRICS.map(({ key, label, max, color, fmt }) => {
          const val = Number(rationale[key] ?? 0);
          const pct = Math.min(100, Math.round((val / max) * 100));
          return (
            <div key={key}>
              <div className="flex justify-between text-xs">
                <span className="text-ink-secondary">{label}</span>
                <span className="font-mono text-ink tabular-nums">{fmt(val)}</span>
              </div>
              <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-raised">
                <div
                  className={`h-full rounded-full ${color}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>

      {projected.length > 0 ? (
        <div className="mt-5 border-t border-hairline pt-4">
          <p className="text-xs font-medium text-ink-secondary">Top projected candidates</p>
          <div className="mt-2.5 space-y-2">
            {projected.map((cand, idx) => (
              <div
                key={cand.question_id}
                className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs ${
                  cand.selected
                    ? 'border-accent-border bg-accent-soft text-ink'
                    : 'border-hairline bg-deepest text-ink-secondary'
                }`}
              >
                <div className="flex items-center gap-2 truncate">
                  <span className="font-mono text-[11px] text-ink-muted">#{idx + 1}</span>
                  <span className="font-mono font-medium text-ink">{cand.question_id}</span>
                  <span className="truncate">{cand.subject}</span>
                </div>
                <div className="flex items-center gap-3 font-mono text-[11px] tabular-nums">
                  <span>b={cand.difficulty_b.toFixed(2)}</span>
                  <span>P={Math.round(cand.predicted_p_correct * 100)}%</span>
                  <span className={cand.selected ? 'font-medium text-accent' : ''}>
                    +{cand.expected_information_gain.toFixed(3)}b
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

import React from 'react';
import {
  Area,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export default function MasterySidebar({
  theta,
  se,
  entropyBits,
  questionsAnswered,
  totalQuestions,
  accuracy,
  thetaTrajectory,
  conceptMasteryMap,
  concepts,
  trackFilter = 'All Tracks',
  selectedSubjects = [],
  detectedMisconceptions,
}) {
  const remaining = Math.max(0, totalQuestions - questionsAnswered);
  const pctDone = totalQuestions > 0 ? Math.round((questionsAnswered / totalQuestions) * 100) : 0;

  const rows = (concepts || [])
    .filter((c) => trackFilter === 'All Tracks' || c.track === trackFilter || conceptMasteryMap[c.concept_id])
    .filter((c) => selectedSubjects.length === 0 || selectedSubjects.includes(c.subject) || conceptMasteryMap[c.concept_id])
    .map((c) => {
      const live = conceptMasteryMap[c.concept_id];
      const mastery = live ? live.mastery : c.bkt_parameters?.p_init ?? 0.35;
      const attempts = live ? live.attempts : 0;
      return {
        concept_id: c.concept_id,
        concept_name: c.concept_name,
        mastery,
        attempts,
      };
    })
    .sort((a, b) => {
      if ((a.attempts > 0) !== (b.attempts > 0)) return a.attempts > 0 ? -1 : 1;
      return a.mastery - b.mastery;
    });

  return (
    <div className="space-y-4">
      {/* Progress */}
      <div className="card p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-ink">Session progress</h3>
          <span className="font-mono text-xs text-ink-muted tabular-nums">{remaining} left</span>
        </div>

        <div className="mt-3 flex items-center justify-between text-xs tabular-nums">
          <span className="text-ink-secondary">
            {questionsAnswered} of {totalQuestions} answered
          </span>
          <span className="font-mono text-ink">{pctDone}%</span>
        </div>
        <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-raised">
          <div className="h-full rounded-full bg-accent" style={{ width: `${pctDone}%` }} />
        </div>
      </div>

      {/* Key Moment: Live Ability Trajectory */}
      <div className="card p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-ink">Estimated ability (θ)</h3>
          <span className="font-mono text-xs text-ink-muted tabular-nums">SE ±{se.toFixed(2)}</span>
        </div>

        <div className="mt-2 flex items-baseline gap-2.5">
          <span className="font-mono text-3xl font-medium tracking-[-0.02em] text-ink tabular-nums">
            {theta >= 0 ? `+${theta.toFixed(2)}` : theta.toFixed(2)}
          </span>
          <span className="font-mono text-xs text-ink-muted tabular-nums">
            {Math.round(accuracy * 100)}% acc · H={entropyBits.toFixed(2)}b
          </span>
        </div>
        <p className="mt-1 text-xs text-ink-muted">
          Green line: ability (θ) · Dashed: item difficulty (b)
        </p>

        <div className="mt-3 h-36 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={thetaTrajectory} margin={{ top: 6, right: 6, left: -26, bottom: 0 }}>
              <defs>
                <linearGradient id="thetaLiveGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#4cc38a" stopOpacity={0.22} />
                  <stop offset="95%" stopColor="#4cc38a" stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="step" tick={{ fontSize: 11, fill: '#85858b' }} stroke="rgba(237,237,237,0.08)" />
              <YAxis domain={[-2.5, 2.5]} tick={{ fontSize: 11, fill: '#85858b' }} stroke="rgba(237,237,237,0.08)" />
              <ReferenceLine y={0} stroke="rgba(237,237,237,0.12)" strokeDasharray="3 3" />
              <Tooltip
                contentStyle={{
                  fontSize: 12,
                  borderRadius: 8,
                  backgroundColor: '#19191b',
                  borderColor: 'rgba(237,237,237,0.14)',
                  color: '#ededed',
                }}
                formatter={(val, name) => [Number(val).toFixed(2), name === 'theta' ? 'Ability (θ)' : 'Item difficulty (b)']}
                labelFormatter={(l) => `Step ${l}`}
              />
              <Area
                type="monotone"
                dataKey="theta"
                stroke="#4cc38a"
                strokeWidth={2}
                fill="url(#thetaLiveGrad)"
                dot={{ r: 3, fill: '#4cc38a', stroke: '#141415' }}
              />
              <Line
                type="monotone"
                dataKey="difficulty_b"
                stroke="#a1a1a6"
                strokeWidth={1.5}
                strokeDasharray="4 3"
                dot={{ r: 2, fill: '#a1a1a6' }}
                connectNulls
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Concept Mastery */}
      <div className="card p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-ink">Concept mastery</h3>
          <span className="font-mono text-xs text-ink-muted tabular-nums">
            {rows.filter((r) => r.attempts > 0).length}/{rows.length} assessed
          </span>
        </div>

        <div className="mt-3 max-h-60 space-y-2.5 overflow-y-auto pr-1">
          {rows.map((c) => {
            const pct = Math.round(c.mastery * 100);
            const barColor =
              c.attempts === 0
                ? 'bg-hover'
                : pct >= 78
                  ? 'bg-accent'
                  : pct >= 50
                    ? 'bg-warn'
                    : 'bg-danger';
            return (
              <div key={c.concept_id}>
                <div className="flex items-center justify-between text-xs">
                  <span className={`truncate pr-2 ${c.attempts > 0 ? 'text-ink' : 'text-ink-muted'}`}>
                    {c.concept_name}
                  </span>
                  <span className="shrink-0 font-mono text-ink-secondary tabular-nums">
                    {pct}%{c.attempts > 0 ? ` (${c.attempts})` : ''}
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-raised">
                  <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Misconceptions caught */}
      {detectedMisconceptions.length > 0 ? (
        <div className="card p-5">
          <h3 className="text-sm font-medium text-ink">Misconceptions detected</h3>
          <div className="mt-3 space-y-2">
            {detectedMisconceptions.map((m) => (
              <div key={m.misconception_id} className="rounded-lg border border-warn-border bg-warn-soft p-3">
                <div className="flex items-center justify-between font-mono text-xs text-warn">
                  <span>{m.category}</span>
                  <span className="tabular-nums">{Math.round(m.posterior_probability * 100)}%</span>
                </div>
                <p className="mt-1 text-xs text-ink">{m.name}</p>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

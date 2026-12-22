import React from 'react';
import {
  Area,
  AreaChart,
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
  detectedMisconceptions,
}) {
  const remaining = Math.max(0, totalQuestions - questionsAnswered);
  const pctDone = totalQuestions > 0 ? Math.round((questionsAnswered / totalQuestions) * 100) : 0;

  // Merge catalog concepts with live mastery updates
  const rows = (concepts || [])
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
      {/* Questions Remaining Indicator */}
      <div className="card p-4 sm:p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Live Knowledge Panel</h3>
          <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-[11px] font-bold text-brand-700 tabular-nums">
            {remaining} remaining
          </span>
        </div>

        <div className="mt-3 flex items-center justify-between text-xs text-slate-600 tabular-nums">
          <span>
            {questionsAnswered} of {totalQuestions} answered
          </span>
          <span className="font-semibold text-slate-900">{pctDone}% complete</span>
        </div>
        <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className="h-full rounded-full bg-gradient-to-r from-brand-600 to-teal-500 transition-all duration-300"
            style={{ width: `${pctDone}%` }}
          />
        </div>
      </div>

      {/* Estimated Ability (Theta) */}
      <div className="card p-4 sm:p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Estimated Ability (θ)</h3>
          <span className="rounded-full bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-700 tabular-nums">
            SE ±{se.toFixed(2)}
          </span>
        </div>

        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-3xl font-bold tracking-tight text-slate-900 tabular-nums">
            {theta >= 0 ? `+${theta.toFixed(2)}` : theta.toFixed(2)}
          </span>
          <span className="text-xs text-slate-500 tabular-nums">
            · {Math.round(accuracy * 100)}% acc · H={entropyBits.toFixed(2)} bits
          </span>
        </div>

        <div className="mt-3 h-28 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={thetaTrajectory} margin={{ top: 6, right: 6, left: -26, bottom: 0 }}>
              <defs>
                <linearGradient id="thetaLiveGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.28} />
                  <stop offset="95%" stopColor="#4f46e5" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <XAxis dataKey="step" tick={{ fontSize: 10 }} stroke="#94a3b8" />
              <YAxis domain={[-2.5, 2.5]} tick={{ fontSize: 10 }} stroke="#94a3b8" />
              <ReferenceLine y={0} stroke="#cbd5e1" strokeDasharray="3 3" />
              <Tooltip
                contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: '#e2e8f0' }}
                formatter={(val) => [Number(val).toFixed(2), 'θ']}
                labelFormatter={(l) => `Step ${l}`}
              />
              <Area
                type="monotone"
                dataKey="theta"
                stroke="#4f46e5"
                strokeWidth={2.2}
                fill="url(#thetaLiveGrad)"
                dot={{ r: 3, fill: '#4f46e5' }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Concept Mastery Progress Bars */}
      <div className="card p-4 sm:p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Concept Mastery (BKT)</h3>
          <span className="text-[11px] text-slate-400">
            {rows.filter((r) => r.attempts > 0).length}/{rows.length} assessed
          </span>
        </div>

        <div className="mt-3 max-h-60 space-y-2.5 overflow-y-auto pr-1">
          {rows.map((c) => {
            const pct = Math.round(c.mastery * 100);
            const barColor =
              c.attempts === 0
                ? 'bg-slate-300'
                : pct >= 78
                  ? 'bg-emerald-500'
                  : pct >= 50
                    ? 'bg-amber-500'
                    : 'bg-rose-500';
            return (
              <div key={c.concept_id}>
                <div className="flex items-center justify-between text-xs">
                  <span
                    className={`truncate pr-2 ${
                      c.attempts > 0 ? 'font-semibold text-slate-800' : 'text-slate-500'
                    }`}
                  >
                    {c.concept_name}
                  </span>
                  <span className="shrink-0 text-[11px] font-semibold text-slate-700 tabular-nums">
                    {pct}%{c.attempts > 0 ? ` (${c.attempts})` : ''}
                  </span>
                </div>
                <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${barColor}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Caught Misconceptions */}
      {detectedMisconceptions.length > 0 ? (
        <div className="card p-4 sm:p-5">
          <h3 className="text-sm font-semibold text-slate-900">Misconceptions Caught</h3>
          <div className="mt-2.5 space-y-2">
            {detectedMisconceptions.map((m) => (
              <div key={m.misconception_id} className="rounded-xl border border-rose-100 bg-rose-50/70 p-2.5">
                <div className="flex items-center justify-between text-[10px] font-bold uppercase text-rose-700">
                  <span>{m.category}</span>
                  <span className="tabular-nums">{Math.round(m.posterior_probability * 100)}% post.</span>
                </div>
                <p className="mt-0.5 text-xs font-medium text-slate-800">{m.name}</p>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

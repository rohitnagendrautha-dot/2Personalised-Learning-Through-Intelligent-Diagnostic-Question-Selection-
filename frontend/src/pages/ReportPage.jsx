import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client.js';
import StatCard from '../components/StatCard.jsx';
import { AlertTriangleIcon, ArrowLeftIcon, ArrowRightIcon, CheckCircleIcon } from '../components/Icons.jsx';

export default function ReportPage({ sessionId, onStartNew, onBack }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!sessionId) return;
    setLoading(true);
    api
      .getReport(sessionId)
      .then((data) => {
        setReport(data);
        setError('');
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [sessionId]);

  if (!sessionId) {
    return (
      <div className="card p-10 text-center">
        <p className="text-sm text-ink-secondary">
          Complete a diagnostic session to unlock your personalised learning pathway.
        </p>
        <button
          type="button"
          onClick={onStartNew}
          className="mt-4 rounded-xl bg-ink text-deepest px-5 py-2.5 text-sm font-semibold hover:opacity-90"
        >
          Start Adaptive Quiz
        </button>
      </div>
    );
  }

  if (loading) {
    return <div className="card p-10 text-center text-sm text-ink-muted">Building personalised learning pathway...</div>;
  }

  if (error || !report) {
    return (
      <div className="card border-danger-border bg-danger-soft p-6 text-sm text-danger">
        {error || 'Unable to load diagnostic report.'}
      </div>
    );
  }

  const assessedChartData = report.all_concepts
    .filter((c) => c.attempts > 0)
    .map((c) => ({
      name: c.concept_name.length > 22 ? `${c.concept_name.slice(0, 20)}…` : c.concept_name,
      mastery: Math.round(c.mastery_probability * 100),
      status: c.status,
    }))
    .sort((a, b) => a.mastery - b.mastery);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            {onBack ? (
              <button
                type="button"
                onClick={onBack}
                className="inline-flex items-center gap-1 rounded-lg border border-hairline bg-deepest px-2.5 py-1 text-xs font-semibold text-ink transition hover:border-accent hover:bg-raised hover:text-accent"
              >
                <ArrowLeftIcon className="h-3.5 w-3.5" />
                <span>Back</span>
              </button>
            ) : null}
            <span className="inline-flex rounded-full bg-accent-soft px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wide text-accent ring-1 ring-accent-border">
              Personalised Learning Pathway
            </span>
          </div>
          <h1 className="mt-1.5 text-2xl font-medium tracking-tight text-white">
            {report.learner_name} — Diagnostic Report
          </h1>
          <p className="mt-0.5 text-sm text-ink-muted">
            Strategy: <span className="font-semibold uppercase text-accent">{report.strategy.replace('_', ' ')}</span> ·{' '}
            {report.questions_answered} questions assessed · Posterior entropy {report.ability_entropy_bits.toFixed(2)} bits
          </p>
        </div>
        <button
          type="button"
          onClick={onStartNew}
          className="inline-flex items-center gap-2 rounded-xl bg-ink text-deepest px-4 py-2.5 text-sm font-semibold  transition hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
        >
          <span>Run Another Diagnostic</span>
          <ArrowRightIcon className="h-4 w-4" />
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Estimated Ability (θ)"
          value={report.ability_theta >= 0 ? `+${report.ability_theta.toFixed(2)}` : report.ability_theta.toFixed(2)}
          subtext={`Posterior SE ±${report.ability_se.toFixed(2)}`}
          tone="emerald"
        />
        <StatCard
          label="Accuracy"
          value={`${Math.round(report.accuracy * 100)}%`}
          subtext={`${report.questions_answered} answered`}
          tone="slate"
        />
        <StatCard
          label="Weak Concepts"
          value={report.weak_concepts.length}
          subtext={`${report.strong_concepts.length} strong area(s)`}
          tone={report.weak_concepts.length > 0 ? 'rose' : 'emerald'}
        />
        <StatCard
          label="Misconceptions Found"
          value={report.misconceptions_detected.length}
          subtext="Mapped from wrong distractors"
          tone={report.misconceptions_detected.length > 0 ? 'amber' : 'emerald'}
        />
      </div>

      {/* Recommended Practice Order Banner */}
      {report.recommended_practice_order?.length > 0 ? (
        <div className="card border-accent-border bg-accent-soft p-5">
          <h2 className="text-xs font-medium uppercase tracking-wide text-accent">
            Recommended Practice Sequence
          </h2>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {report.recommended_practice_order.map((stepText, idx) => (
              <React.Fragment key={stepText}>
                <span className="inline-flex items-center gap-2 rounded-xl border border-accent-border bg-deepest px-3 py-2 text-xs font-semibold text-ink ">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-ink text-deepest text-[10px] font-medium">
                    {idx + 1}
                  </span>
                  {stepText}
                </span>
                {idx < report.recommended_practice_order.length - 1 ? (
                  <ArrowRightIcon className="h-4 w-4 text-brand-600" />
                ) : null}
              </React.Fragment>
            ))}
          </div>
        </div>
      ) : null}

      {/* Ranked Weak Areas Chart + Pathway Cards */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="space-y-5 lg:col-span-6">
          <div className="card p-5">
            <h2 className="text-base font-semibold text-white">Assessed Concept Mastery</h2>
            <p className="mt-0.5 text-xs text-ink-muted">
              Ranked weakest to strongest so learners focus effort where it counts most.
            </p>
            <div className="mt-4 h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={assessedChartData} layout="vertical" margin={{ left: 10, right: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(237,237,237,0.06)" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: '#85858b' }} />
                  <YAxis type="category" dataKey="name" width={145} tick={{ fontSize: 11, fill: '#a1a1a6' }} />
                  <Tooltip
                    formatter={(v) => [`${v}%`, 'Mastery']}
                    contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: 'rgba(237,237,237,0.14)', backgroundColor: '#19191b', color: '#ededed' }}
                  />
                  <Bar dataKey="mastery" radius={[0, 6, 6, 0]}>
                    {assessedChartData.map((entry, idx) => (
                      <Cell
                        key={idx}
                        fill={entry.mastery >= 78 ? '#059669' : entry.mastery >= 50 ? '#d97706' : '#e11d48'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card p-5">
            <h2 className="text-base font-semibold text-white">Detected Misconceptions</h2>
            {report.misconceptions_detected.length === 0 ? (
              <div className="mt-3 flex items-center gap-2 rounded-xl border border-accent-border bg-accent-soft p-3 text-xs font-medium text-accent">
                <CheckCircleIcon className="h-4 w-4 shrink-0 text-brand-600" />
                No recurring misconceptions detected in this session.
              </div>
            ) : (
              <div className="mt-3 space-y-3">
                {report.misconceptions_detected.map((m) => (
                  <div key={m.misconception_id} className="rounded-xl border border-warn-border bg-warn-soft p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1 rounded bg-warn-soft px-2 py-0.5 text-[10px] font-medium uppercase text-warn ring-1 ring-warn-border">
                        <AlertTriangleIcon className="h-3 w-3" /> {m.severity} · {m.times_triggered}× triggered
                      </span>
                      <span className="text-[11px] font-semibold text-warn tabular-nums">
                        {Math.round(m.posterior_probability * 100)}% posterior
                      </span>
                    </div>
                    <p className="mt-1.5 text-sm font-semibold text-white">{m.name}</p>
                    <p className="mt-1 text-xs text-ink">{m.remediation}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="card p-5 lg:col-span-6">
          <h2 className="text-base font-semibold text-white">Actionable Study Pathway</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Step-by-step plan generated from your misconception posteriors and BKT mastery scores.
          </p>
          <div className="mt-4 space-y-3">
            {report.personalised_learning_pathway.map((item) => (
              <div key={item.order} className="relative rounded-xl border border-hairline bg-deepest p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="flex h-6 w-6 items-center justify-center rounded-full bg-raised text-ink ring-1 ring-hairline-strong text-xs font-medium tabular-nums">
                      {item.order}
                    </span>
                    <span className="text-[11px] font-medium uppercase tracking-wide text-accent">
                      {item.phase}
                    </span>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium uppercase ${
                      item.priority === 'High'
                        ? 'bg-danger-soft text-danger'
                        : item.priority === 'Medium'
                          ? 'bg-warn-soft text-warn'
                          : 'bg-emerald-500/20 text-accent'
                    }`}
                  >
                    {item.priority}
                  </span>
                </div>
                <p className="mt-2 text-sm font-semibold text-white">{item.title}</p>
                <p className="mt-0.5 text-xs text-ink-muted">{item.rationale}</p>
                <p className="mt-2 rounded-lg border border-hairline bg-deepest p-2.5 text-xs text-ink">
                  <span className="font-semibold text-white">Action Step:</span> {item.recommended_action}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

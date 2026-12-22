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
import { AlertTriangleIcon, ArrowRightIcon, CheckCircleIcon } from '../components/Icons.jsx';

export default function ReportPage({ sessionId, onStartNew }) {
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
        <p className="text-sm text-slate-600">
          Complete a diagnostic session to unlock your personalised learning pathway.
        </p>
        <button
          type="button"
          onClick={onStartNew}
          className="mt-4 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
        >
          Start Adaptive Quiz
        </button>
      </div>
    );
  }

  if (loading) {
    return <div className="card p-10 text-center text-sm text-slate-500">Building personalised learning pathway...</div>;
  }

  if (error || !report) {
    return (
      <div className="card border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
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
          <span className="inline-flex rounded-full bg-brand-50 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-brand-700">
            Personalised Learning Pathway
          </span>
          <h1 className="mt-1.5 text-2xl font-bold tracking-tight text-slate-900">
            {report.learner_name} — Diagnostic Report
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Strategy: <span className="font-semibold uppercase text-brand-700">{report.strategy.replace('_', ' ')}</span> ·{' '}
            {report.questions_answered} questions assessed · Posterior entropy {report.ability_entropy_bits.toFixed(2)} bits
          </p>
        </div>
        <button
          type="button"
          onClick={onStartNew}
          className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-700"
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
          tone="indigo"
        />
        <StatCard
          label="Accuracy"
          value={`${Math.round(report.accuracy * 100)}%`}
          subtext={`${report.questions_answered} answered`}
          tone="teal"
        />
        <StatCard
          label="Weak Concepts"
          value={report.weak_concepts.length}
          subtext={`${report.strong_concepts.length} strong area(s)`}
          tone={report.weak_concepts.length > 0 ? 'amber' : 'teal'}
        />
        <StatCard
          label="Misconceptions Found"
          value={report.misconceptions_detected.length}
          subtext="Mapped from wrong distractors"
          tone={report.misconceptions_detected.length > 0 ? 'rose' : 'teal'}
        />
      </div>

      {/* Recommended Practice Order Banner */}
      {report.recommended_practice_order?.length > 0 ? (
        <div className="card border-brand-200 bg-gradient-to-r from-brand-50/90 to-teal-50/70 p-5">
          <h2 className="text-xs font-bold uppercase tracking-wide text-brand-800">
            Recommended Practice Sequence
          </h2>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {report.recommended_practice_order.map((stepText, idx) => (
              <React.Fragment key={stepText}>
                <span className="inline-flex items-center gap-2 rounded-xl border border-white bg-white/90 px-3 py-2 text-xs font-semibold text-slate-800 shadow-sm">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-brand-600 text-[10px] font-bold text-white">
                    {idx + 1}
                  </span>
                  {stepText}
                </span>
                {idx < report.recommended_practice_order.length - 1 ? (
                  <ArrowRightIcon className="h-4 w-4 text-slate-400" />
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
            <h2 className="text-base font-semibold text-slate-900">Assessed Concept Mastery</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Ranked weakest to strongest so learners focus effort where it counts most.
            </p>
            <div className="mt-4 h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={assessedChartData} layout="vertical" margin={{ left: 10, right: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={145} tick={{ fontSize: 11 }} />
                  <Tooltip
                    formatter={(v) => [`${v}%`, 'Mastery']}
                    contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: '#e2e8f0' }}
                  />
                  <Bar dataKey="mastery" radius={[0, 6, 6, 0]}>
                    {assessedChartData.map((entry, idx) => (
                      <Cell
                        key={idx}
                        fill={entry.mastery >= 78 ? '#10b981' : entry.mastery >= 50 ? '#f59e0b' : '#f43f5e'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card p-5">
            <h2 className="text-base font-semibold text-slate-900">Detected Misconceptions</h2>
            {report.misconceptions_detected.length === 0 ? (
              <div className="mt-3 flex items-center gap-2 rounded-xl bg-emerald-50 p-3 text-xs font-medium text-emerald-800">
                <CheckCircleIcon className="h-4 w-4 shrink-0" />
                No recurring misconceptions detected in this session.
              </div>
            ) : (
              <div className="mt-3 space-y-3">
                {report.misconceptions_detected.map((m) => (
                  <div key={m.misconception_id} className="rounded-xl border border-rose-200 bg-rose-50/70 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1 rounded bg-rose-100 px-2 py-0.5 text-[10px] font-bold uppercase text-rose-700">
                        <AlertTriangleIcon className="h-3 w-3" /> {m.severity} · {m.times_triggered}× triggered
                      </span>
                      <span className="text-[11px] font-semibold text-rose-700 tabular-nums">
                        {Math.round(m.posterior_probability * 100)}% posterior
                      </span>
                    </div>
                    <p className="mt-1.5 text-sm font-semibold text-slate-900">{m.name}</p>
                    <p className="mt-1 text-xs text-slate-600">{m.remediation}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="card p-5 lg:col-span-6">
          <h2 className="text-base font-semibold text-slate-900">Actionable Study Pathway</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Step-by-step plan generated from your misconception posteriors and BKT mastery scores.
          </p>
          <div className="mt-4 space-y-3">
            {report.personalised_learning_pathway.map((item) => (
              <div key={item.order} className="relative rounded-xl border border-slate-200 bg-slate-50/60 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white tabular-nums">
                      {item.order}
                    </span>
                    <span className="text-[11px] font-bold uppercase tracking-wide text-brand-700">
                      {item.phase}
                    </span>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      item.priority === 'High'
                        ? 'bg-rose-100 text-rose-700'
                        : item.priority === 'Medium'
                          ? 'bg-amber-100 text-amber-700'
                          : 'bg-emerald-100 text-emerald-700'
                    }`}
                  >
                    {item.priority}
                  </span>
                </div>
                <p className="mt-2 text-sm font-semibold text-slate-900">{item.title}</p>
                <p className="mt-0.5 text-xs text-slate-500">{item.rationale}</p>
                <p className="mt-2 rounded-lg border border-slate-200/80 bg-white p-2.5 text-xs text-slate-700">
                  <span className="font-semibold text-slate-900">Action Step:</span> {item.recommended_action}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import { api } from '../api/client.js';
import StatCard from '../components/StatCard.jsx';
import { SearchIcon } from '../components/Icons.jsx';

export default function DashboardPage({ subjects }) {
  const [overview, setOverview] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [subjectFilter, setSubjectFilter] = useState('All Subjects');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setLoading(true);
    api
      .getOverview()
      .then((data) => {
        setOverview(data);
        setError('');
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    api
      .getQuestions({ subject: subjectFilter, search })
      .then(setQuestions)
      .catch(() => {});
  }, [subjectFilter, search]);

  if (loading) {
    return <div className="card p-10 text-center text-sm text-slate-500">Loading cohort analytics...</div>;
  }

  if (error || !overview) {
    return <div className="card border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">{error}</div>;
  }

  const { kpis } = overview;
  const miscChart = overview.top_misconceptions.slice(0, 8).map((m) => ({
    name: m.name.length > 26 ? `${m.name.slice(0, 24)}…` : m.name,
    fullName: m.name,
    count: m.count,
    rate: m.rate,
    category: m.category,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Misconception & Cohort Analytics Hub
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Aggregated diagnostic signals across historical Eedi-style response logs and live sessions.
        </p>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Response Logs"
          value={(kpis.historical_responses + kpis.live_responses).toLocaleString()}
          subtext={`${kpis.historical_students} historical learners · ${kpis.live_responses} live`}
          tone="indigo"
        />
        <StatCard
          label="Diagnostic Bank"
          value={kpis.total_questions}
          subtext={`${kpis.total_concepts} concepts · ${kpis.total_misconceptions} misconceptions`}
          tone="teal"
        />
        <StatCard
          label="Cohort Accuracy"
          value={`${kpis.cohort_accuracy}%`}
          subtext="Baseline mean across all items"
          tone="amber"
        />
        <StatCard
          label="2PL IRT ROC-AUC"
          value={kpis.model_roc_auc.toFixed(3)}
          subtext="Held-out 80/20 student split"
          tone="rose"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-7">
          <h2 className="text-base font-semibold text-slate-900">Most Frequent Misconceptions</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Count of wrong-option selections mapped to each underlying misconception code.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={miscChart} layout="vertical" margin={{ left: 10, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={175} tick={{ fontSize: 11 }} />
                <Tooltip
                  formatter={(v, _name, props) => [`${v} triggers (${props.payload.rate}% exposure rate)`, 'Count']}
                  contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: '#e2e8f0' }}
                />
                <Bar dataKey="count" radius={[0, 6, 6, 0]} fill="#f43f5e" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-semibold text-slate-900">Calibrated Item Map (IRT 2PL)</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Difficulty (b) vs. Discrimination (a) — top-right items best separate high/low ability.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 10, right: 16, left: -12, bottom: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" dataKey="difficulty_b" name="Difficulty (b)" domain={[-2, 2]} tick={{ fontSize: 11 }} />
                <YAxis type="number" dataKey="discrimination_a" name="Discrimination (a)" domain={[0.6, 2.2]} tick={{ fontSize: 11 }} />
                <ZAxis type="number" dataKey="attempts" range={[50, 140]} />
                <Tooltip
                  cursor={{ strokeDasharray: '3 3' }}
                  contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: '#e2e8f0' }}
                  formatter={(v, name) => [v, name]}
                  labelFormatter={(_label, payload) =>
                    payload?.[0]?.payload
                      ? `${payload[0].payload.question_id} · ${payload[0].payload.concept_name}`
                      : ''
                  }
                />
                <Scatter data={overview.item_calibration} fill="#4f46e5" fillOpacity={0.78} />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Subject Error Rate Strip */}
      <div className="card p-5">
        <h2 className="text-base font-semibold text-slate-900">Accuracy by Subject Strand</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {overview.subject_stats.map((s) => (
            <div key={s.subject} className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
              <p className="text-xs font-semibold text-slate-700">{s.subject}</p>
              <p className="mt-1 text-2xl font-bold text-slate-900 tabular-nums">{s.accuracy}%</p>
              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                <div className="h-full rounded-full bg-teal-500" style={{ width: `${s.accuracy}%` }} />
              </div>
              <p className="mt-1.5 text-[11px] text-slate-500">{s.attempts} historical attempts</p>
            </div>
          ))}
        </div>
      </div>

      {/* Question Bank Explorer */}
      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Question Bank Inspector</h2>
            <p className="text-xs text-slate-500">Showing {questions.length} diagnostic items with calibrated IRT parameters.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <SearchIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                placeholder="Search question or concept..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="rounded-xl border border-slate-200 py-1.5 pl-9 pr-3 text-xs focus:border-brand-500 focus:outline-none"
              />
            </div>
            <select
              value={subjectFilter}
              onChange={(e) => setSubjectFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs focus:border-brand-500 focus:outline-none"
            >
              <option value="All Subjects">All Subjects</option>
              {subjects.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="max-h-96 overflow-y-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="sticky top-0 bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">ID</th>
                <th className="px-4 py-3">Question</th>
                <th className="px-4 py-3">Concept</th>
                <th className="px-4 py-3 text-right">Diff (b)</th>
                <th className="px-4 py-3 text-right">Disc (a)</th>
                <th className="px-4 py-3 text-right">Accuracy</th>
                <th className="px-4 py-3">Top Misconception</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {questions.map((q) => (
                <tr key={q.question_id} className="hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-semibold text-brand-700">{q.question_id}</td>
                  <td className="max-w-xs px-4 py-3 font-medium text-slate-900">{q.question_text}</td>
                  <td className="px-4 py-3 text-slate-600">{q.concept_name}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{q.difficulty_b.toFixed(2)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{q.discrimination_a.toFixed(2)}</td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums">{q.accuracy}%</td>
                  <td className="px-4 py-3">
                    {q.top_misconception_id ? (
                      <span className="rounded bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700">
                        {q.top_misconception_id}
                      </span>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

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
import { ArrowLeftIcon, SearchIcon } from '../components/Icons.jsx';

export default function DashboardPage({ currentUser, tracks = [], trackSubjects = {}, subjects = [], onBack }) {
  const [overview, setOverview] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [trackFilter, setTrackFilter] = useState(currentUser?.preferred_track || 'All Tracks');
  const [subjectFilter, setSubjectFilter] = useState('All Subjects');

  useEffect(() => {
    if (currentUser?.preferred_track) {
      setTrackFilter(currentUser.preferred_track);
    }
  }, [currentUser?.preferred_track]);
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

  const scopedSubjects =
    trackFilter === 'All Tracks' ? subjects : trackSubjects[trackFilter] || [];

  useEffect(() => {
    api
      .getQuestions({ track: trackFilter, subject: subjectFilter, search })
      .then(setQuestions)
      .catch(() => {});
  }, [trackFilter, subjectFilter, search]);

  if (loading) {
    return <div className="card p-10 text-center text-sm text-ink-muted">Loading cohort analytics...</div>;
  }

  if (error || !overview) {
    return <div className="card border-danger-border bg-danger-soft p-6 text-sm text-danger">{error}</div>;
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
        <div className="flex flex-wrap items-center gap-2.5">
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
          <h1 className="text-2xl font-medium tracking-tight text-white">
            Misconception &amp; Cohort Analytics Hub
          </h1>
        </div>
        <p className="mt-1 text-sm text-ink-muted">
          Aggregated diagnostic signals across historical Eedi-style response logs and live sessions.
        </p>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Response Logs"
          value={(kpis.historical_responses + kpis.live_responses).toLocaleString()}
          subtext={`${kpis.historical_students} historical learners · ${kpis.live_responses} live`}
          tone="emerald"
        />
        <StatCard
          label="Diagnostic Bank"
          value={kpis.total_questions}
          subtext={`${kpis.total_concepts} concepts · ${kpis.total_misconceptions} misconceptions`}
          tone="slate"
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
          tone="emerald"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-7">
          <h2 className="text-base font-semibold text-white">Most Frequent Misconceptions</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Count of wrong-option selections mapped to each underlying misconception code.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={miscChart} layout="vertical" margin={{ left: 10, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(237,237,237,0.06)" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11, fill: '#85858b' }} />
                <YAxis type="category" dataKey="name" width={175} tick={{ fontSize: 11, fill: '#a1a1a6' }} />
                <Tooltip
                  formatter={(v, _name, props) => [`${v} triggers (${props.payload.rate}% exposure rate)`, 'Count']}
                  contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: 'rgba(237,237,237,0.14)', backgroundColor: '#19191b', color: '#ededed' }}
                />
                <Bar dataKey="count" radius={[0, 6, 6, 0]} fill="#d99b26" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-semibold text-white">Calibrated Item Map (IRT 2PL)</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Difficulty (b) vs. Discrimination (a) — top-right items best separate high/low ability.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 10, right: 16, left: -12, bottom: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(237,237,237,0.06)" />
                <XAxis type="number" dataKey="difficulty_b" name="Difficulty (b)" domain={[-2, 2]} tick={{ fontSize: 11, fill: '#85858b' }} />
                <YAxis type="number" dataKey="discrimination_a" name="Discrimination (a)" domain={[0.6, 2.2]} tick={{ fontSize: 11, fill: '#85858b' }} />
                <ZAxis type="number" dataKey="attempts" range={[50, 140]} />
                <Tooltip
                  cursor={{ strokeDasharray: '3 3' }}
                  contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: 'rgba(237,237,237,0.14)', backgroundColor: '#19191b', color: '#ededed' }}
                  formatter={(v, name) => [v, name]}
                  labelFormatter={(_label, payload) =>
                    payload?.[0]?.payload
                      ? `${payload[0].payload.question_id} · ${payload[0].payload.concept_name}`
                      : ''
                  }
                />
                <Scatter data={overview.item_calibration} fill="#4cc38a" fillOpacity={0.82} />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Subject Error Rate Strip */}
      <div className="card p-5">
        <h2 className="text-base font-semibold text-white">Accuracy by Subject Strand</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {overview.subject_stats.map((s) => (
            <div key={s.subject} className="rounded-xl border border-hairline bg-deepest p-4">
              <p className="text-xs font-semibold text-ink">{s.subject}</p>
              <p className="mt-1 text-2xl font-medium text-white tabular-nums">{s.accuracy}%</p>
              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-raised">
                <div className="h-full rounded-full bg-ink text-deepest" style={{ width: `${s.accuracy}%` }} />
              </div>
              <p className="mt-1.5 text-[11px] text-ink-muted">{s.attempts} historical attempts</p>
            </div>
          ))}
        </div>
      </div>

      {/* Question Bank Explorer */}
      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-white">Question Bank Inspector</h2>
            <p className="text-xs text-ink-muted">Showing {questions.length} diagnostic items with calibrated IRT parameters.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <SearchIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted" />
              <input
                type="text"
                placeholder="Search question or concept..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="rounded-xl border border-hairline py-1.5 pl-9 pr-3 text-xs focus:border-accent focus:outline-none"
              />
            </div>
            <select
              value={trackFilter}
              onChange={(e) => {
                setTrackFilter(e.target.value);
                setSubjectFilter('All Subjects');
              }}
              className="rounded-xl border border-hairline bg-deepest px-3 py-1.5 text-xs focus:border-accent focus:outline-none"
            >
              <option value="All Tracks">All Tracks</option>
              {tracks.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
            <select
              value={subjectFilter}
              onChange={(e) => setSubjectFilter(e.target.value)}
              className="rounded-xl border border-hairline bg-deepest px-3 py-1.5 text-xs focus:border-accent focus:outline-none"
            >
              <option value="All Subjects">All Subjects</option>
              {scopedSubjects.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="max-h-96 overflow-y-auto">
          <table className="min-w-full divide-y divide-hairline text-left text-xs">
            <thead className="sticky top-0 bg-deepest text-[11px] uppercase tracking-wide text-ink-muted">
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
            <tbody className="divide-y divide-hairline bg-deepest">
              {questions.map((q) => (
                <tr key={q.question_id} className="hover:bg-raised/60">
                  <td className="px-4 py-3 font-semibold text-accent">{q.question_id}</td>
                  <td className="max-w-xs px-4 py-3 font-medium text-white">{q.question_text}</td>
                  <td className="px-4 py-3 text-ink-secondary">{q.concept_name}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{q.difficulty_b.toFixed(2)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{q.discrimination_a.toFixed(2)}</td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums">{q.accuracy}%</td>
                  <td className="px-4 py-3">
                    {q.top_misconception_id ? (
                      <span className="rounded bg-warn-soft px-2 py-0.5 text-[11px] font-medium text-warn ring-1 ring-warn-border">
                        {q.top_misconception_id}
                      </span>
                    ) : (
                      <span className="text-ink-muted">—</span>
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

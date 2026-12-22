import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client.js';
import StatCard from '../components/StatCard.jsx';
import { ArrowLeftIcon } from '../components/Icons.jsx';

export default function AdminDashboardPage({ onBack }) {
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');

  const [selectedUserId, setSelectedUserId] = useState(null);
  const [insights, setInsights] = useState(null);
  const [insightsLoading, setInsightsLoading] = useState(false);

  const loadAdminData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ov, us] = await Promise.all([api.getAdminOverview(), api.getAdminUsers()]);
      setOverview(ov);
      setUsers(us || []);
    } catch (err) {
      setError(err.message || 'Failed to load admin analytics');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAdminData();
  }, [loadAdminData]);

  async function openUserInsights(userId) {
    setSelectedUserId(userId);
    setInsightsLoading(true);
    setInsights(null);
    try {
      const data = await api.getAdminUserInsights(userId);
      setInsights(data);
    } catch (err) {
      setError(err.message || 'Could not load user insights');
    } finally {
      setInsightsLoading(false);
    }
  }

  const filteredUsers = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return users;
    return users.filter(
      (u) =>
        (u.username || '').toLowerCase().includes(q) ||
        (u.email || '').toLowerCase().includes(q) ||
        (u.preferred_track || '').toLowerCase().includes(q) ||
        (u.role || '').toLowerCase().includes(q),
    );
  }, [users, search]);

  if (loading) {
    return (
      <div className="card p-10 text-center">
        <p className="font-mono text-xs text-ink-muted">Loading admin analytics...</p>
      </div>
    );
  }

  const totals = overview?.totals || {};
  const trackData = overview?.accuracy_by_track || [];
  const topMisconceptions = overview?.top_misconceptions || [];
  const hardestQuestions = overview?.hardest_questions || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-5">
        <div>
          <div className="flex items-center gap-2">
            {onBack ? (
              <button
                type="button"
                onClick={onBack}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-hairline bg-surface px-2.5 text-xs font-medium text-ink-secondary transition-colors duration-150 ease-ui hover:border-hairline-strong hover:text-ink"
              >
                <ArrowLeftIcon className="h-3.5 w-3.5" />
                <span>Back</span>
              </button>
            ) : null}
            <h1 className="text-2xl font-medium tracking-[-0.015em] text-ink">Cohort overview</h1>
          </div>
          <p className="mt-1 text-sm text-ink-secondary">
            Learner performance, track accuracy, and recurring misconceptions from Supabase
          </p>
        </div>

        <button
          type="button"
          onClick={loadAdminData}
          className="h-9 rounded-lg border border-hairline bg-raised px-3.5 text-xs font-medium text-ink transition-colors duration-150 ease-ui hover:border-hairline-strong hover:bg-hover"
        >
          Refresh
        </button>
      </div>

      {error ? (
        <div className="rounded-lg border border-danger-border bg-danger-soft px-4 py-3 text-xs text-danger">
          {error}
        </div>
      ) : null}

      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Registered learners"
          value={totals.total_users ?? 0}
          subtext={`${totals.total_sessions ?? 0} total sessions`}
        />
        <StatCard
          label="Average accuracy"
          value={`${totals.avg_accuracy ?? 0}%`}
          subtext={`${totals.total_answers ?? 0} answers recorded`}
        />
        <StatCard
          label="Average ability (θ)"
          value={
            typeof totals.avg_theta === 'number'
              ? `${totals.avg_theta >= 0 ? '+' : ''}${totals.avg_theta.toFixed(2)}`
              : '0.00'
          }
          subtext={`${totals.completed_sessions ?? 0} completed runs`}
        />
        <StatCard
          label="Misconceptions caught"
          value={totals.misconceptions_caught ?? 0}
          subtext="Across all attempts"
        />
      </div>

      {/* Main Chart (2/3) + Misconceptions Ranked List (1/3) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-8">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-medium text-ink">Accuracy by track</h2>
            <span className="font-mono text-xs text-ink-muted">Live attempts</span>
          </div>
          {trackData.length === 0 ? (
            <p className="py-16 text-center text-xs text-ink-muted">No session answers yet</p>
          ) : (
            <div className="h-[280px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trackData} margin={{ top: 8, right: 12, left: -18, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(237,237,237,0.06)" vertical={false} />
                  <XAxis
                    dataKey="track"
                    tick={{ fontSize: 11, fill: '#85858b' }}
                    angle={-10}
                    textAnchor="end"
                    height={48}
                    axisLine={{ stroke: 'rgba(237,237,237,0.08)' }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fontSize: 11, fill: '#85858b' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    formatter={(v, _n, props) => [`${v}% (${props.payload.attempts} attempts)`, 'Accuracy']}
                    contentStyle={{
                      fontSize: 12,
                      borderRadius: 8,
                      borderColor: 'rgba(237,237,237,0.14)',
                      backgroundColor: '#19191b',
                      color: '#ededed',
                    }}
                    cursor={{ fill: 'rgba(237,237,237,0.04)' }}
                  />
                  <Bar dataKey="accuracy" fill="#4cc38a" radius={[6, 6, 0, 0]} maxBarSize={56} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card p-5 lg:col-span-4">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-medium text-ink">Top misconceptions</h2>
            <span className="font-mono text-xs text-ink-muted">Hits</span>
          </div>
          {topMisconceptions.length === 0 ? (
            <p className="py-12 text-center text-xs text-ink-muted">No misconceptions triggered yet</p>
          ) : (
            <div className="space-y-3">
              {topMisconceptions.slice(0, 6).map((m) => {
                const max = topMisconceptions[0]?.count || 1;
                const pct = Math.round((m.count / max) * 100);
                return (
                  <div key={m.misconception_id}>
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="truncate text-ink">{m.name}</span>
                      <span className="shrink-0 font-mono text-ink-secondary tabular-nums">{m.count}</span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-raised">
                      <div className="h-full rounded-full bg-warn" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* All Users Table + Drill-down Panel */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className={`card overflow-hidden ${selectedUserId ? 'xl:col-span-7' : 'xl:col-span-12'}`}>
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline p-5">
            <div>
              <h2 className="text-sm font-medium text-ink">
                Learners ({filteredUsers.length})
              </h2>
              <p className="text-xs text-ink-muted">Select a row to inspect mastery, misconceptions, and session history</p>
            </div>
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search"
              className="h-9 w-full rounded-lg border border-hairline bg-deepest px-3 text-xs text-ink placeholder-ink-muted outline-none transition-colors duration-150 ease-ui focus:border-accent sm:w-56"
            />
          </div>

          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-hairline text-left text-xs">
              <thead className="bg-deepest text-ink-muted">
                <tr>
                  <th className="px-4 py-3 font-medium">User</th>
                  <th className="px-4 py-3 font-medium">Role</th>
                  <th className="px-4 py-3 text-right font-medium">Sessions</th>
                  <th className="px-4 py-3 text-right font-medium">Accuracy</th>
                  <th className="px-4 py-3 text-right font-medium">Latest θ</th>
                  <th className="px-4 py-3 text-right font-medium">Misconc.</th>
                  <th className="px-4 py-3 text-right font-medium">Last active</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {filteredUsers.map((u) => {
                  const active = selectedUserId === u.user_id;
                  return (
                    <tr
                      key={u.user_id}
                      onClick={() => openUserInsights(u.user_id)}
                      className={`cursor-pointer transition-colors duration-150 ease-ui ${
                        active ? 'bg-accent-soft' : 'hover:bg-raised/60'
                      }`}
                    >
                      <td className="px-4 py-3">
                        <p className="font-medium text-ink">{u.username}</p>
                        <p className="font-mono text-[11px] text-ink-muted">
                          {u.email || u.preferred_track || u.user_id}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <span className={u.role === 'admin' ? 'tag-warn' : 'tag-neutral'}>
                          {u.role}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-ink-secondary tabular-nums">{u.sessions_count}</td>
                      <td className="px-4 py-3 text-right font-mono text-ink tabular-nums">{u.accuracy}%</td>
                      <td className="px-4 py-3 text-right font-mono text-ink-secondary tabular-nums">
                        {u.latest_theta === null || u.latest_theta === undefined
                          ? '—'
                          : `${u.latest_theta >= 0 ? '+' : ''}${u.latest_theta.toFixed(2)}`}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-ink-secondary tabular-nums">{u.misconceptions_count}</td>
                      <td className="px-4 py-3 text-right font-mono text-[11px] text-ink-muted tabular-nums">
                        {u.last_active ? new Date(u.last_active).toLocaleDateString() : '—'}
                      </td>
                    </tr>
                  );
                })}
                {filteredUsers.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-xs text-ink-muted">
                      No matching learners found
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>

        {/* Drill-Down Panel */}
        {selectedUserId ? (
          <div className="card p-5 xl:col-span-5">
            <div className="flex items-start justify-between gap-2 border-b border-hairline pb-3">
              <div>
                <p className="text-xs text-ink-muted">Learner detail</p>
                <h3 className="mt-0.5 text-lg font-medium text-ink">
                  {insights?.user?.username || 'Loading...'}
                </h3>
                {insights?.user?.email ? (
                  <p className="font-mono text-xs text-ink-muted">{insights.user.email}</p>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedUserId(null);
                  setInsights(null);
                }}
                className="rounded-lg border border-hairline bg-raised px-2.5 py-1 text-xs font-medium text-ink-secondary hover:text-ink"
              >
                Close
              </button>
            </div>

            {insightsLoading ? (
              <p className="py-10 text-center font-mono text-xs text-ink-muted">Loading learner insights...</p>
            ) : insights ? (
              <div className="mt-4 space-y-5">
                <div className="grid grid-cols-3 gap-2">
                  <div className="rounded-lg border border-hairline bg-deepest p-3">
                    <p className="text-xs text-ink-muted">Sessions</p>
                    <p className="mt-1 font-mono text-lg font-medium text-ink tabular-nums">{insights.summary.sessions_count}</p>
                  </div>
                  <div className="rounded-lg border border-hairline bg-deepest p-3">
                    <p className="text-xs text-ink-muted">Accuracy</p>
                    <p className="mt-1 font-mono text-lg font-medium text-accent tabular-nums">{insights.summary.accuracy}%</p>
                  </div>
                  <div className="rounded-lg border border-hairline bg-deepest p-3">
                    <p className="text-xs text-ink-muted">Latest θ</p>
                    <p className="mt-1 font-mono text-lg font-medium text-ink tabular-nums">
                      {insights.summary.latest_theta === null
                        ? '—'
                        : `${insights.summary.latest_theta >= 0 ? '+' : ''}${insights.summary.latest_theta.toFixed(2)}`}
                    </p>
                  </div>
                </div>

                <div>
                  <h4 className="mb-2 text-xs font-medium text-ink-secondary">
                    Concept mastery ({insights.concept_mastery.length})
                  </h4>
                  {insights.concept_mastery.length === 0 ? (
                    <p className="text-xs text-ink-muted">No concepts assessed yet</p>
                  ) : (
                    <div className="max-h-44 space-y-2.5 overflow-y-auto pr-1">
                      {insights.concept_mastery.map((c) => {
                        const color =
                          c.mastery_pct >= 78 ? 'bg-accent' : c.mastery_pct >= 50 ? 'bg-warn' : 'bg-danger';
                        return (
                          <div key={c.concept_id}>
                            <div className="flex justify-between text-xs">
                              <span className="truncate pr-2 text-ink">{c.concept_name}</span>
                              <span className="font-mono text-ink-secondary tabular-nums">{c.mastery_pct}%</span>
                            </div>
                            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-raised">
                              <div className={`h-full rounded-full ${color}`} style={{ width: `${c.mastery_pct}%` }} />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div>
                  <h4 className="mb-2 text-xs font-medium text-ink-secondary">
                    Misconceptions ({insights.misconceptions_caught.length})
                  </h4>
                  {insights.misconceptions_caught.length === 0 ? (
                    <p className="text-xs text-ink-muted">None detected</p>
                  ) : (
                    <div className="space-y-2">
                      {insights.misconceptions_caught.slice(0, 5).map((m) => (
                        <div key={m.misconception_id} className="rounded-lg border border-warn-border bg-warn-soft p-3 text-xs">
                          <div className="flex justify-between font-mono text-warn">
                            <span>{m.category}</span>
                            <span className="tabular-nums">{m.count}x</span>
                          </div>
                          <p className="mt-1 text-ink">{m.name}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {insights.recommended_pathway?.length > 0 ? (
                  <div>
                    <h4 className="mb-2 text-xs font-medium text-ink-secondary">Recommended pathway</h4>
                    <div className="space-y-1.5">
                      {insights.recommended_pathway.slice(0, 4).map((step, idx) => (
                        <div
                          key={`${step.concept_id || step.concept_name}-${idx}`}
                          className="rounded-lg border border-hairline bg-deepest px-3 py-2 text-xs text-ink"
                        >
                          <span className="mr-2 font-mono text-ink-muted">{idx + 1}.</span>
                          {step.concept_name || step.action || JSON.stringify(step)}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}

                <div>
                  <h4 className="mb-2 text-xs font-medium text-ink-secondary">Sessions</h4>
                  <div className="max-h-36 space-y-1.5 overflow-y-auto pr-1">
                    {insights.sessions.map((s) => (
                      <div
                        key={s.session_id}
                        className="flex items-center justify-between rounded-lg border border-hairline bg-deepest px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="text-ink">{s.track_filter}</p>
                          <p className="font-mono text-[11px] text-ink-muted">{s.session_id}</p>
                        </div>
                        <div className="text-right font-mono tabular-nums">
                          <p className="text-ink">{s.accuracy}%</p>
                          <p className="text-[11px] text-ink-muted">θ={s.latest_theta.toFixed(2)}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>

      {/* Hardest Questions */}
      <div className="card overflow-hidden">
        <div className="border-b border-hairline p-5">
          <h2 className="text-sm font-medium text-ink">Hardest items</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-hairline text-left text-xs">
            <thead className="bg-deepest text-ink-muted">
              <tr>
                <th className="px-4 py-3 font-medium">Item</th>
                <th className="px-4 py-3 font-medium">Question</th>
                <th className="px-4 py-3 font-medium">Subject</th>
                <th className="px-4 py-3 text-right font-medium">Attempts</th>
                <th className="px-4 py-3 text-right font-medium">Accuracy</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {hardestQuestions.map((q) => (
                <tr key={q.question_id} className="hover:bg-raised/60">
                  <td className="px-4 py-3 font-mono text-ink-secondary">{q.question_id}</td>
                  <td className="max-w-md px-4 py-3 text-ink">{q.question_text}</td>
                  <td className="px-4 py-3 text-ink-secondary">
                    <span className="block text-ink">{q.subject}</span>
                    <span className="text-[11px] text-ink-muted">{q.track}</span>
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-ink-secondary tabular-nums">{q.attempts}</td>
                  <td className="px-4 py-3 text-right font-mono font-medium tabular-nums">
                    <span className={q.accuracy < 45 ? 'text-danger' : q.accuracy < 70 ? 'text-warn' : 'text-accent'}>
                      {q.accuracy}%
                    </span>
                  </td>
                </tr>
              ))}
              {hardestQuestions.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-xs text-ink-muted">
                    No question attempts recorded yet
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

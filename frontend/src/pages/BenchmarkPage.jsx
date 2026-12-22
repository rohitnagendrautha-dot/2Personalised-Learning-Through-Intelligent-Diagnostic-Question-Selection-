import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client.js';
import StatCard from '../components/StatCard.jsx';
import { ArrowLeftIcon, RefreshIcon, SparkIcon } from '../components/Icons.jsx';

const STRATEGY_META = {
  active_eig: { label: 'Adaptive (Active EIG)', short: 'Active EIG', color: '#4cc38a' },
  uncertainty: { label: 'Uncertainty Sampling', short: 'Uncertainty', color: '#a1a1a6' },
  linear: { label: 'Linear Baseline', short: 'Linear', color: '#d99b26' },
  random: { label: 'Random Quiz', short: 'Random', color: '#52525b' },
};

export default function BenchmarkPage({ onBack }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  async function runSim(isRefresh = false) {
    if (isRefresh) setRunning(true);
    else setLoading(true);
    try {
      const res = await api.runBenchmark({
        test_ratio: 0.2,
        n_sim_students: 20,
        horizon: 10,
        seed: isRefresh ? Math.floor(Math.random() * 10000) : 42,
      });
      setData(res);
      setError('');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setRunning(false);
    }
  }

  useEffect(() => {
    runSim(false);
  }, []);

  if (loading) {
    return (
      <div className="card p-10 text-center text-sm text-ink-muted">
        Running Adaptive vs. Random benchmark simulation...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="card border-danger-border bg-danger-soft p-6 text-sm text-danger">
        <p>{error || 'Benchmark returned no data.'}</p>
        <button
          type="button"
          onClick={() => runSim(false)}
          className="mt-3 rounded-lg border border-hairline-strong bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-raised"
        >
          Retry
        </button>
      </div>
    );
  }

  const rm = data.response_metrics;
  const dm = data.distractor_metrics;
  const byStrat = Object.fromEntries(data.convergence_summary.map((r) => [r.strategy, r]));
  const eigQ = byStrat.active_eig?.avg_questions_to_convergence ?? 0;
  const randQ = byStrat.random?.avg_questions_to_convergence ?? 0;
  const pctSaved = randQ > 0 ? Math.round(((randQ - eigQ) / randQ) * 100) : 0;

  const qBarData = data.convergence_summary.map((row) => ({
    strategy: STRATEGY_META[row.strategy]?.short || row.strategy,
    key: row.strategy,
    questions: row.avg_questions_to_convergence,
  }));

  return (
    <div className="space-y-6">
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
            <h1 className="text-2xl font-medium tracking-tight text-white">
              Adaptive Selection vs. Random Quiz Benchmark
            </h1>
          </div>
          <p className="mt-1 text-sm text-ink-muted">
            Paired simulation over virtual learners measuring questions-to-convergence (SE ≤{' '}
            {byStrat.active_eig?.se_threshold ?? 0.6}), ability error, and held-out prediction accuracy.
          </p>
        </div>
        <button
          type="button"
          disabled={running}
          onClick={() => runSim(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-raised text-ink ring-1 ring-hairline-strong px-4 py-2.5 text-xs font-semibold  transition hover:bg-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 disabled:bg-raised disabled:text-ink-muted"
        >
          <RefreshIcon className={`h-4 w-4 ${running ? 'animate-spin' : ''}`} />
          <span>{running ? 'Simulating...' : 'Re-run Benchmark'}</span>
        </button>
      </div>

      {/* Headline Efficiency Callout */}
      <div className="card flex flex-wrap items-center justify-between gap-4 border-accent-border bg-accent-soft p-5">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-ink text-deepest">
            <SparkIcon className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-accent">
              Diagnostic Efficiency Gain
            </p>
            <p className="mt-0.5 text-base font-medium text-white sm:text-lg">
              Adaptive (Active EIG) converges in{' '}
              <span className="text-accent tabular-nums">{eigQ.toFixed(2)}</span> questions vs.{' '}
              <span className="tabular-nums">{randQ.toFixed(2)}</span> for Random Quiz
              {pctSaved > 0 ? ` — ${pctSaved}% fewer questions needed.` : '.'}
            </p>
          </div>
        </div>
        <div className="flex gap-5 text-right text-xs">
          <div>
            <p className="text-ink-muted">Response AUC</p>
            <p className="text-lg font-medium text-accent tabular-nums">{rm.roc_auc.toFixed(3)}</p>
          </div>
          <div>
            <p className="text-ink-muted">Distractor MRR</p>
            <p className="text-lg font-medium text-accent tabular-nums">{dm.mrr.toFixed(3)}</p>
          </div>
        </div>
      </div>

      {/* Holdout Accuracy KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Response ROC-AUC"
          value={rm.roc_auc.toFixed(4)}
          subtext={`${rm.n_test} held-out answers`}
          tone="emerald"
        />
        <StatCard
          label="Response Accuracy"
          value={`${(rm.accuracy * 100).toFixed(1)}%`}
          subtext={`Brier ${rm.brier_score.toFixed(3)} · Log-Loss ${rm.log_loss.toFixed(3)}`}
          tone="slate"
        />
        <StatCard
          label="Distractor Top-1"
          value={`${(dm.top1_accuracy * 100).toFixed(1)}%`}
          subtext={`vs ${(dm.random_baseline_top1 * 100).toFixed(1)}% random`}
          tone="amber"
        />
        <StatCard
          label="Distractor MRR"
          value={dm.mrr.toFixed(4)}
          subtext={`vs ${dm.random_baseline_mrr.toFixed(4)} random`}
          tone="emerald"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-semibold text-white">Questions Needed to Converge</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Average items required until ability SE ≤ {byStrat.active_eig?.se_threshold ?? 0.6}. Lower is better.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={qBarData} margin={{ left: -12, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(237,237,237,0.06)" vertical={false} />
                <XAxis dataKey="strategy" tick={{ fontSize: 11, fill: '#a1a1a6' }} />
                <YAxis tick={{ fontSize: 11, fill: '#85858b' }} />
                <Tooltip
                  formatter={(v) => [`${v} questions`, 'Avg. to converge']}
                  contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: 'rgba(237,237,237,0.14)', backgroundColor: '#19191b', color: '#ededed' }}
                />
                <Bar dataKey="questions" radius={[8, 8, 0, 0]}>
                  {qBarData.map((entry) => (
                    <Cell key={entry.key} fill={STRATEGY_META[entry.key]?.color || '#94a3b8'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5 lg:col-span-7">
          <h2 className="text-base font-semibold text-white">Ability Error (RMSE) Convergence</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Distance from each learner&apos;s true latent ability θ as questions progress.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.convergence_curves} margin={{ left: -12, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(237,237,237,0.06)" />
                <XAxis dataKey="step" tick={{ fontSize: 11, fill: '#85858b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#85858b' }} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: 'rgba(237,237,237,0.14)', backgroundColor: '#19191b', color: '#ededed' }} />
                <Legend wrapperStyle={{ fontSize: 12, color: '#a1a1a6' }} />
                {Object.entries(STRATEGY_META).map(([key, meta]) => (
                  <Line
                    key={key}
                    type="monotone"
                    dataKey={`${key}_rmse`}
                    name={meta.label}
                    stroke={meta.color}
                    strokeWidth={key === 'active_eig' ? 3 : 2}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Posterior Entropy Chart + Summary Table */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-semibold text-white">Uncertainty Reduction (Entropy)</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Posterior entropy in bits — Active EIG shrinks uncertainty fastest.
          </p>
          <div className="mt-4 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.convergence_curves} margin={{ left: -12, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(237,237,237,0.06)" />
                <XAxis dataKey="step" tick={{ fontSize: 11, fill: '#85858b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#85858b' }} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: 'rgba(237,237,237,0.14)', backgroundColor: '#19191b', color: '#ededed' }} />
                {Object.entries(STRATEGY_META).map(([key, meta]) => (
                  <Line
                    key={key}
                    type="monotone"
                    dataKey={`${key}_entropy`}
                    name={meta.short}
                    stroke={meta.color}
                    strokeWidth={key === 'active_eig' ? 2.8 : 1.8}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card overflow-hidden lg:col-span-7">
          <div className="border-b border-hairline px-5 py-4">
            <h2 className="text-base font-semibold text-white">Strategy Comparison Table</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-hairline text-left text-xs">
              <thead className="bg-deepest text-[11px] uppercase tracking-wide text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Strategy</th>
                  <th className="px-4 py-3 text-right">Avg Qs to Converge</th>
                  <th className="px-4 py-3 text-right">Final RMSE</th>
                  <th className="px-4 py-3 text-right">Final SE</th>
                  <th className="px-4 py-3 text-right">Final Entropy</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline bg-deepest">
                {data.convergence_summary.map((row) => (
                  <tr key={row.strategy} className={row.strategy === 'active_eig' ? 'bg-accent-soft' : ''}>
                    <td className="px-4 py-3 font-semibold text-white">
                      {STRATEGY_META[row.strategy]?.label || row.strategy}
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-accent tabular-nums">
                      {row.avg_questions_to_convergence.toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">{row.final_rmse.toFixed(4)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{row.final_se.toFixed(4)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{row.final_entropy.toFixed(3)} bits</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

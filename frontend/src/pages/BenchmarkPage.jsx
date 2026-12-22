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
import { RefreshIcon, SparkIcon } from '../components/Icons.jsx';

const STRATEGY_META = {
  active_eig: { label: 'Adaptive (Active EIG)', short: 'Active EIG', color: '#4f46e5' },
  uncertainty: { label: 'Uncertainty Sampling', short: 'Uncertainty', color: '#0d9488' },
  linear: { label: 'Linear Baseline', short: 'Linear', color: '#f59e0b' },
  random: { label: 'Random Quiz', short: 'Random', color: '#94a3b8' },
};

export default function BenchmarkPage() {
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
        n_sim_students: 36,
        horizon: 12,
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
      <div className="card p-10 text-center text-sm text-slate-500">
        Running Adaptive vs. Random benchmark simulation...
      </div>
    );
  }

  if (error || !data) {
    return <div className="card border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">{error}</div>;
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
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Adaptive Selection vs. Random Quiz Benchmark
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Paired simulation over virtual learners measuring questions-to-convergence (SE ≤{' '}
            {byStrat.active_eig?.se_threshold ?? 0.6}), ability error, and held-out prediction accuracy.
          </p>
        </div>
        <button
          type="button"
          disabled={running}
          onClick={() => runSim(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-slate-800 disabled:bg-slate-400"
        >
          <RefreshIcon className={`h-4 w-4 ${running ? 'animate-spin' : ''}`} />
          <span>{running ? 'Simulating...' : 'Re-run Benchmark'}</span>
        </button>
      </div>

      {/* Headline Efficiency Callout */}
      <div className="card flex flex-wrap items-center justify-between gap-4 border-brand-200 bg-gradient-to-r from-brand-50 to-teal-50 p-5">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white">
            <SparkIcon className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-brand-700">
              Diagnostic Efficiency Gain
            </p>
            <p className="mt-0.5 text-base font-bold text-slate-900 sm:text-lg">
              Adaptive (Active EIG) converges in{' '}
              <span className="text-brand-700 tabular-nums">{eigQ.toFixed(2)}</span> questions vs.{' '}
              <span className="tabular-nums">{randQ.toFixed(2)}</span> for Random Quiz
              {pctSaved > 0 ? ` — ${pctSaved}% fewer questions needed.` : '.'}
            </p>
          </div>
        </div>
        <div className="flex gap-4 text-right text-xs">
          <div>
            <p className="text-slate-500">Response AUC</p>
            <p className="text-lg font-bold text-slate-900 tabular-nums">{rm.roc_auc.toFixed(3)}</p>
          </div>
          <div>
            <p className="text-slate-500">Distractor MRR</p>
            <p className="text-lg font-bold text-slate-900 tabular-nums">{dm.mrr.toFixed(3)}</p>
          </div>
        </div>
      </div>

      {/* Holdout Accuracy KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Response ROC-AUC"
          value={rm.roc_auc.toFixed(4)}
          subtext={`${rm.n_test} held-out answers`}
          tone="indigo"
        />
        <StatCard
          label="Response Accuracy"
          value={`${(rm.accuracy * 100).toFixed(1)}%`}
          subtext={`Brier ${rm.brier_score.toFixed(3)} · Log-Loss ${rm.log_loss.toFixed(3)}`}
          tone="teal"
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
          tone="rose"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-semibold text-slate-900">Questions Needed to Converge</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Average items required until ability SE ≤ {byStrat.active_eig?.se_threshold ?? 0.6}. Lower is better.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={qBarData} margin={{ left: -12, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="strategy" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip
                  formatter={(v) => [`${v} questions`, 'Avg. to converge']}
                  contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: '#e2e8f0' }}
                />
                <Bar dataKey="questions" radius={[8, 8, 0, 0]}>
                  {qBarData.map((entry) => (
                    <Cell key={entry.key} fill={STRATEGY_META[entry.key]?.color || '#64748b'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5 lg:col-span-7">
          <h2 className="text-base font-semibold text-slate-900">Ability Error (RMSE) Convergence</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Distance from each learner&apos;s true latent ability θ as questions progress.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.convergence_curves} margin={{ left: -12, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="step" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: '#e2e8f0' }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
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
          <h2 className="text-base font-semibold text-slate-900">Uncertainty Reduction (Entropy)</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Posterior entropy in bits — Active EIG shrinks uncertainty fastest.
          </p>
          <div className="mt-4 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.convergence_curves} margin={{ left: -12, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="step" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 10, borderColor: '#e2e8f0' }} />
                {Object.entries(STRATEGY_META).map(([key, meta]) => (
                  <Line
                    key={key}
                    type="monotone"
                    dataKey={`${key}_entropy`}
                    name={meta.short}
                    stroke={meta.color}
                    strokeWidth={key === 'active_eig' ? 2.6 : 1.8}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card overflow-hidden lg:col-span-7">
          <div className="border-b border-slate-200 px-5 py-4">
            <h2 className="text-base font-semibold text-slate-900">Strategy Comparison Table</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3">Strategy</th>
                  <th className="px-4 py-3 text-right">Avg Qs to Converge</th>
                  <th className="px-4 py-3 text-right">Final RMSE</th>
                  <th className="px-4 py-3 text-right">Final SE</th>
                  <th className="px-4 py-3 text-right">Final Entropy</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {data.convergence_summary.map((row) => (
                  <tr key={row.strategy} className={row.strategy === 'active_eig' ? 'bg-brand-50/50' : ''}>
                    <td className="px-4 py-3 font-semibold text-slate-900">
                      {STRATEGY_META[row.strategy]?.label || row.strategy}
                    </td>
                    <td className="px-4 py-3 text-right font-bold text-brand-700 tabular-nums">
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

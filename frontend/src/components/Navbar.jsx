import React from 'react';
import { BrainIcon, ChartIcon, ClipboardIcon, LabIcon, SparkIcon } from './Icons.jsx';

const NAV_ITEMS = [
  { id: 'quiz', label: 'Adaptive Quiz', short: 'Quiz', icon: SparkIcon },
  { id: 'report', label: 'Pathway & Report', short: 'Report', icon: ClipboardIcon },
  { id: 'benchmark', label: 'Benchmark', short: 'Bench', icon: LabIcon },
  { id: 'dashboard', label: 'Misconception Hub', short: 'Hub', icon: ChartIcon },
];

export default function Navbar({
  activeTab,
  onSelectTab,
  hasReport,
  backendStatus,
  datasetSource,
  seededSessionId,
  onOpenSeededReport,
}) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-600 to-teal-500 text-white shadow-sm">
            <BrainIcon className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold tracking-tight text-slate-900">DiagnostiQ</span>
              <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-brand-700">
                PS-EDU-04
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Active EIG · BKT + 2PL IRT {datasetSource ? `· ${datasetSource}` : ''}
            </p>
          </div>
        </div>

        <nav className="flex items-center gap-1 rounded-xl bg-slate-100 p-1" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            const isDisabled = item.id === 'report' && !hasReport && !seededSessionId;
            return (
              <button
                key={item.id}
                type="button"
                disabled={isDisabled}
                onClick={() => onSelectTab(item.id)}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition sm:text-sm ${
                  isActive
                    ? 'bg-white text-brand-700 shadow-sm'
                    : isDisabled
                      ? 'cursor-not-allowed text-slate-400'
                      : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Icon className="h-4 w-4" />
                <span className="hidden md:inline">{item.label}</span>
                <span className="md:hidden">{item.short}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5">
          {seededSessionId && activeTab !== 'report' ? (
            <button
              type="button"
              onClick={onOpenSeededReport}
              className="hidden rounded-lg border border-brand-200 bg-brand-50 px-2.5 py-1 text-[11px] font-semibold text-brand-700 transition hover:bg-brand-100 sm:inline-flex"
            >
              Demo Report
            </button>
          ) : null}
          <div className="hidden items-center gap-1.5 text-xs font-medium text-slate-500 lg:flex">
            <span
              className={`h-2 w-2 rounded-full ${
                backendStatus === 'ok'
                  ? 'bg-emerald-500'
                  : backendStatus === 'offline'
                    ? 'bg-rose-500'
                    : 'bg-amber-400'
              }`}
            />
            <span>{backendStatus === 'ok' ? 'Engine Online' : backendStatus === 'offline' ? 'Offline' : 'Connecting'}</span>
          </div>
        </div>
      </div>
    </header>
  );
}

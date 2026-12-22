import React from 'react';
import { ArrowLeftIcon, BrainIcon, ChartIcon, ClipboardIcon, LabIcon, SparkIcon } from './Icons.jsx';

const BASE_NAV_ITEMS = [
  { id: 'quiz', label: 'Adaptive Quiz', short: 'Quiz', icon: SparkIcon },
  { id: 'report', label: 'Pathway', short: 'Report', icon: ClipboardIcon },
  { id: 'benchmark', label: 'Benchmark', short: 'Bench', icon: LabIcon },
  { id: 'dashboard', label: 'Misconceptions', short: 'Hub', icon: ChartIcon },
];

export default function Navbar({
  activeTab,
  onSelectTab,
  canGoBack,
  onGoBack,
  currentUser,
  onLogout,
  hasReport,
  backendStatus,
  datasetSource,
  seededSessionId,
  onOpenSeededReport,
}) {
  const isAdmin = currentUser?.role === 'admin';
  const navItems = isAdmin
    ? [{ id: 'admin', label: 'Admin', short: 'Admin', icon: ChartIcon }, ...BASE_NAV_ITEMS]
    : BASE_NAV_ITEMS;

  return (
    <header className="sticky top-0 z-30 border-b border-hairline bg-deepest/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between gap-4 px-6">
        <div className="flex items-center gap-3">
          {canGoBack ? (
            <button
              type="button"
              onClick={onGoBack}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-hairline bg-raised px-2.5 text-xs font-medium text-ink-secondary transition-colors duration-150 ease-ui hover:border-hairline-strong hover:text-ink"
              title="Go back"
            >
              <ArrowLeftIcon className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Back</span>
            </button>
          ) : null}
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-hairline-strong bg-raised text-ink">
            <BrainIcon className="h-4 w-4" />
          </div>
          <div className="leading-tight">
            <div className="flex items-center gap-2">
              <span className="text-[15px] font-medium text-ink">DiagnostiQ</span>
              {datasetSource ? (
                <span className="hidden font-mono text-[11px] text-ink-muted sm:inline">
                  {datasetSource}
                </span>
              ) : null}
            </div>
          </div>
        </div>

        <nav className="flex items-center gap-1" aria-label="Primary navigation">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            const isDisabled = item.id === 'report' && !hasReport && !seededSessionId;
            return (
              <button
                key={item.id}
                type="button"
                disabled={isDisabled}
                onClick={() => onSelectTab(item.id)}
                className={`flex h-9 items-center gap-2 rounded-lg px-3 text-sm font-medium transition-colors duration-150 ease-ui focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                  isActive
                    ? 'bg-raised text-ink ring-1 ring-inset ring-hairline-strong'
                    : isDisabled
                      ? 'cursor-not-allowed text-ink-muted/50'
                      : 'text-ink-secondary hover:bg-surface hover:text-ink'
                }`}
              >
                <Icon className={`h-4 w-4 ${isActive ? 'text-accent' : 'text-ink-muted'}`} />
                <span className="hidden md:inline">{item.label}</span>
                <span className="md:hidden">{item.short}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-3">
          {seededSessionId && activeTab !== 'report' && !isAdmin ? (
            <button
              type="button"
              onClick={onOpenSeededReport}
              className="hidden h-8 items-center rounded-lg border border-hairline bg-surface px-3 text-xs font-medium text-ink-secondary transition-colors duration-150 ease-ui hover:border-hairline-strong hover:text-ink sm:inline-flex"
            >
              Demo report
            </button>
          ) : null}

          <div className="hidden items-center gap-1.5 font-mono text-xs text-ink-muted lg:flex">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                backendStatus === 'ok'
                  ? 'bg-accent'
                  : backendStatus === 'offline'
                    ? 'bg-danger'
                    : 'bg-warn'
              }`}
            />
            <span>{backendStatus === 'ok' ? 'Online' : backendStatus === 'offline' ? 'Offline' : 'Connecting'}</span>
          </div>

          {currentUser ? (
            <div className="flex items-center gap-2 border-l border-hairline pl-3">
              <div className="hidden text-right leading-tight sm:block">
                <p className="max-w-[120px] truncate text-xs font-medium text-ink">{currentUser.username}</p>
                <p className="font-mono text-[11px] text-ink-muted">{currentUser.role}</p>
              </div>
              <button
                type="button"
                onClick={onLogout}
                className="h-8 rounded-lg border border-hairline bg-surface px-2.5 text-xs font-medium text-ink-secondary transition-colors duration-150 ease-ui hover:border-hairline-strong hover:text-ink"
              >
                Log out
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  );
}

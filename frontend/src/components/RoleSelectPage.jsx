import React from 'react';
import { ArrowRightIcon, BrainIcon, ChartIcon, SparkIcon } from './Icons.jsx';

export default function RoleSelectPage({ onSelectRole }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-6 py-12 text-ink-secondary">
      <div className="w-full max-w-2xl">
        <div className="mb-10">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-hairline-strong bg-raised text-ink">
              <BrainIcon className="h-4 w-4" />
            </div>
            <span className="text-base font-medium text-ink">DiagnostiQ</span>
            <span className="font-mono text-xs text-ink-muted">PS-EDU-04</span>
          </div>
          <h1 className="mt-8 text-3xl font-medium tracking-[-0.02em] text-ink sm:text-4xl">
            Adaptive diagnostic assessment
          </h1>
          <p className="mt-3 max-w-lg text-sm leading-relaxed text-ink-secondary">
            Select whether you are signing in as a learner taking diagnostics or as an administrator reviewing cohort mastery
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => onSelectRole('user')}
            className="card group flex flex-col justify-between p-6 text-left transition-colors duration-150 ease-ui hover:border-hairline-strong hover:bg-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <div>
              <div className="flex items-center justify-between">
                <SparkIcon className="h-4 w-4 text-ink-secondary" />
                <span className="font-mono text-xs text-ink-muted">Learner</span>
              </div>
              <h2 className="mt-5 text-lg font-medium text-ink">User login</h2>
              <p className="mt-2 text-sm leading-relaxed text-ink-secondary">
                Take adaptive quizzes, monitor concept mastery, and follow your study pathway
              </p>
            </div>
            <div className="mt-6 inline-flex items-center gap-2 text-sm font-medium text-accent">
              <span>Continue as learner</span>
              <ArrowRightIcon className="h-4 w-4 transition-transform duration-150 ease-ui group-hover:translate-x-0.5" />
            </div>
          </button>

          <button
            type="button"
            onClick={() => onSelectRole('admin')}
            className="card group flex flex-col justify-between p-6 text-left transition-colors duration-150 ease-ui hover:border-hairline-strong hover:bg-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <div>
              <div className="flex items-center justify-between">
                <ChartIcon className="h-4 w-4 text-ink-secondary" />
                <span className="font-mono text-xs text-ink-muted">Admin</span>
              </div>
              <h2 className="mt-5 text-lg font-medium text-ink">Admin login</h2>
              <p className="mt-2 text-sm leading-relaxed text-ink-secondary">
                Inspect learner progress, accuracy by track, misconceptions, and hardest items
              </p>
            </div>
            <div className="mt-6 inline-flex items-center gap-2 text-sm font-medium text-ink">
              <span>Continue as admin</span>
              <ArrowRightIcon className="h-4 w-4 transition-transform duration-150 ease-ui group-hover:translate-x-0.5" />
            </div>
          </button>
        </div>

        <p className="mt-8 font-mono text-xs text-ink-muted">
          BKT + 2PL IRT · Active EIG selection
        </p>
      </div>
    </div>
  );
}

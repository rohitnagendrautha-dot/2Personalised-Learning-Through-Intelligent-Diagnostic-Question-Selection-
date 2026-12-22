import React from 'react';

export default function StatCard({ label, value, subtext }) {
  return (
    <div className="card p-5">
      <p className="text-xs font-normal text-ink-muted">{label}</p>
      <p className="mt-2 text-3xl font-medium tracking-[-0.02em] text-ink tabular-nums">
        {value}
      </p>
      {subtext ? <p className="mt-1.5 text-xs text-ink-secondary">{subtext}</p> : null}
    </div>
  );
}

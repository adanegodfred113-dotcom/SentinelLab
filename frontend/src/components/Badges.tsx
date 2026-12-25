import React from 'react';
import type { AlertStatus, DataSource, Severity } from '../types/api';

export const SourceBadge: React.FC<{ source: DataSource }> = ({ source }) => {
  const styles: Record<DataSource, string> = {
    LIVE: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    SIMULATED: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/35',
    TEST: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${styles[source]}`}
      title={`Data source: ${source}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          source === 'LIVE' ? 'bg-emerald-400' : source === 'SIMULATED' ? 'bg-cyan-400' : 'bg-amber-400'
        }`}
      />
      {source}
    </span>
  );
};

export const SeverityBadge: React.FC<{ severity: Severity | string }> = ({ severity }) => {
  const s = severity.toUpperCase();
  const map: Record<string, string> = {
    CRITICAL: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
    HIGH: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
    MEDIUM: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
    LOW: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
    INFO: 'bg-slate-500/20 text-slate-300 border-slate-500/35',
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        map[s] || map.INFO
      }`}
    >
      {s}
    </span>
  );
};

export const StatusBadge: React.FC<{ status: AlertStatus | string }> = ({ status }) => {
  const s = status.toUpperCase();
  const map: Record<string, string> = {
    OPEN: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    ACKNOWLEDGED: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    RESOLVED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    ONLINE: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    ACTIVE: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
    RUNNING: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    PAUSED: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    STOPPED: 'bg-slate-500/20 text-slate-300 border-slate-500/30',
    COMPLETED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    ALERT: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
    IDLE: 'bg-slate-500/20 text-slate-300 border-slate-500/30',
    CANCELLED: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    FAILED: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        map[s] || 'bg-slate-500/15 text-slate-300 border-slate-500/30'
      }`}
    >
      {s}
    </span>
  );
};

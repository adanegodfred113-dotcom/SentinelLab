import React, { useEffect, useState } from 'react';
import { ShieldAlert } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { SeverityBadge, SourceBadge, StatusBadge } from '../components/Badges';
import { EmptyState } from '../components/StatCard';
import { apiFetch, formatTime } from '../lib/api';
import type { SecurityEvent } from '../types/api';

interface ThreatData {
  categories: { category: string; LIVE: number; SIMULATED: number; TEST: number; total: number }[];
  top_rules: { rule_code: string; count: number }[];
  high_priority_events: SecurityEvent[];
}

export const ThreatAnalysisPage: React.FC = () => {
  const [data, setData] = useState<ThreatData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<ThreatData>('/api/security/threat-analysis')
      .then(setData)
      .catch((err) => setError(err.message));
  }, []);

  if (error) {
    return <div className="sl-card p-4 text-xs text-rose-300">{error}</div>;
  }
  if (!data) {
    return <div className="sl-card p-8 text-center text-xs text-slate-400">Analyzing threat telemetry...</div>;
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-slate-100">Threat Analysis</h2>
        <p className="text-xs text-slate-400">
          Rule-trigger breakdown, uncertainty-aware evidence review, and high-priority alert correlation.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="sl-card p-4">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">Events by Category & Source</h3>
          {data.categories.length === 0 ? (
            <EmptyState
              icon={ShieldAlert}
              title="No categorized events yet"
              description="Run a safe scenario or live socket inspection to populate threat analysis."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.categories} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1d2a45" />
                  <XAxis type="number" stroke="#8b9bb8" fontSize={11} allowDecimals={false} />
                  <YAxis type="category" dataKey="category" stroke="#8b9bb8" fontSize={10} width={115} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      border: '1px solid #1d2a45',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Bar dataKey="LIVE" stackId="a" fill="#10b981" />
                  <Bar dataKey="SIMULATED" stackId="a" fill="#22d3ee" />
                  <Bar dataKey="TEST" stackId="a" fill="#f59e0b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="sl-card p-4">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">Top Triggered Detection Rules</h3>
          {data.top_rules.length === 0 ? (
            <EmptyState
              icon={ShieldAlert}
              title="No rule triggers recorded"
              description="Detection rule frequency counts will appear here automatically."
            />
          ) : (
            <div className="space-y-2.5">
              {data.top_rules.map((r) => {
                const max = Math.max(...data.top_rules.map((x) => x.count), 1);
                const width = Math.round((r.count / max) * 100);
                return (
                  <div key={r.rule_code} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono text-slate-200">{r.rule_code}</span>
                      <span className="tabular-nums font-semibold text-cyan-300">{r.count}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                      <div className="h-full rounded-full bg-cyan-400" style={{ width: `${width}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <div className="sl-card p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-100">High & Critical Priority Queue</h3>
        {data.high_priority_events.length === 0 ? (
          <EmptyState
            icon={ShieldAlert}
            title="No high-priority alerts"
            description="No HIGH or CRITICAL alerts are currently stored in the database."
          />
        ) : (
          <div className="space-y-3">
            {data.high_priority_events.map((ev) => (
              <div key={ev.id} className="sl-panel p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge severity={ev.severity} />
                    <SourceBadge source={ev.source} />
                    <span className="font-semibold text-slate-100">{ev.title}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={ev.status} />
                    <span className="text-slate-400">{formatTime(ev.timestamp)}</span>
                  </div>
                </div>
                <p className="mt-1.5 text-slate-300">{ev.description}</p>
                <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-2">
                  <div className="rounded border border-amber-500/25 bg-amber-500/5 px-2.5 py-1.5 text-[11px] text-amber-200/90">
                    <strong>Uncertainty:</strong> {ev.uncertainty_note}
                  </div>
                  <div className="rounded border border-emerald-500/25 bg-emerald-500/5 px-2.5 py-1.5 text-[11px] text-emerald-200/90">
                    <strong>Recommended Action:</strong> {ev.recommended_action}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

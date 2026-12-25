import React, { useCallback, useEffect, useState } from 'react';
import { FlaskConical, Play, RotateCcw, ShieldCheck } from 'lucide-react';
import { SeverityBadge, SourceBadge, StatusBadge } from '../components/Badges';
import { apiFetch } from '../lib/api';
import type { DetectionRule, ScenarioItem, SecurityEvent } from '../types/api';

interface SecurityOverview {
  open_total: number;
  acknowledged_total: number;
  resolved_total: number;
  live_open: number;
  simulated_open: number;
  rules_enabled: number;
  rules_total: number;
  hygiene_index: number;
  rules: DetectionRule[];
}

export const SecurityCenterPage: React.FC = () => {
  const [overview, setOverview] = useState<SecurityOverview | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioItem[]>([]);
  const [runningCode, setRunningCode] = useState<string | null>(null);
  const [lastOutcome, setLastOutcome] = useState<{ name: string; alerts: SecurityEvent[]; notes: string[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [ov, sc] = await Promise.all([
        apiFetch<SecurityOverview>('/api/security/overview'),
        apiFetch<ScenarioItem[]>('/api/scenarios'),
      ]);
      setOverview(ov);
      setScenarios(sc);
    } catch (err: any) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const runScenario = async (code: string, name: string) => {
    setRunningCode(code);
    setError(null);
    try {
      const res = await apiFetch<{ alerts: SecurityEvent[]; session: { summary: { notes?: string[] } } }>(
        `/api/scenarios/${code}/run`,
        { method: 'POST' }
      );
      setLastOutcome({
        name,
        alerts: res.alerts,
        notes: res.session.summary?.notes || [],
      });
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setRunningCode(null);
    }
  };

  const resetScenario = async (code: string) => {
    await apiFetch(`/api/scenarios/${code}/reset`, { method: 'POST' });
    await loadAll();
  };

  const toggleRule = async (rule: DetectionRule) => {
    await apiFetch(`/api/security/rules/${rule.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: !rule.enabled }),
    });
    await loadAll();
  };

  const updateRuleThreshold = async (rule: DetectionRule, val: number) => {
    if (Number.isNaN(val) || val < 0) return;
    await apiFetch(`/api/security/rules/${rule.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ threshold_value: val }),
    });
    await loadAll();
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-slate-100">Security Center & Scenario Lab</h2>
        <p className="text-xs text-slate-400">
          Manage rule-based detection thresholds and execute safe, isolated training scenarios using purely synthetic events.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>
      )}

      {/* Summary Bar */}
      {overview && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <div className="sl-card p-4">
            <div className="text-[11px] uppercase tracking-wider text-slate-400">Hygiene Index</div>
            <div className="tabular-nums mt-1 text-2xl font-semibold text-cyan-300">{overview.hygiene_index}/100</div>
            <div className="text-[11px] text-slate-400">Rule-based open alert deduction</div>
          </div>
          <div className="sl-card p-4">
            <div className="text-[11px] uppercase tracking-wider text-slate-400">Open Alerts</div>
            <div className="tabular-nums mt-1 text-2xl font-semibold text-rose-300">{overview.open_total}</div>
            <div className="text-[11px] text-slate-400">
              {overview.live_open} live · {overview.simulated_open} simulated
            </div>
          </div>
          <div className="sl-card p-4">
            <div className="text-[11px] uppercase tracking-wider text-slate-400">Acknowledged / Resolved</div>
            <div className="tabular-nums mt-1 text-2xl font-semibold text-emerald-300">
              {overview.acknowledged_total} / {overview.resolved_total}
            </div>
            <div className="text-[11px] text-slate-400">Alert lifecycle progress</div>
          </div>
          <div className="sl-card p-4">
            <div className="text-[11px] uppercase tracking-wider text-slate-400">Active Rules</div>
            <div className="tabular-nums mt-1 text-2xl font-semibold text-slate-100">
              {overview.rules_enabled} / {overview.rules_total}
            </div>
            <div className="text-[11px] text-slate-400">Defensive detection engine</div>
          </div>
        </div>
      )}

      {lastOutcome && (
        <div className="sl-card border-cyan-500/40 bg-cyan-500/5 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold text-cyan-200">
              <ShieldCheck className="h-4 w-4" /> Scenario Completed: {lastOutcome.name}
            </div>
            <SourceBadge source="SIMULATED" />
          </div>
          <div className="mt-2 space-y-1 text-slate-300">
            {lastOutcome.notes.map((n, i) => <div key={i}>• {n}</div>)}
            <div className="text-emerald-300">
              Detection alerts generated: {lastOutcome.alerts.length} (persisted to Event Logs)
            </div>
          </div>
        </div>
      )}

      {/* Safe Training Scenarios */}
      <div className="space-y-3">
        <div className="flex items-center gap-2">
          <FlaskConical className="h-4 w-4 text-cyan-400" />
          <h3 className="text-sm font-semibold text-slate-100">Isolated Security Training Scenarios</h3>
          <SourceBadge source="SIMULATED" />
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {scenarios.map((sc) => (
            <div key={sc.id} className="sl-card flex flex-col justify-between p-4">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h4 className="text-sm font-semibold text-slate-100">{sc.name}</h4>
                  <SeverityBadge severity={sc.severity} />
                </div>
                <div className="mt-1 text-[10px] font-medium uppercase tracking-wider text-slate-400">
                  {sc.category}
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-300">{sc.description}</p>
                {sc.latest_session && (
                  <div className="sl-panel mt-3 flex items-center justify-between px-2.5 py-2 text-[11px]">
                    <StatusBadge status={sc.latest_session.status} />
                    <span className="tabular-nums text-slate-400">
                      {sc.latest_session.events_generated} ev · {sc.latest_session.alerts_triggered} alert(s)
                    </span>
                  </div>
                )}
              </div>
              <div className="mt-4 flex items-center gap-2 border-t border-[var(--sl-border)] pt-3">
                <button
                  type="button"
                  disabled={runningCode !== null}
                  onClick={() => void runScenario(sc.code, sc.name)}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  {runningCode === sc.code ? 'Running...' : 'Run Scenario'}
                </button>
                <button
                  type="button"
                  onClick={() => void resetScenario(sc.code)}
                  title="Reset scenario state"
                  className="inline-flex items-center justify-center rounded-lg border border-slate-600 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Detection Rules Table */}
      <div className="sl-card p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-100">Configurable Detection Rules</h3>
        <div className="sl-table-wrapper" role="region" aria-label="Detection rules" tabIndex={0}>
          <table className="text-left text-xs">
            <thead>
              <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Rule</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Severity</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Threshold</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Window (s)</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2.5 text-right">Enabled</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--sl-border)]">
              {(overview?.rules || []).map((rule) => (
                <tr key={rule.id} className="hover:bg-slate-800/40">
                  <td className="px-3 py-2.5">
                    <div className="font-medium text-slate-200">{rule.name}</div>
                    <div className="font-mono text-[10px] text-slate-400">{rule.code}</div>
                  </td>
                  <td className="px-3 py-2.5"><SeverityBadge severity={rule.severity} /></td>
                  <td className="px-3 py-2.5">
                    <input
                      type="number"
                      min={0}
                      step={1}
                      defaultValue={rule.threshold_value}
                      onBlur={(e) => void updateRuleThreshold(rule, Number(e.target.value))}
                      aria-label={`Threshold for ${rule.code}`}
                      className="sl-input w-20 py-1 font-mono text-xs"
                    />
                  </td>
                  <td className="tabular-nums px-3 py-2.5 font-mono text-slate-300">{rule.window_seconds}s</td>
                  <td className="px-3 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => void toggleRule(rule)}
                      className={`rounded-full px-3 py-1 text-[10px] font-semibold uppercase tracking-wider ${
                        rule.enabled
                          ? 'bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30'
                          : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
                      }`}
                    >
                      {rule.enabled ? 'ON' : 'OFF'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

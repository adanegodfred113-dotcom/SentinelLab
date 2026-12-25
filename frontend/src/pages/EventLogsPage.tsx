import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Eye, RefreshCw, ScrollText, Search } from 'lucide-react';
import { SeverityBadge, SourceBadge, StatusBadge } from '../components/Badges';
import { Modal } from '../components/Modal';
import { EmptyState } from '../components/StatCard';
import { apiFetch, formatTime } from '../lib/api';
import type { AlertStatus, SecurityEvent } from '../types/api';

export const EventLogsPage: React.FC = () => {
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [severity, setSeverity] = useState('');
  const [source, setSource] = useState('');
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<SecurityEvent | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadEvents = useCallback(async () => {
    try {
      const params = new URLSearchParams({ limit: '150' });
      if (severity) params.set('severity', severity);
      if (source) params.set('source', source);
      if (status) params.set('status', status);
      if (search.trim()) params.set('search', search.trim());
      const res = await apiFetch<{ total: number; items: SecurityEvent[] }>(`/api/events?${params}`);
      setEvents(res.items);
      setTotal(res.total);
      setError(null);
    } catch (err: any) {
      setError(err.message);
    }
  }, [severity, source, status, search]);

  useEffect(() => {
    void loadEvents();
  }, [loadEvents]);

  const changeStatus = async (ev: SecurityEvent, next: AlertStatus) => {
    const updated = await apiFetch<SecurityEvent>(`/api/events/${ev.id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status: next }),
    });
    if (selected?.id === ev.id) setSelected(updated);
    await loadEvents();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Event Logs & Alert Management</h2>
          <p className="text-xs text-slate-400">
            Search, filter, inspect evidence, acknowledge, and resolve security events ({total} matching).
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadEvents()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--sl-border)] bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {/* Filters */}
      <div className="sl-card grid grid-cols-1 gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search code, title, rule..."
            aria-label="Search events"
            className="sl-input w-full pl-8"
          />
        </div>
        <select value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Filter by severity" className="sl-input">
          <option value="">All Severities</option>
          {['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'INFO'].map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Filter by source" className="sl-input">
          <option value="">All Sources</option>
          <option value="LIVE">LIVE</option>
          <option value="SIMULATED">SIMULATED</option>
          <option value="TEST">TEST</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status" className="sl-input">
          <option value="">All Statuses</option>
          <option value="OPEN">OPEN</option>
          <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
          <option value="RESOLVED">RESOLVED</option>
        </select>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>
      )}

      <div className="sl-card p-4">
        {events.length === 0 ? (
          <EmptyState
            icon={ScrollText}
            title="No matching security events"
            description="Adjust your filters or run a scenario / diagnostic check to generate recorded events."
          />
        ) : (
          <div className="sl-table-wrapper" role="region" aria-label="Security event logs" tabIndex={0}>
            <table className="text-left text-xs">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Code</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Severity</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Source</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Title</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Status</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Time</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--sl-border)]">
                {events.map((ev) => (
                  <tr key={ev.id} className="hover:bg-slate-800/40">
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-300">{ev.event_code}</td>
                    <td className="whitespace-nowrap px-3 py-2"><SeverityBadge severity={ev.severity} /></td>
                    <td className="whitespace-nowrap px-3 py-2"><SourceBadge source={ev.source} /></td>
                    <td className="max-w-xs truncate px-3 py-2 text-slate-200">{ev.title}</td>
                    <td className="whitespace-nowrap px-3 py-2"><StatusBadge status={ev.status} /></td>
                    <td className="whitespace-nowrap px-3 py-2 text-slate-400">{formatTime(ev.timestamp)}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => setSelected(ev)}
                          title="Inspect evidence"
                          className="rounded p-1 text-slate-300 hover:bg-slate-700"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </button>
                        {ev.status === 'OPEN' && (
                          <button
                            type="button"
                            onClick={() => void changeStatus(ev, 'ACKNOWLEDGED')}
                            className="rounded bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-300 hover:bg-amber-500/25"
                          >
                            Ack
                          </button>
                        )}
                        {ev.status !== 'RESOLVED' && (
                          <button
                            type="button"
                            onClick={() => void changeStatus(ev, 'RESOLVED')}
                            className="inline-flex items-center gap-0.5 rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 hover:bg-emerald-500/25"
                          >
                            <CheckCircle2 className="h-3 w-3" /> Resolve
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Evidence Detail Modal */}
      <Modal
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? `Event ${selected.event_code}` : 'Event Details'}
      >
        {selected && (
          <div className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <SeverityBadge severity={selected.severity} />
              <SourceBadge source={selected.source} />
              <StatusBadge status={selected.status} />
              <span className="font-mono text-slate-400">{selected.detection_rule_code ?? 'Manual'}</span>
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-100">{selected.title}</h4>
              <p className="mt-1 text-slate-300">{selected.description}</p>
            </div>
            <div className="sl-panel p-3">
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">Evidence</div>
              <pre className="overflow-x-auto font-mono text-[11px] text-cyan-200">
                {JSON.stringify(selected.evidence, null, 2)}
              </pre>
            </div>
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-amber-200">
              <div className="text-[10px] font-semibold uppercase tracking-wider">Uncertainty & Context</div>
              <p className="mt-0.5">{selected.uncertainty_note}</p>
            </div>
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-emerald-200">
              <div className="text-[10px] font-semibold uppercase tracking-wider">Recommended Defensive Action</div>
              <p className="mt-0.5">{selected.recommended_action}</p>
            </div>
            <div className="flex flex-wrap justify-end gap-2 pt-2">
              {selected.status !== 'ACKNOWLEDGED' && selected.status !== 'RESOLVED' && (
                <button
                  type="button"
                  onClick={() => void changeStatus(selected, 'ACKNOWLEDGED')}
                  className="rounded-lg bg-amber-500/20 px-3 py-1.5 font-semibold text-amber-300 hover:bg-amber-500/30"
                >
                  Acknowledge
                </button>
              )}
              {selected.status !== 'RESOLVED' && (
                <button
                  type="button"
                  onClick={() => void changeStatus(selected, 'RESOLVED')}
                  className="rounded-lg bg-emerald-500/20 px-3 py-1.5 font-semibold text-emerald-300 hover:bg-emerald-500/30"
                >
                  Mark Resolved
                </button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};

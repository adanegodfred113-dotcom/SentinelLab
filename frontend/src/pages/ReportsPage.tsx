import React, { useCallback, useEffect, useState } from 'react';
import { Download, FileText, Trash2 } from 'lucide-react';
import { EmptyState } from '../components/StatCard';
import { apiFetch, downloadWithAuth, formatBytes, formatTime } from '../lib/api';
import type { ReportRecord } from '../types/api';

export const ReportsPage: React.FC = () => {
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [title, setTitle] = useState('SentinelLab Security & Telemetry Report');
  const [format, setFormat] = useState<'PDF' | 'CSV' | 'JSON'>('PDF');
  const [periodHours, setPeriodHours] = useState(24);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    try {
      const rows = await apiFetch<ReportRecord[]>('/api/reports');
      setReports(rows);
    } catch (err: any) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const generate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiFetch('/api/reports', {
        method: 'POST',
        body: JSON.stringify({ title: title.trim(), format, period_hours: periodHours }),
      });
      await loadReports();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: string) => {
    await apiFetch(`/api/reports/${id}`, { method: 'DELETE' });
    await loadReports();
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-slate-100">Reports</h2>
        <p className="text-xs text-slate-400">
          Generate real downloadable PDF, CSV, and JSON reports directly from persisted SentinelLab records.
        </p>
      </div>

      <form onSubmit={generate} className="sl-card grid grid-cols-1 gap-4 p-4 md:grid-cols-4">
        <label className="block space-y-1 md:col-span-2">
          <span className="text-xs font-medium text-slate-300">Report Title</span>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="sl-input w-full"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-xs font-medium text-slate-300">Format</span>
          <select value={format} onChange={(e) => setFormat(e.target.value as any)} className="sl-input w-full">
            <option value="PDF">PDF Report</option>
            <option value="CSV">CSV Events Export</option>
            <option value="JSON">JSON Full Snapshot</option>
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-xs font-medium text-slate-300">Period</span>
          <select value={periodHours} onChange={(e) => setPeriodHours(Number(e.target.value))} className="sl-input w-full">
            <option value={6}>Last 6 hours</option>
            <option value={24}>Last 24 hours</option>
            <option value={168}>Last 7 days</option>
            <option value={720}>Last 30 days</option>
          </select>
        </label>
        <div className="flex items-center justify-end md:col-span-4">
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <FileText className="h-3.5 w-3.5" /> {busy ? 'Generating...' : `Generate ${format} Report`}
          </button>
        </div>
      </form>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>
      )}

      <div className="sl-card p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-100">Generated Reports ({reports.length})</h3>
        {reports.length === 0 ? (
          <EmptyState
            icon={FileText}
            title="No reports generated yet"
            description="Choose a format (PDF, CSV, or JSON) above to compile a report from live and simulated database records."
          />
        ) : (
          <div className="sl-table-wrapper" role="region" aria-label="Generated reports" tabIndex={0}>
            <table className="text-left text-xs">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Title</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Format</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Contents</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Size</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Created</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--sl-border)]">
                {reports.map((rep) => (
                  <tr key={rep.id} className="hover:bg-slate-800/40">
                    <td className="max-w-xs truncate px-3 py-2.5 font-medium text-slate-200">{rep.title}</td>
                    <td className="px-3 py-2.5 font-mono text-cyan-300">{rep.format}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-slate-400">
                      {rep.summary.device_count ?? 0} dev · {rep.summary.event_count ?? 0} ev
                    </td>
                    <td className="tabular-nums px-3 py-2.5 font-mono text-slate-300">{formatBytes(rep.size_bytes)}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-slate-400">{formatTime(rep.created_at)}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            void downloadWithAuth(
                              `/api/reports/${rep.id}/download`,
                              `sentinellab-report.${rep.format.toLowerCase()}`
                            )
                          }
                          className="inline-flex items-center gap-1 rounded bg-cyan-500/20 px-2.5 py-1 text-[11px] font-semibold text-cyan-300 hover:bg-cyan-500/30"
                        >
                          <Download className="h-3 w-3" /> Download
                        </button>
                        <button
                          type="button"
                          onClick={() => void remove(rep.id)}
                          aria-label={`Delete ${rep.title}`}
                          className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

import React, { useCallback, useEffect, useState } from 'react';
import { Radar, ShieldAlert, Square, Trash2 } from 'lucide-react';
import { SourceBadge, StatusBadge } from '../components/Badges';
import { EmptyState } from '../components/StatCard';
import { apiFetch, formatTime } from '../lib/api';
import type { DeviceRecord, NetworkInfoResponse } from '../types/api';

interface ScanStatus {
  status: string;
  subnet: string | null;
  progress: number;
  total_hosts: number;
  discovered_count: number;
  last_error: string | null;
}

export const DeviceDiscoveryPage: React.FC = () => {
  const [devices, setDevices] = useState<DeviceRecord[]>([]);
  const [subnet, setSubnet] = useState('');
  const [maxHosts, setMaxHosts] = useState(32);
  const [authorized, setAuthorized] = useState(false);
  const [scanStatus, setScanStatus] = useState<ScanStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [devs, st] = await Promise.all([
        apiFetch<DeviceRecord[]>('/api/devices?is_virtual=false'),
        apiFetch<ScanStatus>('/api/network/discovery/status'),
      ]);
      setDevices(devs);
      setScanStatus(st);
    } catch (err: any) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    void loadData();
    apiFetch<NetworkInfoResponse>('/api/network/info')
      .then((info) => {
        if (info.suggested_subnet) setSubnet(info.suggested_subnet);
      })
      .catch(() => undefined);
  }, [loadData]);

  useEffect(() => {
    if (scanStatus?.status !== 'RUNNING') return;
    const timer = window.setInterval(() => {
      void loadData();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [scanStatus?.status, loadData]);

  const startScan = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiFetch<{ message: string }>('/api/network/discovery/scan', {
        method: 'POST',
        body: JSON.stringify({
          subnet: subnet.trim(),
          authorized,
          max_hosts: maxHosts,
        }),
      });
      setNotice(res.message);
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const cancelScan = async () => {
    await apiFetch('/api/network/discovery/cancel', { method: 'POST' });
    await loadData();
  };

  const removeDevice = async (id: string) => {
    await apiFetch(`/api/devices/${id}`, { method: 'DELETE' });
    await loadData();
  };

  const pct =
    scanStatus && scanStatus.total_hosts > 0
      ? Math.min(100, Math.round((scanStatus.progress / scanStatus.total_hosts) * 100))
      : 0;

  return (
    <div className="space-y-5">
      <div>
        <div className="flex items-center gap-2">
          <h2 className="text-lg font-semibold text-slate-100">Authorized Device Discovery</h2>
          <SourceBadge source="LIVE" />
        </div>
        <p className="text-xs text-slate-400">
          Conservative local RFC1918 subnet discovery with explicit authorization guard and cancellation. Public IP ranges are blocked.
        </p>
      </div>

      <form onSubmit={startScan} className="sl-card space-y-4 p-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-300">Private Local Subnet (CIDR)</span>
            <input
              type="text"
              required
              value={subnet}
              onChange={(e) => setSubnet(e.target.value)}
              placeholder="e.g. 192.168.1.0/24"
              className="sl-input w-full font-mono"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-300">Max Hosts to Probe</span>
            <input
              type="number"
              min={1}
              max={254}
              value={maxHosts}
              onChange={(e) => setMaxHosts(Number(e.target.value))}
              className="sl-input w-full font-mono"
            />
          </label>
          <div className="flex items-end gap-2">
            {scanStatus?.status === 'RUNNING' ? (
              <button
                type="button"
                onClick={() => void cancelScan()}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-rose-500/20 px-4 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-500/30"
              >
                <Square className="h-3.5 w-3.5" /> Cancel Scan
              </button>
            ) : (
              <button
                type="submit"
                disabled={!authorized || !subnet.trim()}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-45"
              >
                <Radar className="h-3.5 w-3.5" /> Start Authorized Scan
              </button>
            )}
          </div>
        </div>

        <label className="flex items-start gap-2.5 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={authorized}
            onChange={(e) => setAuthorized(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
          />
          <span>
            I confirm that I own or am explicitly authorized to perform conservative local discovery on this private subnet.
          </span>
        </label>

        {scanStatus && scanStatus.status !== 'IDLE' && (
          <div className="sl-panel space-y-2 p-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <StatusBadge status={scanStatus.status} />
                <span className="font-mono text-slate-300">{scanStatus.subnet}</span>
              </div>
              <span className="tabular-nums text-slate-400">
                Probed {scanStatus.progress} / {scanStatus.total_hosts} · Found {scanStatus.discovered_count}
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-cyan-400 transition-all duration-300"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        )}

        {error && (
          <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            <ShieldAlert className="h-4 w-4 shrink-0" /> {error}
          </div>
        )}
        {notice && (
          <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
            {notice}
          </div>
        )}
      </form>

      <div className="sl-card p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-100">Discovered Live Hosts ({devices.length})</h3>
          <SourceBadge source="LIVE" />
        </div>
        {devices.length === 0 ? (
          <EmptyState
            icon={Radar}
            title="No live hosts discovered yet"
            description="Select your private local subnet above, confirm authorization, and run a conservative discovery scan."
          />
        ) : (
          <div className="sl-table-wrapper" role="region" aria-label="Discovered live hosts" tabIndex={0}>
            <table className="text-left text-xs">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">IP Address</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Hostname</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">MAC Address</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Status</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Last Seen</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--sl-border)]">
                {devices.map((dev) => (
                  <tr key={dev.id} className="hover:bg-slate-800/40">
                    <td className="whitespace-nowrap px-3 py-2.5 font-mono text-emerald-300">{dev.ip_address ?? 'N/A'}</td>
                    <td className="max-w-[200px] truncate px-3 py-2.5 text-slate-200">{dev.hostname ?? dev.name}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 font-mono text-slate-400">{dev.mac_address ?? 'N/A'}</td>
                    <td className="whitespace-nowrap px-3 py-2.5"><StatusBadge status={dev.status} /></td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-slate-400">{formatTime(dev.last_seen)}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => void removeDevice(dev.id)}
                        aria-label={`Remove ${dev.name}`}
                        className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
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

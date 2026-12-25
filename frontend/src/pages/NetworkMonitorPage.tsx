import React, { useCallback, useEffect, useState } from 'react';
import { Globe, Play, RefreshCw, ShieldCheck, Wifi } from 'lucide-react';
import { SourceBadge } from '../components/Badges';
import { EmptyState } from '../components/StatCard';
import { apiFetch, formatBytes, formatTime } from '../lib/api';
import type { ActiveConnection, DiagnosticItem, NetworkInfoResponse } from '../types/api';

export const NetworkMonitorPage: React.FC = () => {
  const [info, setInfo] = useState<NetworkInfoResponse | null>(null);
  const [connections, setConnections] = useState<ActiveConnection[]>([]);
  const [connMeta, setConnMeta] = useState<{ total: number; permission_limited: boolean; message?: string }>({
    total: 0,
    permission_limited: false,
  });
  const [history, setHistory] = useState<DiagnosticItem[]>([]);
  const [pingTarget, setPingTarget] = useState('');
  const [dnsTarget, setDnsTarget] = useState('example.com');
  const [busy, setBusy] = useState<string | null>(null);
  const [diagMessage, setDiagMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      setError(null);
      const [infoRes, connRes, histRes] = await Promise.all([
        apiFetch<NetworkInfoResponse>('/api/network/info'),
        apiFetch<{ connections: ActiveConnection[]; total: number; permission_limited: boolean; message?: string }>(
          '/api/network/connections?limit=60'
        ),
        apiFetch<DiagnosticItem[]>('/api/network/diagnostics/history?limit=15'),
      ]);
      setInfo(infoRes);
      setConnections(connRes.connections);
      setConnMeta({
        total: connRes.total,
        permission_limited: connRes.permission_limited,
        message: connRes.message,
      });
      setHistory(histRes);
      if (!pingTarget && infoRes.gateway) {
        setPingTarget(infoRes.gateway);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load network information.');
    }
  }, [pingTarget]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const runPing = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pingTarget.trim()) return;
    setBusy('ping');
    setDiagMessage(null);
    try {
      const res = await apiFetch<DiagnosticItem>('/api/network/diagnostics/ping', {
        method: 'POST',
        body: JSON.stringify({ target: pingTarget.trim(), count: 3 }),
      });
      setDiagMessage({
        ok: res.success,
        text: res.success
          ? `Ping ${res.target}: ${res.latency_ms ?? 'N/A'} ms avg, ${res.packet_loss_pct ?? 'N/A'}% loss`
          : `Ping ${res.target} failed (${res.packet_loss_pct ?? 100}% loss)`,
      });
      await loadAll();
    } catch (err: any) {
      setDiagMessage({ ok: false, text: err.message });
    } finally {
      setBusy(null);
    }
  };

  const runDns = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dnsTarget.trim()) return;
    setBusy('dns');
    setDiagMessage(null);
    try {
      const res = await apiFetch<DiagnosticItem>('/api/network/diagnostics/dns', {
        method: 'POST',
        body: JSON.stringify({ hostname: dnsTarget.trim() }),
      });
      setDiagMessage({
        ok: res.success,
        text: res.success
          ? `DNS ${res.target} → ${res.resolved_ips?.join(', ')} (${res.latency_ms ?? 'N/A'} ms)`
          : `DNS ${res.target} failed: ${res.error || 'unresolved'}`,
      });
      await loadAll();
    } catch (err: any) {
      setDiagMessage({ ok: false, text: err.message });
    } finally {
      setBusy(null);
    }
  };

  const runGateway = async () => {
    setBusy('gw');
    setDiagMessage(null);
    try {
      const res = await apiFetch<DiagnosticItem>('/api/network/diagnostics/gateway', { method: 'POST' });
      setDiagMessage({
        ok: res.success,
        text: res.target
          ? res.success
            ? `Gateway ${res.target} reachable: ${res.latency_ms ?? 'N/A'} ms avg, ${res.packet_loss_pct ?? 'N/A'}% loss`
            : `Gateway ${res.target} unreachable`
          : res.error || 'No default gateway detected',
      });
      await loadAll();
    } catch (err: any) {
      setDiagMessage({ ok: false, text: err.message });
    } finally {
      setBusy(null);
    }
  };

  const evaluateConnections = async () => {
    setBusy('eval');
    try {
      const res = await apiFetch<{ alerts_triggered: any[]; connections: ActiveConnection[]; total: number; permission_limited: boolean }>(
        '/api/network/connections?limit=80&evaluate=true'
      );
      setConnections(res.connections);
      setDiagMessage({
        ok: true,
        text: `Inspected ${res.total} active sockets. Triggered ${res.alerts_triggered.length} new LIVE detection alert(s).`,
      });
    } catch (err: any) {
      setDiagMessage({ ok: false, text: err.message });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold text-slate-100">Network Monitor & Diagnostics</h2>
            <SourceBadge source="LIVE" />
          </div>
          <p className="text-xs text-slate-400">
            Real OS interface details, active TCP/UDP sockets, ping, DNS, and gateway checks.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadAll()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--sl-border)] bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh Live Data
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Key Network Info */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="sl-card p-4">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Local IPv4</div>
          <div className="mt-1.5 font-mono text-lg font-semibold text-emerald-300">{info?.local_ip ?? 'N/A'}</div>
        </div>
        <div className="sl-card p-4">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Default Gateway</div>
          <div className="mt-1.5 font-mono text-lg font-semibold text-slate-100">{info?.gateway ?? 'N/A'}</div>
        </div>
        <div className="sl-card p-4">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">DNS Servers</div>
          <div className="mt-1.5 truncate font-mono text-sm font-medium text-slate-200">
            {info?.dns_servers?.length ? info.dns_servers.join(', ') : 'N/A'}
          </div>
        </div>
        <div className="sl-card p-4">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">Bytes Sent / Recv</div>
          <div className="mt-1.5 font-mono text-sm font-medium text-slate-200">
            {info ? `${formatBytes(info.system.bytes_sent)} / ${formatBytes(info.system.bytes_recv)}` : 'N/A'}
          </div>
        </div>
      </div>

      {/* Diagnostics Controls */}
      <div className="sl-card space-y-4 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-100">Connectivity Diagnostics</h3>
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => void runGateway()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/20 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/30 disabled:opacity-50"
          >
            <Wifi className="h-3.5 w-3.5" /> {busy === 'gw' ? 'Testing...' : 'Test Default Gateway'}
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <form onSubmit={runPing} className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              value={pingTarget}
              onChange={(e) => setPingTarget(e.target.value)}
              placeholder="Target IP or host (e.g. 192.168.1.1)"
              aria-label="Ping target host"
              className="sl-input flex-1 font-mono"
            />
            <button
              type="submit"
              disabled={busy !== null}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" /> {busy === 'ping' ? 'Pinging...' : 'Ping'}
            </button>
          </form>

          <form onSubmit={runDns} className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              value={dnsTarget}
              onChange={(e) => setDnsTarget(e.target.value)}
              placeholder="Domain (e.g. example.com)"
              aria-label="DNS hostname"
              className="sl-input flex-1 font-mono"
            />
            <button
              type="submit"
              disabled={busy !== null}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/25 disabled:opacity-50"
            >
              <Globe className="h-3.5 w-3.5" /> {busy === 'dns' ? 'Resolving...' : 'DNS Lookup'}
            </button>
          </form>
        </div>

        {diagMessage && (
          <div
            className={`rounded-lg border px-3.5 py-2 text-xs font-mono ${
              diagMessage.ok
                ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-200'
                : 'border-rose-500/35 bg-rose-500/10 text-rose-200'
            }`}
          >
            {diagMessage.text}
          </div>
        )}
      </div>

      {/* Interfaces Table */}
      <div className="sl-card p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-100">Network Interfaces</h3>
        <div className="sl-table-wrapper" role="region" aria-label="Network interfaces" tabIndex={0}>
          <table className="text-left text-xs">
            <thead>
              <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                <th className="border-b border-[var(--sl-border)] px-3 py-2">Interface</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2">Status</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2">IPv4 Address</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2">Netmask</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2">MAC</th>
                <th className="border-b border-[var(--sl-border)] px-3 py-2">Speed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--sl-border)]">
              {(info?.interfaces || []).map((iface) => (
                <tr key={iface.name} className="hover:bg-slate-800/40">
                  <td className="whitespace-nowrap px-3 py-2 font-medium text-slate-200">{iface.name}</td>
                  <td className="whitespace-nowrap px-3 py-2">
                    <span className={iface.is_up ? 'text-emerald-400' : 'text-slate-500'}>
                      {iface.is_up ? 'UP' : 'DOWN'}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-200">{iface.ip_address ?? 'N/A'}</td>
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-400">{iface.netmask ?? 'N/A'}</td>
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-400">{iface.mac_address ?? 'N/A'}</td>
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-400">
                    {iface.speed_mbps ? `${iface.speed_mbps} Mbps` : 'N/A'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Active Connections & History */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="sl-card p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">Active Connections ({connMeta.total})</h3>
              <p className="text-xs text-slate-400">
                {connMeta.permission_limited
                  ? 'Some PIDs require elevated OS privileges.'
                  : 'Live host socket snapshot via psutil.'}
              </p>
            </div>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void evaluateConnections()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-2.5 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/25 disabled:opacity-50"
            >
              <ShieldCheck className="h-3.5 w-3.5" /> Inspect for Rules
            </button>
          </div>
          {connections.length === 0 ? (
            <EmptyState
              icon={Wifi}
              title="No active sockets visible"
              description={connMeta.message || 'No TCP/UDP connections reported by the operating system.'}
            />
          ) : (
            <div className="sl-table-wrapper" role="region" aria-label="Active connections" tabIndex={0}>
              <table className="text-left text-xs">
                <thead>
                  <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Proto</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Local</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Remote</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Status</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Process</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--sl-border)]">
                  {connections.map((c, idx) => (
                    <tr key={`${c.local_addr}-${c.remote_addr}-${idx}`} className="hover:bg-slate-800/40">
                      <td className="px-2.5 py-1.5 font-mono text-cyan-300">{c.protocol}</td>
                      <td className="whitespace-nowrap px-2.5 py-1.5 font-mono text-slate-300">{c.local_addr ?? 'N/A'}</td>
                      <td className="whitespace-nowrap px-2.5 py-1.5 font-mono text-slate-400">{c.remote_addr ?? '—'}</td>
                      <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-300">{c.status}</td>
                      <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-400">{c.process ?? 'N/A'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="sl-card p-4">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">Diagnostic History</h3>
          {history.length === 0 ? (
            <EmptyState
              icon={Globe}
              title="No diagnostics recorded yet"
              description="Run a Ping, DNS Lookup, or Gateway test above to store real measurements."
            />
          ) : (
            <div className="sl-table-wrapper" role="region" aria-label="Diagnostic history" tabIndex={0}>
              <table className="text-left text-xs">
                <thead>
                  <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Type</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Target</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Result</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Latency</th>
                    <th className="border-b border-[var(--sl-border)] px-2.5 py-2">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--sl-border)]">
                  {history.map((h) => (
                    <tr key={h.id} className="hover:bg-slate-800/40">
                      <td className="px-2.5 py-1.5 font-mono text-slate-300">{h.check_type}</td>
                      <td className="max-w-[140px] truncate px-2.5 py-1.5 font-mono text-slate-200">{h.target}</td>
                      <td className="px-2.5 py-1.5">
                        <span className={h.success ? 'text-emerald-400' : 'text-rose-400'}>
                          {h.success ? 'OK' : 'FAIL'}
                        </span>
                      </td>
                      <td className="tabular-nums px-2.5 py-1.5 font-mono text-slate-300">
                        {h.latency_ms !== null ? `${h.latency_ms} ms` : 'N/A'}
                      </td>
                      <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-400">{formatTime(h.executed_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

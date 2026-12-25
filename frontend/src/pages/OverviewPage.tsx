import React from 'react';
import {
  Activity,
  AlertTriangle,
  Cpu,
  HardDrive,
  Network,
  Radar,
  ShieldAlert,
  Wifi,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { SeverityBadge, SourceBadge, StatusBadge } from '../components/Badges';
import { EmptyState, StatCard } from '../components/StatCard';
import { formatTime } from '../lib/api';
import type { DashboardSummary, NavRoute, SystemMetrics } from '../types/api';

interface Props {
  summary: DashboardSummary | null;
  liveSystem: SystemMetrics | null;
  onNavigate: (route: NavRoute) => void;
}

const STATUS_COLORS: Record<string, string> = {
  ONLINE: '#10b981',
  ALERT: '#f43f5e',
  OFFLINE: '#64748b',
  ACTIVE: '#22d3ee',
};

export const OverviewPage: React.FC<Props> = ({ summary, liveSystem, onNavigate }) => {
  if (!summary) {
    return (
      <div className="sl-card p-8 text-center text-sm text-slate-400">
        Loading SentinelLab telemetry from backend...
      </div>
    );
  }

  const sys = liveSystem ?? summary.system;
  const cpuVal = sys.cpu_percent !== null ? `${sys.cpu_percent.toFixed(1)}%` : 'N/A';
  const memVal = sys.memory_percent !== null ? `${sys.memory_percent.toFixed(1)}%` : 'N/A';
  const memSub =
    sys.memory_used_gb !== null && sys.memory_total_gb !== null
      ? `${sys.memory_used_gb} / ${sys.memory_total_gb} GB`
      : 'Unavailable';
  const latVal = summary.network.latency_ms !== null ? `${summary.network.latency_ms} ms` : 'N/A';
  const latSub = summary.network.latency_target
    ? `Measured to ${summary.network.latency_target}`
    : 'Run a diagnostic test to measure';

  const hasTrendData = summary.event_trends.some((t) => t.LIVE > 0 || t.SIMULATED > 0 || t.TEST > 0);
  const hasDeviceData = summary.device_status_distribution.length > 0;

  return (
    <div className="space-y-5">
      {/* Status Banner */}
      <div className="sl-card flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-200">
            <span
              className={`h-2 w-2 rounded-full ${
                summary.network.connected ? 'bg-emerald-400' : 'bg-rose-400'
              }`}
            />
            {summary.network.connected ? 'Network Connected' : 'Network Disconnected'}
          </span>
          <span className="text-slate-600">|</span>
          <span className="font-mono text-slate-300">
            IP: {summary.network.local_ip ?? 'N/A'}
          </span>
          <span className="text-slate-600">|</span>
          <span className="font-mono text-slate-300">
            GW: {summary.network.gateway ?? 'N/A'}
          </span>
          <SourceBadge source="LIVE" />
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-400">Sim Engine:</span>
          <StatusBadge status={summary.monitoring.simulation_status} />
          <span className="tabular-nums font-mono text-slate-400">
            Tick #{summary.monitoring.simulation_ticks}
          </span>
          <SourceBadge source="SIMULATED" />
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Discovered Hosts"
          value={summary.counts.discovered_devices}
          sublabel={`Scanner: ${summary.network.scanner_status}`}
          icon={Radar}
          tone="emerald"
          source="LIVE"
        />
        <StatCard
          label="Virtual IoT Nodes"
          value={summary.counts.simulated_devices}
          sublabel={`${summary.counts.active_simulated_devices} nominal · ${summary.counts.alert_simulated_devices} alert`}
          icon={Cpu}
          tone="cyan"
          source="SIMULATED"
        />
        <StatCard
          label="Security Events"
          value={summary.counts.total_security_events}
          sublabel={`${summary.counts.live_events} live · ${summary.counts.simulated_events} simulated`}
          icon={ShieldAlert}
          tone="amber"
        />
        <StatCard
          label="High / Critical Open"
          value={summary.counts.critical_high_open}
          sublabel={`${summary.counts.open_security_events} total open alerts`}
          icon={AlertTriangle}
          tone={summary.counts.critical_high_open > 0 ? 'rose' : 'emerald'}
        />
      </div>

      {/* Secondary System Metrics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="CPU Usage"
          value={cpuVal}
          sublabel="Real OS utilization"
          icon={Activity}
          tone="cyan"
          source="LIVE"
        />
        <StatCard
          label="Memory Usage"
          value={memVal}
          sublabel={memSub}
          icon={HardDrive}
          tone="amber"
          source="LIVE"
        />
        <StatCard
          label="Network Latency"
          value={latVal}
          sublabel={latSub}
          icon={Wifi}
          tone="emerald"
          source="LIVE"
        />
        <StatCard
          label="Active WS Clients"
          value={summary.monitoring.ws_clients}
          sublabel={`Monitoring: ${summary.monitoring.status}`}
          icon={Network}
          tone="slate"
          source="LIVE"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="sl-card p-4 lg:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">Security Event Trends (12h)</h3>
              <p className="text-xs text-slate-400">Separated strictly by event origin (LIVE vs SIMULATED)</p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('analytics')}
              className="text-xs font-medium text-cyan-400 hover:text-cyan-300"
            >
              Open Analytics →
            </button>
          </div>
          {hasTrendData ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={summary.event_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1d2a45" />
                  <XAxis dataKey="hour" stroke="#8b9bb8" fontSize={11} />
                  <YAxis stroke="#8b9bb8" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      border: '1px solid #1d2a45',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Bar dataKey="LIVE" stackId="a" fill="#10b981" radius={[0, 0, 0, 0]} />
                  <Bar dataKey="SIMULATED" stackId="a" fill="#22d3ee" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="TEST" stackId="a" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState
              icon={ShieldAlert}
              title="No security events in the last 12 hours"
              description="Run a safe scenario in the Security Center or trigger a controlled sensor anomaly in the Virtual Lab to generate recorded events."
              action={
                <button
                  type="button"
                  onClick={() => onNavigate('security')}
                  className="rounded-lg bg-cyan-500/20 px-3 py-1.5 text-xs font-medium text-cyan-300 hover:bg-cyan-500/30"
                >
                  Open Security Center
                </button>
              }
            />
          )}
        </div>

        <div className="sl-card p-4">
          <h3 className="text-sm font-semibold text-slate-100">Device Status Distribution</h3>
          <p className="mb-3 text-xs text-slate-400">Combined live & virtual inventory</p>
          {hasDeviceData ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={summary.device_status_distribution}
                    dataKey="count"
                    nameKey="status"
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={80}
                    paddingAngle={3}
                  >
                    {summary.device_status_distribution.map((entry) => (
                      <Cell key={entry.status} fill={STATUS_COLORS[entry.status] || '#38bdf8'} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      border: '1px solid #1d2a45',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState
              icon={Cpu}
              title="No devices registered"
              description="Add virtual devices or run authorized subnet discovery."
            />
          )}
        </div>
      </div>

      {/* Recent Activity */}
      <div className="sl-card p-4">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Recent Security Activity</h3>
            <p className="text-xs text-slate-400">Latest alerts persisted in SQLite</p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('events')}
            className="text-xs font-medium text-cyan-400 hover:text-cyan-300"
          >
            View All Logs →
          </button>
        </div>

        {summary.recent_events.length === 0 ? (
          <EmptyState
            icon={Activity}
            title="No alerts recorded yet"
            description="When detection rules fire on live network diagnostics or simulated lab activity, they will appear here immediately."
          />
        ) : (
          <div className="sl-table-wrapper" role="region" aria-label="Recent security activity" tabIndex={0}>
            <table className="text-left text-xs">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Code</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Severity</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Source</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Event</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Status</th>
                  <th className="border-b border-[var(--sl-border)] px-3 py-2.5">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--sl-border)]">
                {summary.recent_events.map((ev) => (
                  <tr key={ev.id} className="hover:bg-slate-800/40">
                    <td className="whitespace-nowrap px-3 py-2.5 font-mono text-slate-300">{ev.event_code}</td>
                    <td className="whitespace-nowrap px-3 py-2.5"><SeverityBadge severity={ev.severity} /></td>
                    <td className="whitespace-nowrap px-3 py-2.5"><SourceBadge source={ev.source} /></td>
                    <td className="max-w-xs truncate px-3 py-2.5 text-slate-200">{ev.title}</td>
                    <td className="whitespace-nowrap px-3 py-2.5"><StatusBadge status={ev.status} /></td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-slate-400">{formatTime(ev.timestamp)}</td>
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

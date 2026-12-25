import React, { useEffect, useState } from 'react';
import { BarChart3 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { SourceBadge } from '../components/Badges';
import { EmptyState } from '../components/StatCard';
import { apiFetch } from '../lib/api';

interface AnalyticsOverview {
  period_hours: number;
  total_events: number;
  anomaly_readings: number;
  severity_distribution: { name: string; value: number }[];
  source_distribution: { name: string; value: number }[];
  category_distribution: { name: string; value: number }[];
  devices_by_source: { name: string; value: number }[];
  latency_series: { time: string; target: string; type: string; latency_ms: number }[];
  sensor_series: { time: string; temperature: number; humidity: number | null }[];
}

const SEV_COLORS: Record<string, string> = {
  CRITICAL: '#f43f5e',
  HIGH: '#f97316',
  MEDIUM: '#f59e0b',
  LOW: '#38bdf8',
  INFO: '#64748b',
};

const SRC_COLORS: Record<string, string> = {
  LIVE: '#10b981',
  SIMULATED: '#22d3ee',
  TEST: '#f59e0b',
};

export const AnalyticsPage: React.FC = () => {
  const [hours, setHours] = useState(24);
  const [data, setData] = useState<AnalyticsOverview | null>(null);

  useEffect(() => {
    apiFetch<AnalyticsOverview>(`/api/analytics/overview?hours=${hours}`)
      .then(setData)
      .catch(() => setData(null));
  }, [hours]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Analytics</h2>
          <p className="text-xs text-slate-400">Real historical aggregations directly from SQLite storage.</p>
        </div>
        <select
          value={hours}
          onChange={(e) => setHours(Number(e.target.value))}
          aria-label="Analytics time range"
          className="sl-input text-xs"
        >
          <option value={6}>Last 6 hours</option>
          <option value={24}>Last 24 hours</option>
          <option value={168}>Last 7 days</option>
          <option value={720}>Last 30 days</option>
        </select>
      </div>

      {!data ? (
        <div className="sl-card p-8 text-center text-xs text-slate-400">Loading analytics...</div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="sl-card p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-100">Alert Severity Distribution</h3>
            {data.total_events > 0 ? (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.severity_distribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1d2a45" />
                    <XAxis dataKey="name" stroke="#8b9bb8" fontSize={11} />
                    <YAxis stroke="#8b9bb8" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #1d2a45', fontSize: '12px' }} />
                    <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                      {data.severity_distribution.map((entry) => (
                        <Cell key={entry.name} fill={SEV_COLORS[entry.name] || '#22d3ee'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState icon={BarChart3} title="No events in window" description="Run a scenario or live inspection to gather event data." />
            )}
          </div>

          <div className="sl-card p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-100">Events by Data Source</h3>
            {data.total_events > 0 ? (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.source_distribution.filter((x) => x.value > 0)}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={48}
                      outerRadius={76}
                    >
                      {data.source_distribution.filter((x) => x.value > 0).map((entry) => (
                        <Cell key={entry.name} fill={SRC_COLORS[entry.name] || '#38bdf8'} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #1d2a45', fontSize: '12px' }} />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState icon={BarChart3} title="No source distribution data" description="Events tagged LIVE, SIMULATED, or TEST will appear here." />
            )}
          </div>

          <div className="sl-card p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100">Measured Latency Trend</h3>
              <SourceBadge source="LIVE" />
            </div>
            {data.latency_series.length > 0 ? (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.latency_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1d2a45" />
                    <XAxis dataKey="time" stroke="#8b9bb8" fontSize={10} />
                    <YAxis stroke="#8b9bb8" fontSize={11} unit="ms" />
                    <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #1d2a45', fontSize: '12px' }} />
                    <Line type="monotone" dataKey="latency_ms" stroke="#10b981" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState icon={BarChart3} title="No latency measurements yet" description="Run Ping, DNS, or Gateway tests in Network Monitor to plot real latency." />
            )}
          </div>

          <div className="sl-card p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100">Virtual Lab Environment Trend</h3>
              <SourceBadge source="SIMULATED" />
            </div>
            {data.sensor_series.length > 0 ? (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.sensor_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1d2a45" />
                    <XAxis dataKey="time" stroke="#8b9bb8" fontSize={10} />
                    <YAxis stroke="#8b9bb8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #1d2a45', fontSize: '12px' }} />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                    <Line type="monotone" dataKey="temperature" name="Temp (°C)" stroke="#22d3ee" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="humidity" name="Humidity (%RH)" stroke="#38bdf8" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState icon={BarChart3} title="No sensor telemetry yet" description="Start the Virtual Electronics Lab simulation to record environmental readings." />
            )}
          </div>
        </div>
      )}
    </div>
  );
};

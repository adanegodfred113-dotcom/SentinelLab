import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Cpu,
  Droplets,
  Flame,
  Pause,
  Play,
  Plus,
  Power,
  RotateCcw,
  SkipForward,
  Square,
  Sun,
  Thermometer,
  Trash2,
} from 'lucide-react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { SourceBadge, StatusBadge } from '../components/Badges';
import { Modal } from '../components/Modal';
import { apiFetch } from '../lib/api';
import type { DeviceRecord } from '../types/api';

interface SimStatus {
  status: string;
  tick_count: number;
  tick_seconds: number;
  last_tick_at: string | null;
  devices: DeviceRecord[];
}

interface ReadingPoint {
  recorded_at: string;
  metric: string;
  value: number;
  unit: string;
  is_anomaly: boolean;
}

const TYPE_LABELS: Record<string, string> = {
  temperature_sensor: 'Temperature Sensor',
  humidity_sensor: 'Humidity Sensor',
  motion_detector: 'Motion Detector (PIR)',
  light_sensor: 'Light Sensor (Lux)',
  virtual_relay: 'Virtual Relay',
  smart_switch: 'Smart Switch',
  virtual_gateway: 'Virtual IoT Gateway',
};

const iconForType = (t: string) => {
  switch (t) {
    case 'temperature_sensor': return Thermometer;
    case 'humidity_sensor': return Droplets;
    case 'light_sensor': return Sun;
    case 'motion_detector': return Activity;
    case 'virtual_relay':
    case 'smart_switch': return Power;
    default: return Cpu;
  }
};

export const VirtualLabPage: React.FC<{ lastTickVersion: number }> = ({ lastTickVersion }) => {
  const [sim, setSim] = useState<SimStatus | null>(null);
  const [selectedTempId, setSelectedTempId] = useState<string>('vdev-temp-01');
  const [readings, setReadings] = useState<ReadingPoint[]>([]);
  const [addOpen, setAddOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState('temperature_sensor');
  const [newMax, setNewMax] = useState('38');
  const [overrideTarget, setOverrideTarget] = useState<DeviceRecord | null>(null);
  const [overrideVal, setOverrideVal] = useState('');
  const [error, setError] = useState<string | null>(null);

  const loadLab = useCallback(async () => {
    try {
      const st = await apiFetch<SimStatus>('/api/simulation/status');
      setSim(st);
      const firstSensor = st.devices.find((d) => d.device_type === 'temperature_sensor') || st.devices[0];
      const targetId = st.devices.some((d) => d.id === selectedTempId) ? selectedTempId : firstSensor?.id;
      if (targetId) {
        setSelectedTempId(targetId);
        const r = await apiFetch<ReadingPoint[]>(`/api/simulation/readings?device_id=${targetId}&limit=30`);
        setReadings(r);
      }
    } catch (err: any) {
      setError(err.message);
    }
  }, [selectedTempId]);

  useEffect(() => {
    void loadLab();
  }, [loadLab, lastTickVersion]);

  const control = async (action: 'start' | 'pause' | 'stop' | 'step') => {
    setError(null);
    try {
      await apiFetch(`/api/simulation/${action}`, { method: 'POST' });
      await loadLab();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const toggleActuator = async (dev: DeviceRecord) => {
    const nextState = String(dev.config.state || 'OFF').toUpperCase() === 'ON' ? 'OFF' : 'ON';
    await apiFetch(`/api/simulation/devices/${dev.id}/override`, {
      method: 'POST',
      body: JSON.stringify({ state: nextState }),
    });
    await loadLab();
  };

  const injectAnomaly = async (dev: DeviceRecord) => {
    await apiFetch(`/api/simulation/devices/${dev.id}/override`, {
      method: 'POST',
      body: JSON.stringify({ anomaly: true }),
    });
    await loadLab();
  };

  const clearOverride = async (dev: DeviceRecord) => {
    await apiFetch(`/api/simulation/devices/${dev.id}/override`, {
      method: 'POST',
      body: JSON.stringify({ clear_override: true }),
    });
    await loadLab();
  };

  const submitOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!overrideTarget) return;
    await apiFetch(`/api/simulation/devices/${overrideTarget.id}/override`, {
      method: 'POST',
      body: JSON.stringify({ value: Number(overrideVal) }),
    });
    setOverrideTarget(null);
    await loadLab();
  };

  const addDevice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    await apiFetch('/api/devices', {
      method: 'POST',
      body: JSON.stringify({
        name: newName.trim(),
        device_type: newType,
        config: newMax ? { max_threshold: Number(newMax) } : {},
      }),
    });
    setNewName('');
    setAddOpen(false);
    await loadLab();
  };

  const removeDevice = async (id: string) => {
    await apiFetch(`/api/devices/${id}`, { method: 'DELETE' });
    await loadLab();
  };

  const chartData = readings.map((r) => ({
    time: new Date(r.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
    value: r.value,
  }));
  const chartDev = sim?.devices.find((d) => d.id === selectedTempId);

  return (
    <div className="space-y-5">
      {/* Header & Controls */}
      <div className="sl-card flex flex-wrap items-center justify-between gap-4 p-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold text-slate-100">Virtual Electronics & IoT Lab</h2>
            <SourceBadge source="SIMULATED" />
            {sim && <StatusBadge status={sim.status} />}
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Backend-driven sensor physics, relay interlocks, anomaly injection, and threshold detection without physical hardware.
            {sim ? ` Tick #${sim.tick_count} (${sim.tick_seconds}s interval).` : ''}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void control('start')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/20 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/30"
          >
            <Play className="h-3.5 w-3.5" /> Start
          </button>
          <button
            type="button"
            onClick={() => void control('pause')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500/20 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/30"
          >
            <Pause className="h-3.5 w-3.5" /> Pause
          </button>
          <button
            type="button"
            onClick={() => void control('step')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/25"
          >
            <SkipForward className="h-3.5 w-3.5" /> Step Tick
          </button>
          <button
            type="button"
            onClick={() => void control('stop')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-700/80 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-600"
          >
            <Square className="h-3.5 w-3.5" /> Stop
          </button>
          <button
            type="button"
            onClick={() => setAddOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
          >
            <Plus className="h-3.5 w-3.5" /> Add Device
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Device Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(sim?.devices || []).map((dev) => {
          const Icon = iconForType(dev.device_type);
          const isActuator = dev.device_type === 'virtual_relay' || dev.device_type === 'smart_switch';
          const stateStr = String(dev.config.state || 'OFF').toUpperCase();
          const hasOverride = dev.config.manual_override !== null && dev.config.manual_override !== undefined;
          const curVal =
            dev.device_type === 'virtual_relay'
              ? stateStr
              : dev.device_type === 'motion_detector'
              ? Number(dev.config.current_value) >= 1
                ? 'DETECTED'
                : 'CLEAR'
              : `${dev.config.current_value ?? 'N/A'} ${dev.config.unit ?? ''}`;

          return (
            <div
              key={dev.id}
              onClick={() => setSelectedTempId(dev.id)}
              className={`sl-card cursor-pointer p-4 transition-colors ${
                selectedTempId === dev.id ? 'border-cyan-500/70' : 'hover:border-slate-600'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-cyan-500/25 bg-cyan-500/10 text-cyan-300">
                    <Icon className="h-4.5 w-4.5" />
                  </div>
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-slate-100">{dev.name}</div>
                    <div className="text-[11px] text-slate-400">{TYPE_LABELS[dev.device_type] || dev.device_type}</div>
                  </div>
                </div>
                <StatusBadge status={dev.status} />
              </div>

              <div className="mt-4 flex items-baseline justify-between">
                <div className="tabular-nums font-mono text-2xl font-semibold text-slate-100">{curVal}</div>
                <span className="font-mono text-[11px] text-slate-400">{dev.ip_address}</span>
              </div>

              <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-400">
                {dev.config.max_threshold !== undefined && <span>Max: {dev.config.max_threshold} {dev.config.unit}</span>}
                {dev.config.min_threshold !== undefined && <span>Min: {dev.config.min_threshold} {dev.config.unit}</span>}
                {dev.device_type === 'virtual_gateway' && <span>Queue: {dev.config.queue_depth ?? 0} · Nodes: {dev.config.connected_nodes ?? 0}</span>}
                {dev.device_type === 'smart_switch' && <span>State: {stateStr}</span>}
                {hasOverride && <span className="text-amber-300">Manual Override</span>}
                {dev.config.last_interlock_reason && (
                  <span className="w-full text-cyan-300">{dev.config.last_interlock_reason}</span>
                )}
              </div>

              <div
                className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-[var(--sl-border)] pt-3"
                onClick={(e) => e.stopPropagation()}
              >
                {isActuator ? (
                  <button
                    type="button"
                    onClick={() => void toggleActuator(dev)}
                    className={`inline-flex items-center gap-1 rounded px-2.5 py-1 text-[11px] font-semibold ${
                      stateStr === 'ON'
                        ? 'bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30'
                        : 'bg-slate-700/80 text-slate-200 hover:bg-slate-600'
                    }`}
                  >
                    <Power className="h-3 w-3" /> Turn {stateStr === 'ON' ? 'OFF' : 'ON'}
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={() => {
                        setOverrideTarget(dev);
                        setOverrideVal(String(dev.config.current_value ?? 0));
                      }}
                      className="rounded border border-slate-600 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-800"
                    >
                      Set Value
                    </button>
                    <button
                      type="button"
                      onClick={() => void injectAnomaly(dev)}
                      className="inline-flex items-center gap-1 rounded border border-rose-500/40 bg-rose-500/15 px-2.5 py-1 text-[11px] font-medium text-rose-300 hover:bg-rose-500/25"
                    >
                      <Flame className="h-3 w-3" /> Inject Fault
                    </button>
                    {hasOverride && (
                      <button
                        type="button"
                        onClick={() => void clearOverride(dev)}
                        className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-[11px] text-amber-300 hover:bg-amber-500/20"
                      >
                        <RotateCcw className="h-3 w-3" /> Auto
                      </button>
                    )}
                  </>
                )}
                <button
                  type="button"
                  onClick={() => void removeDevice(dev.id)}
                  aria-label={`Remove ${dev.name}`}
                  className="ml-auto rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Live History Chart for Selected Device */}
      <div className="sl-card p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              Telemetry History: {chartDev?.name ?? 'Select a device'}
            </h3>
            <p className="text-xs text-slate-400">Stored SQLite SensorReadings (click any device card above to inspect)</p>
          </div>
          <SourceBadge source="SIMULATED" />
        </div>
        {chartData.length > 0 ? (
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1d2a45" />
                <XAxis dataKey="time" stroke="#8b9bb8" fontSize={10} />
                <YAxis stroke="#8b9bb8" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    border: '1px solid #1d2a45',
                    borderRadius: '8px',
                    fontSize: '12px',
                  }}
                />
                <Line type="monotone" dataKey="value" stroke="#22d3ee" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="py-10 text-center text-xs text-slate-400">
            Click &ldquo;Start&rdquo; or &ldquo;Step Tick&rdquo; to generate persisted telemetry readings for this device.
          </div>
        )}
      </div>

      {/* Add Device Modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Virtual IoT Device">
        <form onSubmit={addDevice} className="space-y-4">
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-300">Device Name</span>
            <input
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. Rack B Thermal Probe"
              className="sl-input w-full"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-300">Device Type</span>
            <select value={newType} onChange={(e) => setNewType(e.target.value)} className="sl-input w-full">
              {Object.entries(TYPE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-300">Optional Max Alert Threshold</span>
            <input
              type="number"
              step="0.5"
              value={newMax}
              onChange={(e) => setNewMax(e.target.value)}
              className="sl-input w-full font-mono"
            />
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setAddOpen(false)}
              className="rounded-lg border border-slate-600 px-3.5 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-cyan-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Create Device
            </button>
          </div>
        </form>
      </Modal>

      {/* Override Sensor Value Modal */}
      <Modal
        open={overrideTarget !== null}
        onClose={() => setOverrideTarget(null)}
        title={`Override ${overrideTarget?.name ?? 'Sensor'}`}
      >
        <form onSubmit={submitOverride} className="space-y-4">
          <p className="text-xs text-slate-400">
            Sets a persistent manual reading in the backend simulator. Values outside thresholds trigger the real detection engine.
          </p>
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-300">
              Value ({overrideTarget?.config.unit ?? ''})
            </span>
            <input
              type="number"
              step="0.1"
              required
              value={overrideVal}
              onChange={(e) => setOverrideVal(e.target.value)}
              className="sl-input w-full font-mono"
            />
          </label>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setOverrideTarget(null)}
              className="rounded-lg border border-slate-600 px-3.5 py-1.5 text-xs font-medium text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-cyan-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Apply Override
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};

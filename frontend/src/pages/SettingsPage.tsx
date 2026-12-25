import React, { useCallback, useEffect, useState } from 'react';
import { Database, KeyRound, RefreshCw, Save, Smartphone } from 'lucide-react';
import { apiFetch, formatBytes, formatTime } from '../lib/api';
import type { SettingItem } from '../types/api';

interface BackupItem {
  filename: string;
  size_bytes: number;
  modified_at: string;
}

interface PairingInfo {
  local_ip: string | null;
  passcode: string | null;
  remote_auth_required: boolean;
}

export const SettingsPage: React.FC<{ onThemeChange: (theme: string) => void }> = ({ onThemeChange }) => {
  const [items, setItems] = useState<SettingItem[]>([]);
  const [draft, setDraft] = useState<Record<string, any>>({});
  const [backups, setBackups] = useState<BackupItem[]>([]);
  const [pairing, setPairing] = useState<PairingInfo | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [sRes, bRes] = await Promise.all([
        apiFetch<{ items: SettingItem[]; values: Record<string, any> }>('/api/settings'),
        apiFetch<BackupItem[]>('/api/settings/backups'),
      ]);
      setItems(sRes.items);
      setDraft(sRes.values);
      setBackups(bRes);
      apiFetch<PairingInfo>('/api/auth/pairing-info')
        .then(setPairing)
        .catch(() => setPairing(null));
    } catch (err: any) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const saveAll = async () => {
    setError(null);
    setNotice(null);
    try {
      await apiFetch('/api/settings/bulk', {
        method: 'POST',
        body: JSON.stringify({ updates: draft }),
      });
      if (draft.theme) onThemeChange(draft.theme);
      setNotice('Settings saved to SQLite database.');
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const runBackup = async () => {
    setError(null);
    try {
      const res = await apiFetch<{ filename: string }>('/api/settings/backup', { method: 'POST' });
      setNotice(`Database backup created: ${res.filename}`);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const rotatePin = async () => {
    try {
      const res = await apiFetch<{ passcode: string }>('/api/auth/rotate-passcode', { method: 'POST' });
      setPairing((prev) => (prev ? { ...prev, passcode: res.passcode } : prev));
      setNotice('LAN pairing passcode rotated. Active remote browsers will stay valid until expiry.');
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Settings & Backup</h2>
          <p className="text-xs text-slate-400">
            Configure theme, monitoring, simulation, security thresholds, mobile LAN access, and SQLite backups.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void saveAll()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
        >
          <Save className="h-3.5 w-3.5" /> Save Settings
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200">{notice}</div>
      )}

      {/* Mobile LAN Access Card (Local-Only Pairing Info) */}
      {pairing && (
        <div className="sl-card border-cyan-500/35 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300">
                <Smartphone className="h-4.5 w-4.5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-100">Mobile Phone LAN Access</h3>
                <p className="text-xs text-slate-400">
                  Connect your phone to the same Wi-Fi network as this laptop (never exposed publicly).
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => void rotatePin()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Rotate Passcode
            </button>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="sl-panel p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">Phone Browser URL</div>
              <div className="mt-1 font-mono text-sm font-semibold text-cyan-300">
                {pairing.local_ip ? `http://${pairing.local_ip}:5173` : 'Connect Wi-Fi to detect LAN IP'}
              </div>
            </div>
            <div className="sl-panel p-3">
              <div className="flex items-center gap-1 text-[10px] uppercase tracking-wider text-slate-400">
                <KeyRound className="h-3 w-3" /> Local-Only Pairing Passcode
              </div>
              <div className="mt-1 font-mono text-lg font-bold tracking-widest text-emerald-300">
                {pairing.passcode ?? 'Unavailable'}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Dynamic Persisted Settings */}
      <div className="sl-card p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-100">Application Preferences</h3>
        <div className="divide-y divide-[var(--sl-border)]">
          {items.map((item) => {
            const val = draft[item.key];
            return (
              <div key={item.key} className="flex flex-wrap items-center justify-between gap-4 py-3">
                <div className="min-w-0 max-w-lg">
                  <div className="font-mono text-xs font-semibold text-slate-200">{item.key}</div>
                  <div className="text-xs text-slate-400">{item.description}</div>
                </div>
                <div className="shrink-0">
                  {typeof val === 'boolean' ? (
                    <button
                      type="button"
                      onClick={() => setDraft((prev) => ({ ...prev, [item.key]: !prev[item.key] }))}
                      className={`rounded-full px-3.5 py-1 text-xs font-semibold ${
                        val ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-700 text-slate-300'
                      }`}
                    >
                      {val ? 'ENABLED' : 'DISABLED'}
                    </button>
                  ) : item.key === 'theme' ? (
                    <select
                      value={String(val ?? 'dark')}
                      onChange={(e) => setDraft((prev) => ({ ...prev, [item.key]: e.target.value }))}
                      className="sl-input text-xs"
                    >
                      <option value="dark">Dark (Default)</option>
                      <option value="light">Light</option>
                    </select>
                  ) : typeof val === 'number' ? (
                    <input
                      type="number"
                      step={item.key.includes('seconds') ? '0.5' : '1'}
                      value={val}
                      onChange={(e) => setDraft((prev) => ({ ...prev, [item.key]: Number(e.target.value) }))}
                      className="sl-input w-28 font-mono text-xs"
                    />
                  ) : (
                    <input
                      type="text"
                      value={String(val ?? '')}
                      onChange={(e) => setDraft((prev) => ({ ...prev, [item.key]: e.target.value }))}
                      placeholder="e.g. 192.168.1.0/24"
                      className="sl-input w-52 font-mono text-xs"
                    />
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Database Backup */}
      <div className="sl-card p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">SQLite Database Backups</h3>
            <p className="text-xs text-slate-400">Uses SQLite online backup API for WAL-safe consistent snapshots.</p>
          </div>
          <button
            type="button"
            onClick={() => void runBackup()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/25"
          >
            <Database className="h-3.5 w-3.5" /> Create Backup Now
          </button>
        </div>
        {backups.length === 0 ? (
          <div className="py-4 text-center text-xs text-slate-400">No backups created yet.</div>
        ) : (
          <div className="space-y-2">
            {backups.map((b) => (
              <div key={b.filename} className="sl-panel flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs">
                <span className="font-mono text-slate-200">{b.filename}</span>
                <span className="text-slate-400">
                  {formatBytes(b.size_bytes)} · {formatTime(b.modified_at)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

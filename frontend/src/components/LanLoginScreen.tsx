import React, { useState } from 'react';
import { Lock } from 'lucide-react';
import { BrandLogo } from './BrandLogo';
import { apiFetch, setAuthToken } from '../lib/api';

export const LanLoginScreen: React.FC<{ onAuthenticated: () => void; clientIp: string }> = ({
  onAuthenticated,
  clientIp,
}) => {
  const [passcode, setPasscode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<{ access_token: string }>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ passcode: passcode.trim(), client_label: 'mobile-lan' }),
      });
      setAuthToken(res.access_token);
      onAuthenticated();
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#070b14] p-4">
      <form onSubmit={submit} className="sl-card w-full max-w-sm space-y-5 p-6">
        <BrandLogo />
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Lock className="h-4 w-4 text-cyan-400" /> Remote LAN Authentication
          </div>
          <p className="text-xs text-slate-400">
            Enter the pairing passcode shown on the laptop&rsquo;s <strong>Settings</strong> page. (Client: <span className="font-mono">{clientIp}</span>)
          </p>
        </div>
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-slate-300">Pairing Passcode</span>
          <input
            type="password"
            inputMode="numeric"
            autoComplete="one-time-code"
            required
            value={passcode}
            onChange={(e) => setPasscode(e.target.value)}
            placeholder="Enter 6+ char passcode"
            className="sl-input w-full text-center font-mono text-lg tracking-widest"
          />
        </label>
        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{error}</div>
        )}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-lg bg-cyan-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
        >
          {busy ? 'Verifying...' : 'Unlock SentinelLab'}
        </button>
      </form>
    </div>
  );
};

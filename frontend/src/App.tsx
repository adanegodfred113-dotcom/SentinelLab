import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Cpu,
  FileText,
  Info,
  LayoutDashboard,
  Menu,
  Radar,
  ScrollText,
  Settings,
  ShieldAlert,
  ShieldCheck,
  X,
} from 'lucide-react';
import { BrandLogo } from './components/BrandLogo';
import { LanLoginScreen } from './components/LanLoginScreen';
import { useWebSocket, type WsMessage } from './hooks/useWebSocket';
import { apiFetch } from './lib/api';
import { AboutPage } from './pages/AboutPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { DeviceDiscoveryPage } from './pages/DeviceDiscoveryPage';
import { EventLogsPage } from './pages/EventLogsPage';
import { NetworkMonitorPage } from './pages/NetworkMonitorPage';
import { OverviewPage } from './pages/OverviewPage';
import { ReportsPage } from './pages/ReportsPage';
import { SecurityCenterPage } from './pages/SecurityCenterPage';
import { SettingsPage } from './pages/SettingsPage';
import { ThreatAnalysisPage } from './pages/ThreatAnalysisPage';
import { VirtualLabPage } from './pages/VirtualLabPage';
import type {
  AuthStatus,
  DashboardSummary,
  NavRoute,
  SecurityEvent,
  SystemMetrics,
} from './types/api';

const NAV_ITEMS: { id: NavRoute; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'network', label: 'Network Monitor', icon: Activity },
  { id: 'discovery', label: 'Device Discovery', icon: Radar },
  { id: 'simulation', label: 'Virtual Electronics Lab', icon: Cpu },
  { id: 'security', label: 'Security Center', icon: ShieldCheck },
  { id: 'threats', label: 'Threat Analysis', icon: ShieldAlert },
  { id: 'events', label: 'Event Logs', icon: ScrollText },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'reports', label: 'Reports', icon: FileText },
  { id: 'settings', label: 'Settings', icon: Settings },
  { id: 'about', label: 'About SentinelLab', icon: Info },
];

export default function App() {
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [route, setRoute] = useState<NavRoute>('overview');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [liveSystem, setLiveSystem] = useState<SystemMetrics | null>(null);
  const [tickVersion, setTickVersion] = useState(0);
  const [toast, setToast] = useState<{ title: string; severity: string; source: string } | null>(null);
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');

  const applyTheme = useCallback((next: string) => {
    const mode = next === 'light' ? 'light' : 'dark';
    setTheme(mode);
    const root = document.documentElement;
    root.classList.remove('dark', 'light');
    root.classList.add(mode);
  }, []);

  const checkAuth = useCallback(async () => {
    try {
      const st = await apiFetch<AuthStatus>('/api/auth/status');
      setAuth(st);
    } catch {
      setAuth({
        authenticated: false,
        is_local_client: false,
        remote_auth_required: true,
        client_ip: 'unknown',
        local_ip: null,
      });
    }
  }, []);

  useEffect(() => {
    void checkAuth();
  }, [checkAuth]);

  const loadSummary = useCallback(async () => {
    if (!auth?.authenticated) return;
    try {
      const s = await apiFetch<DashboardSummary>('/api/dashboard/summary');
      setSummary(s);
    } catch (err: any) {
      if (err?.status === 401) {
        void checkAuth();
      }
    }
  }, [auth?.authenticated, checkAuth]);

  useEffect(() => {
    if (!auth?.authenticated) return;
    void loadSummary();
    apiFetch<{ values: Record<string, any> }>('/api/settings')
      .then((res) => {
        if (res.values?.theme) applyTheme(res.values.theme);
      })
      .catch(() => undefined);

    const timer = window.setInterval(() => {
      void loadSummary();
    }, 10000);
    return () => window.clearInterval(timer);
  }, [auth?.authenticated, loadSummary, applyTheme]);

  const handleWsMessage = useCallback(
    (msg: WsMessage) => {
      if (msg.type === 'system_metrics') {
        setLiveSystem(msg.data as SystemMetrics);
      } else if (msg.type === 'simulation_tick') {
        setTickVersion((v) => v + 1);
      } else if (msg.type === 'security_event') {
        const ev = msg.data as SecurityEvent;
        if (ev.severity === 'HIGH' || ev.severity === 'CRITICAL') {
          setToast({ title: ev.title, severity: ev.severity, source: ev.source });
          window.setTimeout(() => setToast(null), 5000);
        }
        void loadSummary();
      }
    },
    [loadSummary]
  );

  const wsConnected = useWebSocket(Boolean(auth?.authenticated), handleWsMessage);

  // Close mobile drawer on Escape
  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [drawerOpen]);

  if (!auth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#070b14] text-sm text-slate-400">
        Connecting to SentinelLab backend...
      </div>
    );
  }

  if (!auth.authenticated) {
    return <LanLoginScreen clientIp={auth.client_ip} onAuthenticated={() => void checkAuth()} />;
  }

  const navigate = (next: NavRoute) => {
    setRoute(next);
    setDrawerOpen(false);
    if (next === 'overview') void loadSummary();
  };

  const renderPage = () => {
    switch (route) {
      case 'overview':
        return <OverviewPage summary={summary} liveSystem={liveSystem} onNavigate={navigate} />;
      case 'network':
        return <NetworkMonitorPage />;
      case 'discovery':
        return <DeviceDiscoveryPage />;
      case 'simulation':
        return <VirtualLabPage lastTickVersion={tickVersion} />;
      case 'security':
        return <SecurityCenterPage />;
      case 'threats':
        return <ThreatAnalysisPage />;
      case 'events':
        return <EventLogsPage />;
      case 'analytics':
        return <AnalyticsPage />;
      case 'reports':
        return <ReportsPage />;
      case 'settings':
        return <SettingsPage onThemeChange={applyTheme} />;
      case 'about':
        return <AboutPage />;
    }
  };

  const currentLabel = NAV_ITEMS.find((i) => i.id === route)?.label ?? 'SentinelLab';

  return (
    <div className={`flex min-h-screen ${theme === 'light' ? 'bg-slate-100 text-slate-900' : 'bg-[#070b14] text-slate-100'}`}>
      {/* Desktop Sidebar */}
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-[var(--sl-border)] bg-[var(--sl-surface)] lg:flex">
        <div className="border-b border-[var(--sl-border)] px-4 py-4">
          <BrandLogo />
        </div>
        <nav aria-label="Main navigation" className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = route === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => navigate(id)}
                aria-current={active ? 'page' : undefined}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition-colors ${
                  active
                    ? 'bg-cyan-500/15 text-cyan-300 ring-1 ring-inset ring-cyan-500/30'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-100'
                }`}
              >
                <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-cyan-400' : 'text-slate-500'}`} />
                <span className="truncate">{label}</span>
              </button>
            );
          })}
        </nav>
        <div className="border-t border-[var(--sl-border)] px-4 py-3 text-[11px] text-slate-400">
          <div className="flex items-center justify-between">
            <span>Realtime WS</span>
            <span className={`inline-flex items-center gap-1 font-medium ${wsConnected ? 'text-emerald-400' : 'text-amber-400'}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-emerald-400' : 'bg-amber-400'}`} />
              {wsConnected ? 'Live' : 'Reconnecting'}
            </span>
          </div>
          <div className="mt-1 font-mono text-[10px] text-slate-500">v{summary?.app_version ?? '1.0.0'}</div>
        </div>
      </aside>

      {/* Mobile Navigation Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/70 backdrop-blur-sm"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-64 max-w-[82vw] flex-col border-r border-[var(--sl-border)] bg-[var(--sl-surface)]">
            <div className="flex items-center justify-between border-b border-[var(--sl-border)] px-4 py-3.5">
              <BrandLogo />
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav aria-label="Mobile navigation" className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
              {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
                const active = route === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => navigate(id)}
                    aria-current={active ? 'page' : undefined}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-xs font-medium ${
                      active
                        ? 'bg-cyan-500/15 text-cyan-300 ring-1 ring-inset ring-cyan-500/30'
                        : 'text-slate-300 hover:bg-slate-800/60'
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{label}</span>
                  </button>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-[var(--sl-border)] bg-[var(--sl-surface)]/95 px-4 backdrop-blur">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="truncate text-sm font-semibold text-slate-100 sm:text-base">{currentLabel}</h1>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span
              className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 sm:inline-flex ${
                wsConnected
                  ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                  : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-emerald-400' : 'bg-amber-400'}`} />
              {wsConnected ? 'Stream Connected' : 'Connecting'}
            </span>
            {summary && summary.counts.critical_high_open > 0 && (
              <button
                type="button"
                onClick={() => navigate('events')}
                className="inline-flex items-center gap-1 rounded-full border border-rose-500/40 bg-rose-500/15 px-2.5 py-1 font-semibold text-rose-300 hover:bg-rose-500/25"
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                {summary.counts.critical_high_open} Alert{summary.counts.critical_high_open > 1 ? 's' : ''}
              </button>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-5">{renderPage()}</main>
      </div>

      {/* Real-time Alert Toast */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-4 right-4 z-50 max-w-sm rounded-xl border border-rose-500/40 bg-[#0f172a] p-3.5 shadow-2xl"
        >
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <div className="min-w-0 text-xs">
              <div className="font-semibold text-slate-100">
                [{toast.severity}] {toast.title}
              </div>
              <div className="mt-0.5 text-slate-400">Source: {toast.source}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

import React, { useEffect, useState } from 'react';
import { Shield } from 'lucide-react';
import { BrandLogo } from '../components/BrandLogo';
import { apiFetch } from '../lib/api';

interface AboutInfo {
  name: string;
  subtitle: string;
  version: string;
  environment: string;
  python_version: string;
  os: string;
  architecture: string;
  db_path: string;
  db_size_kb: number;
}

export const AboutPage: React.FC = () => {
  const [about, setAbout] = useState<AboutInfo | null>(null);

  useEffect(() => {
    apiFetch<AboutInfo>('/api/settings/about').then(setAbout).catch(() => setAbout(null));
  }, []);

  return (
    <div className="space-y-5">
      <div className="sl-card p-6">
        <BrandLogo />
        <p className="mt-4 max-w-2xl text-sm leading-relaxed text-slate-300">
          SentinelLab is a unified cybersecurity, authorized network monitoring, and virtual electronics/IoT simulation platform built for local engineering workstations. Every event and metric strictly declares whether it originates from <strong>LIVE</strong> OS/network measurements, the <strong>SIMULATED</strong> virtual electronics lab, or <strong>TEST</strong> checks.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="sl-card p-4">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">Runtime Environment</h3>
          <dl className="space-y-2 text-xs">
            {[
              ['Version', about?.version ?? '1.0.0'],
              ['Environment', about?.environment ?? 'N/A'],
              ['Python Runtime', about?.python_version ?? 'N/A'],
              ['Operating System', about ? `${about.os} (${about.architecture})` : 'N/A'],
              ['Database Size', about ? `${about.db_size_kb} KB` : 'N/A'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-2 border-b border-[var(--sl-border)] pb-1.5">
                <dt className="text-slate-400">{k}</dt>
                <dd className="font-mono text-slate-200">{v}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="sl-card p-4">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Shield className="h-4 w-4 text-emerald-400" /> Safety & Engineering Principles
          </div>
          <ul className="space-y-1.5 text-xs text-slate-300">
            <li>• Private RFC1918 subnets only — public IP scanning is rejected.</li>
            <li>• Explicit authorization required prior to any local host discovery.</li>
            <li>• All security scenarios run strictly against virtual lab devices.</li>
            <li>• Remote phone access on LAN requires pairing passcode authentication.</li>
            <li>• Missing OS metrics always render as <code className="font-mono">N/A</code>, never fabricated values.</li>
          </ul>
        </div>
      </div>
    </div>
  );
};

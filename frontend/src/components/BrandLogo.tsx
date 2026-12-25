import React from 'react';

export const BrandLogo: React.FC<{ compact?: boolean }> = ({ compact = false }) => (
  <div className="flex items-center gap-2.5 select-none">
    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-cyan-500/40 bg-slate-900">
      <svg viewBox="0 0 32 32" className="h-6 w-6" aria-hidden="true">
        <path
          d="M16 3.5l9.5 4v7.2c0 6.2-4 11.1-9.5 13.8-5.5-2.7-9.5-7.6-9.5-13.8V7.5L16 3.5z"
          fill="#0f172a"
          stroke="#22d3ee"
          strokeWidth="2"
        />
        <path
          d="M11 16h3l1.6-3.5L17.4 19l1.4-3H21"
          fill="none"
          stroke="#38bdf8"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
    {!compact && (
      <div className="min-w-0 leading-tight">
        <div className="text-sm font-bold tracking-wide text-slate-100">
          Sentinel<span className="text-cyan-400">Lab</span>
        </div>
        <div className="truncate text-[10px] font-medium uppercase tracking-widest text-slate-400">
          Cyber · Net · IoT
        </div>
      </div>
    )}
  </div>
);

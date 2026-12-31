import type { ReactNode } from 'react';

interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon?: ReactNode;
  accent?: 'slate' | 'blue' | 'emerald' | 'amber' | 'rose';
}

export function StatCard({ title, value, subtitle, icon, accent = 'slate' }: StatCardProps) {
  const borderMap = {
    slate: 'border-slate-200',
    blue: 'border-l-4 border-slate-200 border-l-brand-600',
    emerald: 'border-l-4 border-slate-200 border-l-emerald-500',
    amber: 'border-l-4 border-slate-200 border-l-amber-500',
    rose: 'border-l-4 border-slate-200 border-l-rose-500',
  };

  return (
    <div className={`rounded-xl border bg-white p-5 shadow-sm ${borderMap[accent]}`}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{title}</p>
          <p className="tabular-nums mt-2 text-2xl font-bold text-slate-900">{value}</p>
          {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
        </div>
        {icon && <div className="rounded-lg bg-slate-50 p-2 text-slate-600">{icon}</div>}
      </div>
    </div>
  );
}

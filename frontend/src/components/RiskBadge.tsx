import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react';
import type { RiskTier } from '../types/api';

export function RiskTierBadge({ tier }: { tier: RiskTier | null | undefined }) {
  if (!tier) {
    return <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">Unscored</span>;
  }
  const styles: Record<RiskTier, string> = {
    LOW: 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200',
    MEDIUM: 'bg-amber-50 text-amber-800 ring-1 ring-amber-200',
    HIGH: 'bg-rose-50 text-rose-700 ring-1 ring-rose-200',
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${styles[tier]}`}>
      ML: {tier}
    </span>
  );
}

export function WorkflowStatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    BLOCKED_ON_HOLD: 'bg-red-100 text-red-800 ring-1 ring-red-300',
    PRIORITY_UNDERWRITER_REVIEW: 'bg-rose-100 text-rose-800 ring-1 ring-rose-300',
    UNDERWRITER_REVIEW: 'bg-amber-100 text-amber-800 ring-1 ring-amber-300',
    SIMPLIFIED_QUEUE: 'bg-sky-50 text-sky-700 ring-1 ring-sky-200',
    INFO_REQUESTED: 'bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200',
    APPROVED: 'bg-emerald-100 text-emerald-800 ring-1 ring-emerald-300',
    REJECTED: 'bg-slate-200 text-slate-800 ring-1 ring-slate-300',
  };
  const labelMap: Record<string, string> = {
    BLOCKED_ON_HOLD: 'Blocked / On Hold',
    PRIORITY_UNDERWRITER_REVIEW: 'Priority UW Review',
    UNDERWRITER_REVIEW: 'UW Review',
    SIMPLIFIED_QUEUE: 'Simplified Queue (No Auto-Approve)',
    INFO_REQUESTED: 'Info Requested',
    APPROVED: 'Approved',
    REJECTED: 'Rejected',
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${styles[status] ?? 'bg-slate-100 text-slate-700'}`}>
      {labelMap[status] ?? status}
    </span>
  );
}

export function MandatoryRuleBadge({ hasFailure }: { hasFailure: boolean }) {
  if (hasFailure) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2.5 py-0.5 text-xs font-semibold text-red-700 ring-1 ring-red-200">
        <ShieldAlert className="h-3.5 w-3.5" />
        Mandatory Rule Fail
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200">
      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
      Rules Passed
    </span>
  );
}

export function RuleSeverityBadge({ severity, passed }: { severity: 'MANDATORY' | 'WARNING'; passed: boolean }) {
  if (passed) {
    return (
      <span className="inline-flex items-center gap-1 rounded bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
        <CheckCircle2 className="h-3 w-3" /> PASS
      </span>
    );
  }
  if (severity === 'MANDATORY') {
    return (
      <span className="inline-flex items-center gap-1 rounded bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">
        <ShieldAlert className="h-3 w-3" /> MANDATORY FAIL
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
      <AlertTriangle className="h-3 w-3" /> WARNING
    </span>
  );
}

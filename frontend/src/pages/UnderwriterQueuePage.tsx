import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { MandatoryRuleBadge, RiskTierBadge, WorkflowStatusBadge } from '../components/RiskBadge';
import { ApiError, reviewsApi } from '../services/apiClient';
import type { AmendmentSummaryRead } from '../types/api';

export function UnderwriterQueuePage() {
  const [queue, setQueue] = useState<AmendmentSummaryRead[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    reviewsApi
      .queue()
      .then(setQueue)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Failed to load queue.'));
  }, []);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Underwriter Review Queue</h1>
        <p className="text-sm text-slate-500">
          Ordered by priority: <strong>Priority HIGH</strong> → <strong>Blocked / On Hold</strong> → <strong>MEDIUM Review</strong> → <strong>Simplified LOW Queue (no auto-approval)</strong>.
        </p>
      </div>

      {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-3">Amendment</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">ML Risk Score</th>
                <th className="px-4 py-3">Mandatory Rules</th>
                <th className="px-4 py-3">Queue</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {queue.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">Queue is currently empty.</td></tr>
              ) : (
                queue.map((a) => (
                  <tr key={a.id} className={a.workflow_status === 'PRIORITY_UNDERWRITER_REVIEW' ? 'bg-rose-50/40' : a.workflow_status === 'BLOCKED_ON_HOLD' ? 'bg-red-50/40' : 'hover:bg-slate-50'}>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-900">{a.amendment_code} <span className="text-slate-400">v{a.current_version_number}</span></td>
                    <td className="px-4 py-3 text-slate-700">{a.amendment_category}</td>
                    <td className="px-4 py-3">
                      <RiskTierBadge tier={a.latest_risk_tier} />
                      {a.latest_risk_probability !== null && (
                        <span className="tabular-nums ml-2 font-semibold">{(a.latest_risk_probability * 100).toFixed(1)}%</span>
                      )}
                    </td>
                    <td className="px-4 py-3"><MandatoryRuleBadge hasFailure={a.has_mandatory_failure} /></td>
                    <td className="px-4 py-3"><WorkflowStatusBadge status={a.workflow_status} /></td>
                    <td className="px-4 py-3">
                      <Link to={`/amendments/${a.id}`} className="font-semibold text-brand-700 hover:underline">
                        Review →
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

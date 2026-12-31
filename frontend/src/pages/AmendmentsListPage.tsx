import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { MandatoryRuleBadge, RiskTierBadge, WorkflowStatusBadge } from '../components/RiskBadge';
import { amendmentsApi, ApiError } from '../services/apiClient';
import type { AmendmentSummaryRead } from '../types/api';

export function AmendmentsListPage() {
  const [rows, setRows] = useState<AmendmentSummaryRead[]>([]);
  const [tier, setTier] = useState('');
  const [cat, setCat] = useState('');
  const [wf, setWf] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    amendmentsApi
      .list({
        risk_tier: tier || undefined,
        amendment_category: cat || undefined,
        workflow_status: wf || undefined,
      })
      .then(setRows)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Failed to load amendments.'));
  }, [tier, cat, wf]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Amendments Register</h1>
          <p className="text-sm text-slate-500">All policy amendments with independent ML risk, rule status, and workflow state</p>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <select value={cat} onChange={(e) => setCat(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5">
            <option value="">All Categories</option>
            <option value="VEHICLE_INFO">Vehicle Info</option>
            <option value="COVERAGE_IDV">Coverage / IDV</option>
            <option value="OWNERSHIP_USAGE">Ownership / Usage</option>
            <option value="CLAIMS_RISK">Claims / Risk</option>
          </select>
          <select value={tier} onChange={(e) => setTier(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5">
            <option value="">All ML Tiers</option>
            <option value="LOW">LOW</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="HIGH">HIGH</option>
          </select>
          <select value={wf} onChange={(e) => setWf(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5">
            <option value="">All Workflows</option>
            <option value="BLOCKED_ON_HOLD">Blocked / On Hold</option>
            <option value="PRIORITY_UNDERWRITER_REVIEW">Priority UW Review</option>
            <option value="UNDERWRITER_REVIEW">UW Review</option>
            <option value="SIMPLIFIED_QUEUE">Simplified Queue</option>
            <option value="INFO_REQUESTED">Info Requested</option>
            <option value="APPROVED">Approved</option>
            <option value="REJECTED">Rejected</option>
          </select>
        </div>
      </div>

      {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Category / Subtype</th>
                <th className="px-4 py-3">Ver</th>
                <th className="px-4 py-3">ML Risk</th>
                <th className="px-4 py-3">Mandatory Rules</th>
                <th className="px-4 py-3">Workflow Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">No amendments match current filters.</td></tr>
              ) : (
                rows.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <Link to={`/amendments/${a.id}`} className="font-mono font-semibold text-brand-700 hover:underline">
                        {a.amendment_code}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-800">{a.amendment_category}</div>
                      <div className="text-[11px] text-slate-500">{a.amendment_subtype}</div>
                    </td>
                    <td className="px-4 py-3 font-mono">v{a.current_version_number}</td>
                    <td className="px-4 py-3">
                      <RiskTierBadge tier={a.latest_risk_tier} />
                      {a.latest_risk_probability !== null && (
                        <span className="tabular-nums ml-2 font-medium text-slate-700">
                          {(a.latest_risk_probability * 100).toFixed(1)}%
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3"><MandatoryRuleBadge hasFailure={a.has_mandatory_failure} /></td>
                    <td className="px-4 py-3"><WorkflowStatusBadge status={a.workflow_status} /></td>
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

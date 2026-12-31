import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowLeft } from 'lucide-react';
import { MandatoryRuleBadge, RiskTierBadge, WorkflowStatusBadge } from '../components/RiskBadge';
import { StatCard } from '../components/StatCard';
import { amendmentsApi, ApiError, policiesApi } from '../services/apiClient';
import type { AmendmentSummaryRead, PolicyRead, PolicyRiskSummary } from '../types/api';

export function PolicyDetailPage() {
  const { id } = useParams();
  const [policy, setPolicy] = useState<PolicyRead | null>(null);
  const [summary, setSummary] = useState<PolicyRiskSummary | null>(null);
  const [amendments, setAmendments] = useState<AmendmentSummaryRead[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const pid = Number(id);
    if (!pid) return;
    Promise.all([
      policiesApi.get(pid),
      policiesApi.riskSummary(pid),
      amendmentsApi.list({ policy_id: pid }),
    ])
      .then(([p, s, a]) => {
        setPolicy(p);
        setSummary(s);
        setAmendments(a);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Failed to load policy details.'));
  }, [id]);

  if (error) return <div className="rounded-lg bg-red-50 p-4 text-sm text-red-700">{error}</div>;
  if (!policy || !summary) return <div className="text-sm text-slate-500">Loading policy…</div>;

  return (
    <div className="space-y-6">
      <div>
        <Link to="/policies" className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Policies
        </Link>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-mono text-2xl font-bold text-slate-900">{policy.policy_number}</h1>
            <p className="text-sm text-slate-600">
              {policy.owner_name} · {policy.make} {policy.model} ({policy.vehicle_category}) · {policy.rto_city} ({policy.rto_zone})
            </p>
          </div>
          <RiskTierBadge tier={summary.policy_risk_tier} />
        </div>
      </div>

      {/* Non-Additive Policy Risk Summary */}
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          title="Policy Combined Risk (Noisy-OR)"
          value={`${summary.noisy_or_risk_pct.toFixed(1)}%`}
          subtitle="Non-additive: 1 − Π(1 − pᵢ)"
          accent="blue"
        />
        <StatCard
          title="Peak Amendment Risk"
          value={`${summary.max_amendment_risk_pct.toFixed(1)}%`}
          subtitle={`Across ${summary.amendment_count} amendment(s)`}
          accent="rose"
        />
        <StatCard
          title="Latest Amendment Risk"
          value={summary.latest_amendment_risk_probability !== null ? `${(summary.latest_amendment_risk_probability * 100).toFixed(1)}%` : '—'}
          subtitle={`Current IDV ₹${policy.current_idv_inr.toLocaleString('en-IN')}`}
          accent="amber"
        />
      </div>
      <p className="rounded-lg border border-blue-100 bg-blue-50 px-4 py-2 text-xs text-blue-900">
        {summary.aggregation_note}
      </p>

      {/* Policy-level risk trend chart */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Policy-Level Risk Trend</h2>
        {summary.trend.length === 0 ? (
          <p className="text-xs text-slate-500">No finalized amendments on this policy yet.</p>
        ) : (
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={summary.trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="amendment_effective_date" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
                <Tooltip formatter={(val: number) => `${val.toFixed(1)}%`} />
                <Line type="monotone" dataKey="risk_probability_pct" name="Risk %" stroke="#1d4ed8" strokeWidth={2.5} dot={{ r: 4 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Policy Amendments */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Amendments ({amendments.length})</h2>
        </div>
        <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-4 py-2.5">Code</th>
              <th className="px-4 py-2.5">Category</th>
              <th className="px-4 py-2.5">Version</th>
              <th className="px-4 py-2.5">ML Risk</th>
              <th className="px-4 py-2.5">Rules</th>
              <th className="px-4 py-2.5">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {amendments.map((a) => (
              <tr key={a.id}>
                <td className="px-4 py-2.5">
                  <Link to={`/amendments/${a.id}`} className="font-mono font-semibold text-brand-700 hover:underline">
                    {a.amendment_code}
                  </Link>
                </td>
                <td className="px-4 py-2.5">{a.amendment_category}</td>
                <td className="px-4 py-2.5 font-mono">v{a.current_version_number}</td>
                <td className="px-4 py-2.5"><RiskTierBadge tier={a.latest_risk_tier} /></td>
                <td className="px-4 py-2.5"><MandatoryRuleBadge hasFailure={a.has_mandatory_failure} /></td>
                <td className="px-4 py-2.5"><WorkflowStatusBadge status={a.workflow_status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

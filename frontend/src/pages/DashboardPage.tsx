import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, AlertTriangle, Car, FilePlus2, FileText } from 'lucide-react';
import { MandatoryRuleBadge, RiskTierBadge, WorkflowStatusBadge } from '../components/RiskBadge';
import { StatCard } from '../components/StatCard';
import { useAuth } from '../hooks/useAuth';
import { amendmentsApi, ApiError, governanceApi } from '../services/apiClient';
import type { AmendmentSummaryRead, AnalyticsDashboardResponse } from '../types/api';

const TIER_COLORS: Record<string, string> = {
  LOW: '#10b981',
  MEDIUM: '#f59e0b',
  HIGH: '#e11d48',
};

export function DashboardPage() {
  const { user } = useAuth();
  const [stats, setStats] = useState<AnalyticsDashboardResponse | null>(null);
  const [recent, setRecent] = useState<AmendmentSummaryRead[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([governanceApi.dashboard(), amendmentsApi.list()])
      .then(([d, list]) => {
        setStats(d);
        setRecent(list.slice(0, 6));
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Failed to load dashboard.'));
  }, []);

  if (error) {
    return <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>;
  }

  if (!stats) {
    return <div className="text-sm text-slate-500">Loading dashboard metrics…</div>;
  }

  const tierData = ['LOW', 'MEDIUM', 'HIGH'].map((tier) => ({
    name: tier,
    count: stats.by_risk_tier[tier] ?? 0,
  }));

  const categoryData = ['VEHICLE_INFO', 'COVERAGE_IDV', 'OWNERSHIP_USAGE', 'CLAIMS_RISK'].map((cat) => ({
    name: cat.replace('_', ' '),
    count: stats.by_amendment_category[cat] ?? 0,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard Overview</h1>
          <p className="text-sm text-slate-500">
            Active ML Model: <span className="font-mono font-semibold text-slate-700">{stats.active_model_version ?? 'None'}</span>
            {' · '}Thresholds: LOW ≤ {(stats.active_thresholds.low_max * 100).toFixed(0)}%, HIGH &gt; {(stats.active_thresholds.medium_max * 100).toFixed(0)}%
          </p>
        </div>
        {user?.role === 'POLICY_ADMIN' && (
          <Link
            to="/amendments/new"
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800"
          >
            <FilePlus2 className="h-4 w-4" /> New Amendment
          </Link>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard title="Total Policies" value={stats.total_policies} icon={<Car className="h-5 w-5" />} accent="blue" />
        <StatCard
          title="Amendments"
          value={stats.total_amendments}
          subtitle={`${stats.total_versions} immutable versions`}
          icon={<FileText className="h-5 w-5" />}
          accent="slate"
        />
        <StatCard
          title="Mandatory Rule Fails"
          value={stats.mandatory_failure_count}
          subtitle="Blocked / On Hold"
          icon={<AlertTriangle className="h-5 w-5 text-red-600" />}
          accent="rose"
        />
        <StatCard
          title="Pending Outcomes"
          value={stats.outcome_status_counts.PENDING ?? 0}
          subtitle="90-day post-expiry lag"
          icon={<Activity className="h-5 w-5" />}
          accent="amber"
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-4 text-sm font-semibold text-slate-900">ML Risk Tier Distribution</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={tierData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {tierData.map((entry) => (
                    <Cell key={entry.name} fill={TIER_COLORS[entry.name] ?? '#1d4ed8'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-4 text-sm font-semibold text-slate-900">Amendments by Category</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#1e40af" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Recent Amendments</h2>
          <Link to="/amendments" className="text-xs font-medium text-brand-700 hover:underline">
            View all →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Code</th>
                <th className="px-4 py-2.5">Category</th>
                <th className="px-4 py-2.5">Version</th>
                <th className="px-4 py-2.5">ML Risk</th>
                <th className="px-4 py-2.5">Rules</th>
                <th className="px-4 py-2.5">Workflow</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recent.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No amendments submitted yet. Create a policy and submit an amendment to see live ML predictions.
                  </td>
                </tr>
              ) : (
                recent.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <Link to={`/amendments/${a.id}`} className="font-mono font-semibold text-brand-700 hover:underline">
                        {a.amendment_code}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">{a.amendment_category}</td>
                    <td className="px-4 py-2.5 font-mono">v{a.current_version_number}</td>
                    <td className="px-4 py-2.5">
                      <RiskTierBadge tier={a.latest_risk_tier} />
                      {a.latest_risk_probability !== null && (
                        <span className="tabular-nums ml-2 text-slate-600">
                          {(a.latest_risk_probability * 100).toFixed(1)}%
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5"><MandatoryRuleBadge hasFailure={a.has_mandatory_failure} /></td>
                    <td className="px-4 py-2.5"><WorkflowStatusBadge status={a.workflow_status} /></td>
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

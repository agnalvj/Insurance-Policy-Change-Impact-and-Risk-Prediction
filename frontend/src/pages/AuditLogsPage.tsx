import { useEffect, useState } from 'react';
import { ApiError, governanceApi } from '../services/apiClient';
import type { AuditLogRead } from '../types/api';

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogRead[]>([]);
  const [entityType, setEntityType] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    governanceApi
      .auditLogs(entityType || undefined, 150)
      .then(setLogs)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Failed to load audit logs.'));
  }, [entityType]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Append-Only Audit Logs</h1>
          <p className="text-sm text-slate-500">Immutable record of logins, policies, amendments, reviews, documents, thresholds, and model governance events.</p>
        </div>
        <select value={entityType} onChange={(e) => setEntityType(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs">
          <option value="">All Entities</option>
          <option value="amendment">amendment</option>
          <option value="policy">policy</option>
          <option value="amendment_document">amendment_document</option>
          <option value="outcome_record">outcome_record</option>
          <option value="risk_threshold_config">risk_threshold_config</option>
          <option value="model_registry">model_registry</option>
          <option value="user">user</option>
        </select>
      </div>

      {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Actor Role</th>
                <th className="px-4 py-2.5">Entity</th>
                <th className="px-4 py-2.5">State Change</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((l) => (
                <tr key={l.id} className="align-top">
                  <td className="whitespace-nowrap px-4 py-2.5 text-slate-500">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5 font-mono font-semibold text-slate-800">{l.action}</td>
                  <td className="px-4 py-2.5 text-slate-600">{l.actor_role ?? 'SYSTEM'}</td>
                  <td className="px-4 py-2.5 font-mono text-slate-600">{l.entity_type}:{l.entity_id}</td>
                  <td className="px-4 py-2.5">
                    {l.after_state || l.before_state ? (
                      <details className="cursor-pointer">
                        <summary className="text-brand-700 hover:underline">Inspect JSON</summary>
                        <pre className="mt-1 max-w-md overflow-x-auto rounded bg-slate-900 p-2 text-[10px] text-slate-100">
                          {JSON.stringify({ before: l.before_state, after: l.after_state }, null, 2)}
                        </pre>
                      </details>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

import { useEffect, useState, type FormEvent } from 'react';
import { ApiError, governanceApi } from '../services/apiClient';
import type { ThresholdConfigRead } from '../types/api';

export function ThresholdsGovernancePage() {
  const [history, setHistory] = useState<ThresholdConfigRead[]>([]);
  const [lowMax, setLowMax] = useState('0.16');
  const [medMax, setMedMax] = useState('0.39');
  const [reason, setReason] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const list = await governanceApi.thresholds();
      setHistory(list);
      const active = list.find((t) => t.is_active);
      if (active) {
        setLowMax(String(active.low_max));
        setMedMax(String(active.medium_max));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load thresholds.');
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleUpdate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      await governanceApi.updateThresholds(Number(lowMax), Number(medMax), reason);
      setReason('');
      setMsg('Risk thresholds updated and recorded in the immutable audit log.');
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to update thresholds.');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Risk Threshold Configuration</h1>
        <p className="text-sm text-slate-500">
          Every change to LOW / MEDIUM / HIGH probability boundaries is versioned and audited.
        </p>
      </div>

      {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}
      {msg && <div className="rounded-lg bg-emerald-50 p-3 text-xs text-emerald-800">{msg}</div>}

      <form onSubmit={handleUpdate} className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-4">
        <div>
          <label className="text-xs font-medium text-slate-700">LOW Max (0–1)</label>
          <input type="number" step="0.01" min="0.01" max="0.98" required value={lowMax} onChange={(e) => setLowMax(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums" />
        </div>
        <div>
          <label className="text-xs font-medium text-slate-700">MEDIUM Max (0–1)</label>
          <input type="number" step="0.01" min="0.02" max="0.99" required value={medMax} onChange={(e) => setMedMax(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums" />
        </div>
        <div className="sm:col-span-2">
          <label className="text-xs font-medium text-slate-700">Audit Justification Reason (required)</label>
          <input type="text" required minLength={5} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g., Quarterly false-negative & workload review" className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        </div>
        <div className="sm:col-span-full flex justify-end">
          <button type="submit" className="rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800">
            Save Audited Thresholds
          </button>
        </div>
      </form>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Threshold History</h2>
        </div>
        <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">LOW ≤</th>
              <th className="px-4 py-2.5">MEDIUM ≤</th>
              <th className="px-4 py-2.5">Reason</th>
              <th className="px-4 py-2.5">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {history.map((h) => (
              <tr key={h.id}>
                <td className="px-4 py-2.5">
                  <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${h.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-600'}`}>
                    {h.is_active ? 'ACTIVE' : 'HISTORICAL'}
                  </span>
                </td>
                <td className="tabular-nums px-4 py-2.5 font-mono">{h.low_max.toFixed(2)}</td>
                <td className="tabular-nums px-4 py-2.5 font-mono">{h.medium_max.toFixed(2)}</td>
                <td className="px-4 py-2.5 text-slate-700">{h.reason}</td>
                <td className="px-4 py-2.5 text-slate-500">{new Date(h.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

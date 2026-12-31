import { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, RefreshCw, RotateCcw } from 'lucide-react';
import { ApiError, governanceApi } from '../services/apiClient';
import type { MetricSlice, ModelRegistryRead, RetrainReadinessResponse } from '../types/api';

function MetricRow({ label, m }: { label: string; m: MetricSlice }) {
  return (
    <tr>
      <td className="px-3 py-2 font-medium text-slate-800">{label}</td>
      <td className="tabular-nums px-3 py-2 text-right">{m.n_samples}</td>
      <td className="tabular-nums px-3 py-2 text-right">{m.roc_auc?.toFixed(3) ?? '—'}</td>
      <td className="tabular-nums px-3 py-2 text-right">{m.pr_auc?.toFixed(3) ?? '—'}</td>
      <td className="tabular-nums px-3 py-2 text-right">{m.recall.toFixed(3)}</td>
      <td className="tabular-nums px-3 py-2 text-right font-semibold">{m.fnr.toFixed(3)}</td>
      <td className="tabular-nums px-3 py-2 text-right">{m.precision.toFixed(3)}</td>
      <td className="tabular-nums px-3 py-2 text-right">{m.brier_score.toFixed(3)}</td>
      <td className="tabular-nums px-3 py-2 text-right">{m.ece.toFixed(3)}</td>
    </tr>
  );
}

export function ModelGovernancePage() {
  const [models, setModels] = useState<ModelRegistryRead[]>([]);
  const [selected, setSelected] = useState<ModelRegistryRead | null>(null);
  const [retrainInfo, setRetrainInfo] = useState<RetrainReadinessResponse | null>(null);
  const [reason, setReason] = useState('Approved by Auditor / Manager after subgroup review');
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const list = await governanceApi.models();
      setModels(list);
      const active = list.find((m) => m.status === 'ACTIVE') ?? list[0] ?? null;
      setSelected(active);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load model registry.');
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleRetrainCheck = async () => {
    setError(null);
    setMsg(null);
    try {
      setRetrainInfo(await governanceApi.retrainCheck('Scheduled controlled retraining readiness check'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Readiness check failed.');
    }
  };

  const handleDeploy = async (version: string) => {
    setError(null);
    setMsg(null);
    try {
      await governanceApi.approveDeploy(version, reason);
      setMsg(`Model ${version} promoted to ACTIVE. Previous model archived for rollback.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Deployment approval failed.');
    }
  };

  const handleRollback = async (version: string) => {
    setError(null);
    setMsg(null);
    try {
      await governanceApi.rollback(version, reason);
      setMsg(`Rolled back active model to ${version}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Rollback failed.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">ML Model Governance &amp; Registry</h1>
          <p className="text-sm text-slate-500">Compare overall &amp; subgroup metrics, verify retraining readiness, and approve deployments or rollbacks.</p>
        </div>
        <button
          onClick={handleRetrainCheck}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Check Retraining Readiness
        </button>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
        <strong>Validity Disclaimer:</strong> Current benchmark metrics were evaluated on <strong>synthetic Indian motor-insurance outcomes</strong> with unobserved noise. They verify pipeline rigor and leakage prevention — they do <strong>not</strong> establish real-world predictive validity.
      </div>

      {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}
      {msg && <div className="rounded-lg bg-emerald-50 p-3 text-xs text-emerald-800">{msg}</div>}

      {retrainInfo && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs shadow-sm">
          <div className="flex items-center gap-2 font-semibold text-slate-900">
            {retrainInfo.ready_for_candidate_training ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <AlertCircle className="h-4 w-4 text-amber-600" />}
            Retraining Mode: {retrainInfo.retraining_mode} (Auto-Deployed: {String(retrainInfo.auto_deployed)})
          </div>
          <p className="mt-1 text-slate-600">{retrainInfo.message}</p>
          <p className="mt-1 font-mono text-[11px] text-slate-500">
            Matured DB outcomes: {retrainInfo.matured_db_outcomes} / {retrainInfo.minimum_matured_outcomes_required} · Pending excluded: {retrainInfo.pending_excluded_outcomes}
          </p>
        </div>
      )}

      {/* Registry List */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Registered Models</h2>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Audit reason for deploy / rollback"
            className="w-80 rounded border border-slate-300 px-2.5 py-1 text-xs"
          />
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Version</th>
                <th className="px-4 py-2.5">Algorithm</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Test ROC-AUC</th>
                <th className="px-4 py-2.5">Test PR-AUC</th>
                <th className="px-4 py-2.5">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {models.map((m) => (
                <tr key={m.id} className={selected?.id === m.id ? 'bg-brand-50/50' : ''}>
                  <td className="px-4 py-2.5">
                    <button onClick={() => setSelected(m)} className="font-mono font-semibold text-brand-700 hover:underline">
                      {m.model_version}
                    </button>
                  </td>
                  <td className="px-4 py-2.5 text-slate-800">{m.algorithm}</td>
                  <td className="px-4 py-2.5">
                    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${m.status === 'ACTIVE' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'}`}>
                      {m.status}
                    </span>
                  </td>
                  <td className="tabular-nums px-4 py-2.5">{m.metrics.test?.overall.roc_auc?.toFixed(3) ?? '—'}</td>
                  <td className="tabular-nums px-4 py-2.5">{m.metrics.test?.overall.pr_auc?.toFixed(3) ?? '—'}</td>
                  <td className="px-4 py-2.5">
                    {m.status === 'CANDIDATE' && (
                      <button onClick={() => handleDeploy(m.model_version)} className="rounded bg-emerald-700 px-2.5 py-1 text-[11px] font-semibold text-white">Approve &amp; Deploy</button>
                    )}
                    {m.status === 'ARCHIVED' && (
                      <button onClick={() => handleRollback(m.model_version)} className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100">
                        <RotateCcw className="h-3 w-3" /> Rollback / Activate
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Full Subgroup Metrics */}
      {selected?.metrics.test && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-100 px-5 py-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Subgroup &amp; Unseen Holdout Performance — {selected.algorithm} ({selected.model_version})
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-3 py-2">Slice</th>
                  <th className="px-3 py-2 text-right">N</th>
                  <th className="px-3 py-2 text-right">ROC-AUC</th>
                  <th className="px-3 py-2 text-right">PR-AUC</th>
                  <th className="px-3 py-2 text-right">Recall</th>
                  <th className="px-3 py-2 text-right">FNR</th>
                  <th className="px-3 py-2 text-right">Precision</th>
                  <th className="px-3 py-2 text-right">Brier</th>
                  <th className="px-3 py-2 text-right">ECE</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <MetricRow label="Overall (Test)" m={selected.metrics.test.overall} />
                {Object.entries(selected.metrics.test.by_vehicle_category).map(([k, m]) => (
                  <MetricRow key={k} label={`Vehicle: ${k}`} m={m} />
                ))}
                {Object.entries(selected.metrics.test.by_amendment_category).map(([k, m]) => (
                  <MetricRow key={k} label={`Category: ${k}`} m={m} />
                ))}
                {selected.metrics.holdout_templates && (
                  <MetricRow label="Unseen Holdout Templates" m={selected.metrics.holdout_templates.overall} />
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

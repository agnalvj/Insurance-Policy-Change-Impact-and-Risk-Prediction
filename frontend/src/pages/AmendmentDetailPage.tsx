import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Download, FileText, GitCompare, Upload } from 'lucide-react';
import { RiskAssessmentPanel } from '../components/RiskAssessmentPanel';
import { MandatoryRuleBadge, RiskTierBadge, WorkflowStatusBadge } from '../components/RiskBadge';
import { useAuth } from '../hooks/useAuth';
import {
  amendmentsApi,
  ApiError,
  documentsApi,
  outcomesApi,
  reviewsApi,
} from '../services/apiClient';
import type {
  AmendmentDetailRead,
  AmendmentPayload,
  DocumentRead,
  OutcomeRead,
  OutcomeStatus,
  UnderwriterReviewRead,
  VersionCompareResponse,
} from '../types/api';

export function AmendmentDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const amendmentId = Number(id);

  const [detail, setDetail] = useState<AmendmentDetailRead | null>(null);
  const [selectedVer, setSelectedVer] = useState<number>(1);
  const [docs, setDocs] = useState<DocumentRead[]>([]);
  const [reviews, setReviews] = useState<UnderwriterReviewRead[]>([]);
  const [outcome, setOutcome] = useState<OutcomeRead | null>(null);
  const [compareRes, setCompareRes] = useState<VersionCompareResponse | null>(null);
  const [cmpFrom, setCmpFrom] = useState(1);
  const [cmpTo, setCmpTo] = useState(2);

  const [reviewDecision, setReviewDecision] = useState<'APPROVED' | 'REJECTED' | 'INFO_REQUESTED'>('INFO_REQUESTED');
  const [reviewComment, setReviewComment] = useState('');
  const [resubmitSummary, setResubmitSummary] = useState('');
  const [resubmitDocs, setResubmitDocs] = useState(1);
  const [resubmitNcb, setResubmitNcb] = useState<string>('');
  const [resubmitConsent, setResubmitConsent] = useState(true);

  const [outStatus, setOutStatus] = useState<OutcomeStatus>('PENDING');
  const [fDispute, setFDispute] = useState(false);
  const [fReversal, setFReversal] = useState(false);
  const [fAdmin, setFAdmin] = useState(false);
  const [outNotes, setOutNotes] = useState('');

  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!amendmentId) return;
    try {
      const [d, rev, out] = await Promise.all([
        amendmentsApi.get(amendmentId),
        reviewsApi.list(amendmentId),
        outcomesApi.get(amendmentId),
      ]);
      setDetail(d);
      setReviews(rev);
      setOutcome(out);
      setOutStatus(out.outcome_status);
      setFDispute(out.claim_dispute_flag === 1);
      setFReversal(out.amendment_rejection_reversal_flag === 1);
      setFAdmin(out.material_admin_inconsistency_flag === 1);
      setOutNotes(out.notes ?? '');
      setSelectedVer(d.current_version_number);
      if (d.versions.length >= 2) {
        setCmpFrom(1);
        setCmpTo(d.current_version_number);
      }
      const docList = await documentsApi.list(amendmentId, d.current_version_number);
      setDocs(docList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load amendment.');
    }
  }, [amendmentId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!amendmentId || !selectedVer) return;
    documentsApi.list(amendmentId, selectedVer).then(setDocs).catch(() => {});
  }, [amendmentId, selectedVer]);

  const handleUploadPdf = async (file: File | null) => {
    if (!file || !detail) return;
    setError(null);
    setMsg(null);
    try {
      await documentsApi.upload(detail.id, selectedVer, file, 'SUPPORTING_PDF');
      setMsg(`Uploaded ${file.name} to version v${selectedVer}.`);
      setDocs(await documentsApi.list(detail.id, selectedVer));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'PDF upload failed.');
    }
  };

  const handleDownload = async (doc: DocumentRead) => {
    try {
      const blob = await documentsApi.downloadBlob(doc.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = doc.original_filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Download failed.');
    }
  };

  const handleCompare = async () => {
    if (!detail) return;
    setError(null);
    try {
      setCompareRes(await amendmentsApi.compare(detail.id, cmpFrom, cmpTo));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Comparison failed.');
    }
  };

  const handleReviewSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    setError(null);
    setMsg(null);
    try {
      await reviewsApi.submit(detail.id, reviewDecision, reviewComment);
      setReviewComment('');
      setMsg(`Review recorded: ${reviewDecision}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to record review.');
    }
  };

  const handleResubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    const latestSnap = detail.versions[detail.versions.length - 1].payload_snapshot as unknown as AmendmentPayload;
    const nextPayload: AmendmentPayload = {
      ...latestSnap,
      docs_uploaded_count: resubmitDocs,
      proposed_ncb_pct: resubmitNcb === '' ? latestSnap.proposed_ncb_pct : Number(resubmitNcb),
      transferor_consent_provided_flag: resubmitConsent ? 1 : 0,
    };
    setError(null);
    setMsg(null);
    try {
      await amendmentsApi.resubmit(detail.id, nextPayload, resubmitSummary);
      setResubmitSummary('');
      setMsg('New immutable amendment version submitted and reassessed by ML.');
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Resubmission failed.');
    }
  };

  const handleOutcomeUpdate = async (e: FormEvent) => {
    e.preventDefault();
    if (!outcome) return;
    setError(null);
    setMsg(null);
    try {
      const updated = await outcomesApi.update(outcome.id, {
        outcome_status: outStatus,
        claim_dispute_flag: outStatus === 'PENDING' ? null : outStatus === 'ADVERSE' ? (fDispute ? 1 : 0) : 0,
        amendment_rejection_reversal_flag: outStatus === 'PENDING' ? null : outStatus === 'ADVERSE' ? (fReversal ? 1 : 0) : 0,
        material_admin_inconsistency_flag: outStatus === 'PENDING' ? null : outStatus === 'ADVERSE' ? (fAdmin ? 1 : 0) : 0,
        notes: outNotes || null,
      });
      setOutcome(updated);
      setMsg('Outcome record updated (no automatic retraining triggered).');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Outcome update rejected.');
    }
  };

  if (!detail) {
    return error ? <div className="rounded-lg bg-red-50 p-4 text-sm text-red-700">{error}</div> : <div className="text-sm text-slate-500">Loading amendment…</div>;
  }

  const activeVersion = detail.versions.find((v) => v.version_number === selectedVer) ?? detail.versions[detail.versions.length - 1];
  const latestRA = activeVersion.risk_assessments[activeVersion.risk_assessments.length - 1];

  return (
    <div className="space-y-6">
      <div>
        <Link to="/amendments" className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Amendments
        </Link>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-mono text-2xl font-bold text-slate-900">{detail.amendment_code}</h1>
            <p className="text-sm text-slate-600">
              {detail.amendment_category} · {detail.amendment_subtype} ·{' '}
              <Link to={`/policies/${detail.policy_id}`} className="font-medium text-brand-700 hover:underline">
                View Parent Policy →
              </Link>
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <RiskTierBadge tier={detail.latest_risk_tier} />
            <MandatoryRuleBadge hasFailure={detail.has_mandatory_failure} />
            <WorkflowStatusBadge status={detail.workflow_status} />
          </div>
        </div>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">{msg}</div>}

      {/* Version Selector Tabs */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-slate-500">Immutable Versions:</span>
        {detail.versions.map((v) => (
          <button
            key={v.id}
            onClick={() => setSelectedVer(v.version_number)}
            className={`rounded-lg px-3 py-1.5 font-mono text-xs font-semibold transition ${
              v.version_number === selectedVer
                ? 'bg-brand-700 text-white'
                : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            v{v.version_number}
          </button>
        ))}
      </div>

      {latestRA && (
        <RiskAssessmentPanel
          assessment={latestRA}
          ruleEvaluations={activeVersion.rule_evaluations}
          hasMandatoryFailure={activeVersion.rule_evaluations.some((r) => r.severity === 'MANDATORY' && !r.passed)}
        />
      )}

      {/* Version Diff Comparison */}
      {detail.versions.length >= 2 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <GitCompare className="h-4 w-4 text-brand-700" /> Side-by-Side Version Comparison
            </h2>
            <div className="flex items-center gap-2 text-xs">
              <select value={cmpFrom} onChange={(e) => setCmpFrom(Number(e.target.value))} className="rounded border border-slate-300 px-2 py-1">
                {detail.versions.map((v) => <option key={v.id} value={v.version_number}>v{v.version_number}</option>)}
              </select>
              <span>vs</span>
              <select value={cmpTo} onChange={(e) => setCmpTo(Number(e.target.value))} className="rounded border border-slate-300 px-2 py-1">
                {detail.versions.map((v) => <option key={v.id} value={v.version_number}>v{v.version_number}</option>)}
              </select>
              <button onClick={handleCompare} className="rounded-lg bg-brand-700 px-3 py-1 font-semibold text-white">Compare</button>
            </div>
          </div>
          {compareRes && (
            <div className="mt-4 space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg bg-slate-50 p-3">
                  ML Risk: <strong>{compareRes.from_risk_probability_pct?.toFixed(1)}%</strong> ({compareRes.from_risk_tier}) → <strong>{compareRes.to_risk_probability_pct?.toFixed(1)}%</strong> ({compareRes.to_risk_tier})
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  Mandatory Failures: <strong>{compareRes.from_mandatory_failures}</strong> → <strong>{compareRes.to_mandatory_failures}</strong>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  Models: <code className="font-mono">{compareRes.from_model_version}</code> → <code className="font-mono">{compareRes.to_model_version}</code>
                </div>
              </div>
              <table className="min-w-full divide-y divide-slate-100 text-left">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Field</th>
                    <th className="px-3 py-2">v{compareRes.from_version}</th>
                    <th className="px-3 py-2">v{compareRes.to_version}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {compareRes.payload_diffs.map((d) => (
                    <tr key={d.field}>
                      <td className="px-3 py-1.5 text-slate-800">{d.field}</td>
                      <td className="px-3 py-1.5 text-rose-700">{String(d.from_value ?? 'null')}</td>
                      <td className="px-3 py-1.5 text-emerald-700">{String(d.to_value ?? 'null')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Manual PDF Documents */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <FileText className="h-4 w-4 text-slate-600" /> Supporting PDF Documents (v{selectedVer})
            </h2>
            <p className="text-[11px] text-slate-500">
              Manual inspection only — no OCR, AI extraction, or automated form population in MVP.
            </p>
          </div>
          {user?.role === 'POLICY_ADMIN' && (
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">
              <Upload className="h-3.5 w-3.5" /> Upload PDF
              <input type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => handleUploadPdf(e.target.files?.[0] ?? null)} />
            </label>
          )}
        </div>
        <div className="mt-3 space-y-2">
          {docs.length === 0 ? (
            <p className="text-xs text-slate-500">No PDFs attached to version v{selectedVer}.</p>
          ) : (
            docs.map((doc) => (
              <div key={doc.id} className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs">
                <div>
                  <span className="font-medium text-slate-800">{doc.original_filename}</span>
                  <span className="ml-2 text-slate-500">({(doc.file_size_bytes / 1024).toFixed(1)} KB · {doc.document_type})</span>
                </div>
                <button
                  onClick={() => handleDownload(doc)}
                  className="inline-flex items-center gap-1 font-medium text-brand-700 hover:underline"
                >
                  <Download className="h-3.5 w-3.5" /> Download PDF
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Policy Admin Resubmission */}
      {user?.role === 'POLICY_ADMIN' && (
        <form onSubmit={handleResubmit} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Correct &amp; Resubmit (Creates Immutable v{detail.current_version_number + 1})</h2>
          <p className="mt-0.5 text-xs text-slate-500">Previous versions and their ML risk assessments are strictly preserved.</p>
          <div className="mt-4 grid gap-3 text-xs sm:grid-cols-3">
            <div>
              <label className="text-slate-600">Updated Docs Uploaded</label>
              <input type="number" min={0} max={10} value={resubmitDocs} onChange={(e) => setResubmitDocs(Number(e.target.value))} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5" />
            </div>
            <div>
              <label className="text-slate-600">Updated NCB % (optional)</label>
              <select value={resubmitNcb} onChange={(e) => setResubmitNcb(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5">
                <option value="">Keep current</option>
                {[0, 20, 25, 35, 45, 50].map((v) => <option key={v} value={v}>{v}%</option>)}
              </select>
            </div>
            <label className="flex items-center gap-2 pt-5">
              <input type="checkbox" checked={resubmitConsent} onChange={(e) => setResubmitConsent(e.target.checked)} />
              Transferor Consent Provided
            </label>
            <div className="sm:col-span-3">
              <label className="text-slate-600">Correction Summary (required)</label>
              <input required minLength={3} value={resubmitSummary} onChange={(e) => setResubmitSummary(e.target.value)} placeholder="e.g., Reset NCB to 0% per GR-27 and uploaded supporting PDF" className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5" />
            </div>
          </div>
          <div className="mt-4 flex justify-end">
            <button type="submit" className="rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800">
              Submit Version v{detail.current_version_number + 1}
            </button>
          </div>
        </form>
      )}

      {/* Underwriter Decision Panel */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">Underwriter Review Decisions</h2>
        {user?.role === 'UNDERWRITER' && (
          <form onSubmit={handleReviewSubmit} className="mt-3 space-y-3 rounded-lg bg-slate-50 p-4 text-xs">
            <div className="flex flex-wrap gap-3">
              <label className="flex items-center gap-1.5">
                <input
                  type="radio"
                  name="decision"
                  checked={reviewDecision === 'APPROVED'}
                  disabled={detail.has_mandatory_failure}
                  onChange={() => setReviewDecision('APPROVED')}
                />
                Approve {detail.has_mandatory_failure && <span className="text-red-600">(blocked by mandatory rule fail)</span>}
              </label>
              <label className="flex items-center gap-1.5">
                <input type="radio" name="decision" checked={reviewDecision === 'INFO_REQUESTED'} onChange={() => setReviewDecision('INFO_REQUESTED')} />
                Request Info
              </label>
              <label className="flex items-center gap-1.5">
                <input type="radio" name="decision" checked={reviewDecision === 'REJECTED'} onChange={() => setReviewDecision('REJECTED')} />
                Reject
              </label>
            </div>
            <textarea
              required
              minLength={3}
              value={reviewComment}
              onChange={(e) => setReviewComment(e.target.value)}
              rows={2}
              placeholder="Document manual review comments and PDF inspection notes…"
              className="w-full rounded border border-slate-300 px-3 py-2"
            />
            <button type="submit" className="rounded-lg bg-brand-700 px-4 py-1.5 font-semibold text-white">
              Submit Review Decision
            </button>
          </form>
        )}
        <div className="mt-3 space-y-2 text-xs">
          {reviews.length === 0 ? (
            <p className="text-slate-500">No underwriter decisions recorded yet.</p>
          ) : (
            reviews.map((r) => (
              <div key={r.id} className="rounded-lg border border-slate-100 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">{r.decision}</span>
                  <span className="text-[11px] text-slate-500">{new Date(r.created_at).toLocaleString()}</span>
                </div>
                <p className="mt-1 text-slate-600">{r.comments}</p>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Outcome Observation Window */}
      {outcome && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Outcome Observation Window</h2>
              <p className="text-xs text-slate-500">
                Policy Expiry: <span className="font-mono">{outcome.policy_expiry_date}</span> · Lag: {outcome.reporting_lag_days} days · Observation Ends: <span className="font-mono">{outcome.observation_end_date}</span>
              </p>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800">
              {outcome.outcome_status} {outcome.adverse_outcome === null ? '(NULL — censored)' : `(= ${outcome.adverse_outcome})`}
            </span>
          </div>
          {(user?.role === 'UNDERWRITER' || user?.role === 'AUDITOR_MANAGER') && (
            <form onSubmit={handleOutcomeUpdate} className="mt-4 space-y-3 rounded-lg bg-slate-50 p-4 text-xs">
              <div className="flex flex-wrap items-center gap-4">
                <select value={outStatus} onChange={(e) => setOutStatus(e.target.value as OutcomeStatus)} className="rounded border border-slate-300 bg-white px-2.5 py-1.5">
                  <option value="PENDING">PENDING (Keep NULL)</option>
                  <option value="NO_ADVERSE">NO_ADVERSE (0 — matured only)</option>
                  <option value="ADVERSE">ADVERSE (1)</option>
                </select>
                {outStatus === 'ADVERSE' && (
                  <>
                    <label className="flex items-center gap-1"><input type="checkbox" checked={fDispute} onChange={(e) => setFDispute(e.target.checked)} /> Claim Dispute</label>
                    <label className="flex items-center gap-1"><input type="checkbox" checked={fReversal} onChange={(e) => setFReversal(e.target.checked)} /> Rejection / Reversal</label>
                    <label className="flex items-center gap-1"><input type="checkbox" checked={fAdmin} onChange={(e) => setFAdmin(e.target.checked)} /> Material Admin Inconsistency</label>
                  </>
                )}
              </div>
              <input value={outNotes} onChange={(e) => setOutNotes(e.target.value)} placeholder="Notes (e.g., late-reported dispute details)" className="w-full rounded border border-slate-300 px-3 py-1.5" />
              <button type="submit" className="rounded-lg bg-slate-800 px-4 py-1.5 font-semibold text-white">
                Save Outcome Record
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}

import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Send, Sparkles } from 'lucide-react';
import { RiskAssessmentPanel } from '../components/RiskAssessmentPanel';
import { WorkflowStatusBadge } from '../components/RiskBadge';
import { amendmentsApi, ApiError, documentsApi, policiesApi } from '../services/apiClient';
import type {
  AmendmentCategory,
  AmendmentPayload,
  PolicyRead,
  PreliminaryAssessResponse,
  SubmissionChannel,
} from '../types/api';

const DEFAULT_PAYLOAD: AmendmentPayload = {
  amendment_category: 'VEHICLE_INFO',
  amendment_subtype: 'REG_DETAIL_UPDATE',
  amendment_effective_date: '2025-06-15',
  proposed_idv_inr: null,
  proposed_ncb_pct: null,
  deductible_change_inr: 0,
  addon_added_count: 0,
  addon_removed_count: 0,
  coverage_upgrade_flag: 0,
  coverage_downgrade_flag: 0,
  ownership_transfer_flag: 0,
  gr17_transfer_delay_days: 0,
  transferor_consent_provided_flag: 1,
  rto_zone_changed_flag: 0,
  rto_state_changed_flag: 0,
  vehicle_spec_changed_flag: 0,
  fuel_or_retrofit_changed_flag: 0,
  usage_personal_risk_shift_flag: 0,
  newly_disclosed_claim_flag: 0,
  prior_claim_count_delta: 0,
  field_change_count: 1,
  required_docs_count: 1,
  docs_uploaded_count: 1,
  amendment_submission_channel: 'BRANCH_OPS',
  notes: '',
};

const SUBTYPE_MAP: Record<AmendmentCategory, string[]> = {
  VEHICLE_INFO: ['REG_DETAIL_UPDATE', 'MAKE_MODEL_VARIANT_CORRECTION', 'FUEL_KIT_RETROFIT', 'RTO_CORRECTION'],
  COVERAGE_IDV: ['ADDON_UPDATE', 'IDV_UPWARD_REVISION', 'IDV_REVALUATION', 'COVERAGE_TIER_CHANGE', 'NCB_ADJUSTMENT'],
  OWNERSHIP_USAGE: ['ADDRESS_PERSONAL_UPDATE', 'OWNERSHIP_TRANSFER', 'OWNERSHIP_TRANSFER_WITH_NCB', 'RELOCATION_ZONE_CHANGE'],
  CLAIMS_RISK: ['DECLARATION_CLARIFICATION', 'NEWLY_DISCLOSED_CLAIM', 'PRIOR_CLAIM_COUNT_CORRECTION', 'RISK_DISCLOSURE_REVISION'],
};

export function AmendmentSubmitPage() {
  const navigate = useNavigate();
  const [policies, setPolicies] = useState<PolicyRead[]>([]);
  const [policyId, setPolicyId] = useState<number>(0);
  const [payload, setPayload] = useState<AmendmentPayload>(DEFAULT_PAYLOAD);
  const [changeSummary, setChangeSummary] = useState('Initial amendment submission');
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [documentType, setDocumentType] = useState('SUPPORTING_PDF');
  const [preview, setPreview] = useState<PreliminaryAssessResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    policiesApi.list().then((list) => {
      setPolicies(list);
      if (list.length > 0) setPolicyId(list[0].id);
    });
  }, []);

  const handleCategoryChange = (cat: AmendmentCategory) => {
    setPayload((p) => ({
      ...p,
      amendment_category: cat,
      amendment_subtype: SUBTYPE_MAP[cat][0],
      ownership_transfer_flag: cat === 'OWNERSHIP_USAGE' ? 1 : 0,
      newly_disclosed_claim_flag: cat === 'CLAIMS_RISK' ? 1 : 0,
    }));
    setPreview(null);
  };

  const handlePreview = async () => {
    if (!policyId) return;
    setError(null);
    setBusy(true);
    try {
      const res = await amendmentsApi.preliminaryAssess(policyId, payload);
      setPreview(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Preliminary ML assessment failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!policyId) {
      setError('Select a policy first.');
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const created = await amendmentsApi.create(policyId, payload, changeSummary);
      if (pdfFile) {
        await documentsApi.upload(created.id, 1, pdfFile, documentType);
      }
      navigate(`/amendments/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Amendment submission failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Submit Policy Amendment</h1>
        <p className="text-sm text-slate-500">
          Run a live Preliminary ML Risk Assessment during entry before submitting for mandatory rule validation and routing.
        </p>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      <form onSubmit={handleSubmit} className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <label className="text-xs font-medium text-slate-700">Policy</label>
            <select
              value={policyId}
              onChange={(e) => { setPolicyId(Number(e.target.value)); setPreview(null); }}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {policies.length === 0 && <option value={0}>No policies — create one first</option>}
              {policies.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.policy_number} — {p.make} {p.model} ({p.owner_name})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Amendment Category</label>
            <select
              value={payload.amendment_category}
              onChange={(e) => handleCategoryChange(e.target.value as AmendmentCategory)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              <option value="VEHICLE_INFO">1. Vehicle Information</option>
              <option value="COVERAGE_IDV">2. Coverage &amp; IDV</option>
              <option value="OWNERSHIP_USAGE">3. Ownership &amp; Usage</option>
              <option value="CLAIMS_RISK">4. Claims &amp; Risk Disclosure</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Subtype</label>
            <select
              value={payload.amendment_subtype}
              onChange={(e) => setPayload({ ...payload, amendment_subtype: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {SUBTYPE_MAP[payload.amendment_category].map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Effective Date</label>
            <input
              type="date"
              required
              value={payload.amendment_effective_date}
              onChange={(e) => setPayload({ ...payload, amendment_effective_date: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Submission Channel</label>
            <select
              value={payload.amendment_submission_channel}
              onChange={(e) => setPayload({ ...payload, amendment_submission_channel: e.target.value as SubmissionChannel })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              <option value="BRANCH_OPS">Branch Ops</option>
              <option value="BROKER_PORTAL">Broker Portal</option>
              <option value="DIRECT_WEB">Direct Web</option>
              <option value="CALL_CENTER">Call Center</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Fields Changed</label>
            <input
              type="number"
              min={1}
              max={20}
              value={payload.field_change_count}
              onChange={(e) => setPayload({ ...payload, field_change_count: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Proposed IDV (INR, optional)</label>
            <input
              type="number"
              value={payload.proposed_idv_inr ?? ''}
              onChange={(e) => setPayload({ ...payload, proposed_idv_inr: e.target.value === '' ? null : Number(e.target.value) })}
              placeholder="Unchanged"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Proposed NCB % (optional)</label>
            <select
              value={payload.proposed_ncb_pct ?? ''}
              onChange={(e) => setPayload({ ...payload, proposed_ncb_pct: e.target.value === '' ? null : Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              <option value="">Unchanged</option>
              {[0, 20, 25, 35, 45, 50].map((v) => <option key={v} value={v}>{v}%</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Required / Uploaded Docs</label>
            <div className="mt-1 grid grid-cols-2 gap-2">
              <input type="number" min={0} max={10} value={payload.required_docs_count} onChange={(e) => setPayload({ ...payload, required_docs_count: Number(e.target.value) })} title="Required docs" className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs" />
              <input type="number" min={0} max={10} value={payload.docs_uploaded_count} onChange={(e) => setPayload({ ...payload, docs_uploaded_count: Number(e.target.value) })} title="Uploaded docs" className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs" />
            </div>
          </div>
        </div>

        {/* Category-specific flags */}
        <div className="grid gap-3 rounded-lg bg-slate-50 p-4 text-xs sm:grid-cols-3">
          <label className="flex items-center gap-2"><input type="checkbox" checked={payload.coverage_upgrade_flag === 1} onChange={(e) => setPayload({ ...payload, coverage_upgrade_flag: e.target.checked ? 1 : 0 })} /> Coverage Upgrade</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={payload.vehicle_spec_changed_flag === 1} onChange={(e) => setPayload({ ...payload, vehicle_spec_changed_flag: e.target.checked ? 1 : 0 })} /> Vehicle Spec Changed</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={payload.fuel_or_retrofit_changed_flag === 1} onChange={(e) => setPayload({ ...payload, fuel_or_retrofit_changed_flag: e.target.checked ? 1 : 0 })} /> Fuel / CNG Retrofit</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={payload.ownership_transfer_flag === 1} onChange={(e) => setPayload({ ...payload, ownership_transfer_flag: e.target.checked ? 1 : 0 })} /> Ownership Transfer (GR-17)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={payload.transferor_consent_provided_flag === 1} onChange={(e) => setPayload({ ...payload, transferor_consent_provided_flag: e.target.checked ? 1 : 0 })} /> Transferor Consent Provided</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={payload.rto_zone_changed_flag === 1} onChange={(e) => setPayload({ ...payload, rto_zone_changed_flag: e.target.checked ? 1 : 0 })} /> RTO Zone Changed</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={payload.newly_disclosed_claim_flag === 1} onChange={(e) => setPayload({ ...payload, newly_disclosed_claim_flag: e.target.checked ? 1 : 0 })} /> Newly Disclosed Claim</label>
          <div>
            <span className="text-slate-600">GR-17 Transfer Delay (days)</span>
            <input type="number" min={0} max={365} value={payload.gr17_transfer_delay_days} onChange={(e) => setPayload({ ...payload, gr17_transfer_delay_days: Number(e.target.value) })} className="ml-2 w-20 rounded border border-slate-300 px-2 py-1" />
          </div>
          <div>
            <span className="text-slate-600">Prior Claim Delta</span>
            <input type="number" min={0} max={10} value={payload.prior_claim_count_delta} onChange={(e) => setPayload({ ...payload, prior_claim_count_delta: Number(e.target.value) })} className="ml-2 w-20 rounded border border-slate-300 px-2 py-1" />
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="text-xs font-medium text-slate-700">Change Summary</label>
            <input
              type="text"
              value={changeSummary}
              onChange={(e) => setChangeSummary(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-slate-700">
              Supporting PDF (optional — auto-queued for local PyMuPDF + Tesseract advisory OCR)
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={documentType}
                onChange={(e) => setDocumentType(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="SUPPORTING_PDF">Supporting PDF</option>
                <option value="RC_COPY">RC / e-RC Copy</option>
                <option value="NCB_CERTIFICATE">NCB Certificate</option>
                <option value="PREVIOUS_POLICY">Previous Policy</option>
                <option value="FORM_29_30">Form 29 / 30 Transfer</option>
                <option value="CLAIM_DISCLOSURE">Claim Disclosure</option>
                <option value="CNG_ENDORSEMENT">CNG/LPG Endorsement</option>
              </select>
              <input
                type="file"
                accept="application/pdf,.pdf"
                onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
                className="block flex-1 text-xs text-slate-600"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-3 pt-2">
          <button
            type="button"
            disabled={busy || !policyId}
            onClick={handlePreview}
            className="inline-flex items-center gap-2 rounded-lg border border-brand-700 px-4 py-2 text-xs font-semibold text-brand-700 hover:bg-brand-50"
          >
            <Sparkles className="h-4 w-4" /> Preliminary ML Assessment
          </button>
          <button
            type="submit"
            disabled={busy || !policyId}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800"
          >
            <Send className="h-4 w-4" /> {busy ? 'Processing…' : 'Submit Amendment (v1)'}
          </button>
        </div>
      </form>

      {preview && (
        <div className="space-y-3 rounded-xl border-2 border-dashed border-brand-200 bg-brand-50/40 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-brand-900">Preliminary Assessment Preview (Not Yet Saved)</h2>
            <WorkflowStatusBadge status={preview.projected_workflow_status} />
          </div>
          <RiskAssessmentPanel
            assessment={preview.assessment}
            ruleEvaluations={preview.rule_evaluations}
            hasMandatoryFailure={preview.has_mandatory_failure}
          />
        </div>
      )}
    </div>
  );
}

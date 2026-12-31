import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Plus } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';
import { ApiError, policiesApi } from '../services/apiClient';
import type { PolicyCreate, PolicyRead, VehicleCategory } from '../types/api';

const INITIAL_FORM: PolicyCreate = {
  policy_number: '',
  vehicle_category: 'PRIVATE_CAR',
  make: 'Maruti Suzuki',
  model: 'Swift',
  variant: 'ZXi',
  segment: 'Hatchback',
  fuel_type: 'PETROL',
  cubic_capacity: 1197,
  vehicle_age_years: 2.2,
  registration_number: 'MH-01-AB-1234',
  rto_city: 'Mumbai',
  rto_state: 'Maharashtra',
  rto_zone: 'ZONE_A',
  owner_name: '',
  owner_age_years: 34,
  policy_type: 'COMPREHENSIVE',
  policy_start_date: '2025-01-01',
  policy_expiry_date: '2025-12-31',
  policy_tenure_years: 1,
  ex_showroom_price_inr: 830000,
  current_idv_inr: 581000,
  current_ncb_pct: 20,
  voluntary_deductible_inr: 0,
  addon_count: 1,
  prior_claim_count: 0,
  claim_free_years: 1,
  od_premium_inr: 15200,
  tp_premium_inr: 3416,
  total_premium_inr: 21967,
  data_provenance: 'synthetic',
};

export function PoliciesPage() {
  const { user } = useAuth();
  const [policies, setPolicies] = useState<PolicyRead[]>([]);
  const [filterCat, setFilterCat] = useState<string>('');
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState<PolicyCreate>(INITIAL_FORM);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = async (cat?: string) => {
    try {
      const data = await policiesApi.list(cat || undefined);
      setPolicies(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load policies.');
    }
  };

  useEffect(() => {
    load(filterCat);
  }, [filterCat]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await policiesApi.create(form);
      setShowCreate(false);
      setForm(INITIAL_FORM);
      await load(filterCat);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to create policy.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Motor Policies</h1>
          <p className="text-sm text-slate-500">Private Cars &amp; Two-Wheelers (commercial vehicles excluded in MVP)</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={filterCat}
            onChange={(e) => setFilterCat(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">All Categories</option>
            <option value="PRIVATE_CAR">Private Cars</option>
            <option value="TWO_WHEELER">Two-Wheelers</option>
          </select>
          {user?.role === 'POLICY_ADMIN' && (
            <button
              onClick={() => setShowCreate((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-800"
            >
              <Plus className="h-4 w-4" /> New Policy
            </button>
          )}
        </div>
      </div>

      {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      {showCreate && (
        <form onSubmit={handleCreate} className="grid gap-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-3">
          <h2 className="col-span-full text-sm font-semibold text-slate-900">Create Policy Record</h2>
          <div>
            <label className="text-xs text-slate-600">Policy Number</label>
            <input required value={form.policy_number} onChange={(e) => setForm({ ...form, policy_number: e.target.value })} placeholder="POL-IND-90001" className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">Owner Name</label>
            <input required value={form.owner_name} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} placeholder="Ananya Deshmukh" className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">Vehicle Category</label>
            <select value={form.vehicle_category} onChange={(e) => setForm({ ...form, vehicle_category: e.target.value as VehicleCategory })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs">
              <option value="PRIVATE_CAR">Private Car</option>
              <option value="TWO_WHEELER">Two-Wheeler</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-600">Make</label>
            <input required value={form.make} onChange={(e) => setForm({ ...form, make: e.target.value })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">Model</label>
            <input required value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">Policy Type</label>
            <select value={form.policy_type} onChange={(e) => setForm({ ...form, policy_type: e.target.value as PolicyCreate['policy_type'] })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs">
              <option value="COMPREHENSIVE">Comprehensive</option>
              <option value="OD_ONLY">OD Only</option>
              <option value="TP_ONLY">TP Only</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-600">Policy Start</label>
            <input type="date" required value={form.policy_start_date} onChange={(e) => setForm({ ...form, policy_start_date: e.target.value })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">Policy Expiry</label>
            <input type="date" required value={form.policy_expiry_date} onChange={(e) => setForm({ ...form, policy_expiry_date: e.target.value })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">Current IDV (INR)</label>
            <input type="number" value={form.current_idv_inr} onChange={(e) => setForm({ ...form, current_idv_inr: Number(e.target.value) })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">Ex-Showroom (INR)</label>
            <input type="number" value={form.ex_showroom_price_inr} onChange={(e) => setForm({ ...form, ex_showroom_price_inr: Number(e.target.value) })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="text-xs text-slate-600">GR-27 NCB %</label>
            <select value={form.current_ncb_pct} onChange={(e) => setForm({ ...form, current_ncb_pct: Number(e.target.value) as PolicyCreate['current_ncb_pct'] })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs">
              {[0, 20, 25, 35, 45, 50].map((v) => <option key={v} value={v}>{v}%</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-600">RTO Zone</label>
            <select value={form.rto_zone} onChange={(e) => setForm({ ...form, rto_zone: e.target.value as 'ZONE_A' | 'ZONE_B' })} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs">
              <option value="ZONE_A">Zone A (Metro)</option>
              <option value="ZONE_B">Zone B (Rest of India)</option>
            </select>
          </div>
          <div className="col-span-full flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setShowCreate(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs">Cancel</button>
            <button type="submit" disabled={busy} className="rounded-lg bg-brand-700 px-4 py-1.5 text-xs font-semibold text-white">{busy ? 'Saving…' : 'Create Policy'}</button>
          </div>
        </form>
      )}

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-3">Policy #</th>
                <th className="px-4 py-3">Owner</th>
                <th className="px-4 py-3">Vehicle</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">IDV (INR)</th>
                <th className="px-4 py-3">NCB</th>
                <th className="px-4 py-3">Period</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {policies.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-500">No policies found.</td></tr>
              ) : (
                policies.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <Link to={`/policies/${p.id}`} className="font-mono font-semibold text-brand-700 hover:underline">
                        {p.policy_number}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-slate-800">{p.owner_name}</td>
                    <td className="px-4 py-3 text-slate-700">
                      {p.make} {p.model} <span className="text-slate-400">({p.vehicle_category === 'PRIVATE_CAR' ? 'Car' : '2W'})</span>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{p.policy_type}</td>
                    <td className="tabular-nums px-4 py-3 font-medium">₹{p.current_idv_inr.toLocaleString('en-IN')}</td>
                    <td className="tabular-nums px-4 py-3">{p.current_ncb_pct}%</td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                      {p.policy_start_date} → {p.policy_expiry_date}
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

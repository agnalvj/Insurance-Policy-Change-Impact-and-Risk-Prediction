import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Lock, Mail, Shield } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';
import { ApiError } from '../services/apiClient';

const DEMO_ACCOUNTS = [
  { role: 'Policy Admin', email: 'policy.admin@motorrisk.in', pass: 'MotorAdmin@123' },
  { role: 'Underwriter', email: 'underwriter@motorrisk.in', pass: 'MotorUW@123' },
  { role: 'Auditor / Manager', email: 'auditor.manager@motorrisk.in', pass: 'MotorAudit@123' },
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sign in. Confirm backend is running.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-2xl bg-white shadow-xl md:grid-cols-2">
        {/* Left brand panel */}
        <div className="flex flex-col justify-between bg-brand-900 p-8 text-white">
          <div>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600">
                <Shield className="h-6 w-6" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-wide">Motor Amendment Risk</h1>
                <p className="text-xs text-blue-200">Policy Change Risk Prediction</p>
              </div>
            </div>
            <h2 className="mt-8 text-2xl font-semibold leading-snug">
              Evidence-based ML risk scoring for Indian motor policy amendments.
            </h2>
            <p className="mt-3 text-sm text-blue-100/80">
              Combines calibrated XGBoost risk estimation, SHAP factor attribution, and deterministic Indian Motor Tariff rule checks inside an audited underwriter workflow.
            </p>
          </div>
          <p className="mt-8 text-xs text-blue-200/80">
            Internal enterprise access only. Public self-registration is disabled.
          </p>
        </div>

        {/* Right login form */}
        <div className="p-8">
          <h3 className="text-xl font-bold text-slate-900">Sign In</h3>
          <p className="mt-1 text-sm text-slate-500">Enter your corporate credentials to continue.</p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {error}
              </div>
            )}
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Email</label>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-brand-600 focus:outline-none focus:ring-1 focus:ring-brand-600"
                  placeholder="name@motorrisk.in"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Password</label>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-brand-600 focus:outline-none focus:ring-1 focus:ring-brand-600"
                  placeholder="••••••••"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-brand-700 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-800 disabled:opacity-60"
            >
              {submitting ? 'Signing in…' : 'Sign In'}
            </button>
          </form>

          <div className="mt-4 text-right">
            <Link to="/reset-password" className="text-xs font-medium text-brand-700 hover:underline">
              Forgot password?
            </Link>
          </div>

          <div className="mt-6 border-t border-slate-100 pt-4">
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              Local Demo Accounts (click to prefill)
            </p>
            <div className="grid gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pass);
                  }}
                  className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-1.5 text-left text-xs transition hover:bg-slate-50"
                >
                  <span className="font-medium text-slate-800">{acc.role}</span>
                  <span className="font-mono text-[11px] text-slate-500">{acc.email}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

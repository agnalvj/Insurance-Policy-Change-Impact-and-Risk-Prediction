import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { KeyRound } from 'lucide-react';
import { ApiError, authApi } from '../services/apiClient';

export function PasswordResetPage() {
  const [step, setStep] = useState<'request' | 'confirm'>('request');
  const [email, setEmail] = useState('');
  const [token, setToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleRequest = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await authApi.requestReset(email);
      setMessage(res.message);
      if (res.dev_reset_token) {
        setToken(res.dev_reset_token);
      }
      setStep('confirm');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to request reset.');
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await authApi.confirmReset(token, newPassword);
      setMessage(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to reset password.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-lg">
        <div className="flex items-center gap-2.5 text-brand-800">
          <KeyRound className="h-5 w-5" />
          <h1 className="text-lg font-bold">Password Reset</h1>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Single-use expiring tokens are hashed in the database.
        </p>

        {error && <div className="mt-4 rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}
        {message && <div className="mt-4 rounded-lg bg-emerald-50 p-3 text-xs text-emerald-800">{message}</div>}

        {step === 'request' ? (
          <form onSubmit={handleRequest} className="mt-5 space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Account Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="name@motorrisk.in"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg bg-brand-700 py-2 text-sm font-semibold text-white hover:bg-brand-800"
            >
              {busy ? 'Issuing token…' : 'Request Reset Token'}
            </button>
          </form>
        ) : (
          <form onSubmit={handleConfirm} className="mt-5 space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Reset Token</label>
              <input
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">New Password (min 8 chars)</label>
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg bg-brand-700 py-2 text-sm font-semibold text-white hover:bg-brand-800"
            >
              {busy ? 'Updating…' : 'Confirm New Password'}
            </button>
          </form>
        )}

        <div className="mt-6 text-center">
          <Link to="/login" className="text-xs font-medium text-brand-700 hover:underline">
            Back to Sign In
          </Link>
        </div>
      </div>
    </div>
  );
}

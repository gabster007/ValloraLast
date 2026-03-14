import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { isAuthConfigured, signInEmailPassword, signUpEmailPassword } from '../lib/auth';

export default function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    const result =
      mode === 'signin'
        ? await signInEmailPassword(email, password)
        : await signUpEmailPassword(name, email, password);
    setLoading(false);
    if (!result.ok) {
      setError(`${mode === 'signin' ? 'Login' : 'Sign up'} failed: ${result.error || 'Check Appwrite config.'}`);
      return;
    }
    navigate('/competition', { replace: true });
  }

  return (
    <div className="mx-auto max-w-md rounded-xl border border-slate-800 bg-panel p-6">
      <h2 className="text-xl font-semibold">Login</h2>
      {!isAuthConfigured() ? <p className="mt-2 text-sm text-amber-300">Appwrite env not configured (`VITE_APPWRITE_ENDPOINT`, `VITE_APPWRITE_PROJECT_ID`).</p> : null}
      <form onSubmit={onSubmit} className="mt-4 space-y-3">
        {mode === 'signup' ? (
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="name" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" required />
        ) : null}
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="email" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" required />
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="password" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" required />
        <button type="submit" disabled={loading || !isAuthConfigured()} className="w-full rounded-lg border border-slate-700 px-3 py-2 text-sm disabled:opacity-50">
          {loading ? (mode === 'signin' ? 'Signing in...' : 'Creating account...') : mode === 'signin' ? 'Sign In' : 'Sign Up'}
        </button>
      </form>
      <button
        type="button"
        onClick={() => setMode((m) => (m === 'signin' ? 'signup' : 'signin'))}
        className="mt-3 text-xs text-sky-300 underline"
      >
        {mode === 'signin' ? 'Need an account? Sign up' : 'Already have an account? Sign in'}
      </button>
      {error ? <p className="mt-2 text-xs text-rose-300">{error}</p> : null}
    </div>
  );
}

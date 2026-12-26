import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { HardHat, Loader2, ShieldCheck } from 'lucide-react';
import { Alert } from '../components/ui/EmptyState';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../lib/errors';
import './LoginPage.css';

export function LoginPage() {
  const { user, login, sessionNotice, clearSessionNotice } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = (location.state as { from?: string } | null)?.from || '/';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (user) {
    return <Navigate to={redirectTo} replace />;
  }

  const handleSubmit = async (evt: FormEvent) => {
    evt.preventDefault();
    setError(null);
    clearSessionNotice();
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(extractErrorMessage(err, 'Invalid email or password.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="login-page">
      <section className="login-card" aria-label="Sign in">
        <div className="login-brand">
          <div className="login-brand-icon" aria-hidden="true">
            <HardHat size={24} strokeWidth={2.2} />
          </div>
          <div>
            <h1 className="login-brand-title">SafeSite AI</h1>
            <div className="login-brand-subtitle">
              Construction Site Safety Monitoring Console
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          {sessionNotice && <Alert tone="warning">{sessionNotice}</Alert>}
          {error && <Alert tone="error">{error}</Alert>}

          <div className="login-field">
            <label htmlFor="login-email" className="login-label">
              Email address
            </label>
            <input
              id="login-email"
              type="email"
              className="login-input"
              autoComplete="email"
              placeholder="name@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div className="login-field">
            <label htmlFor="login-password" className="login-label">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              className="login-input"
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button type="submit" className="login-submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="login-spinner" aria-hidden="true" />}
            {submitting ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        <div className="login-register-row">
          Need a supervisor account? <Link to="/register">Create account</Link>
        </div>

        <div className="login-security-note">
          <ShieldCheck size={16} className="login-security-icon" aria-hidden="true" />
          <span>
            Passwords are never stored in browser storage. Sessions expire automatically.
          </span>
        </div>
      </section>
    </main>
  );
}

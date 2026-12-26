import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { HardHat, ShieldCheck } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Alert } from '../components/ui/EmptyState';
import { ThemeSwitcher } from '../components/ui/ThemeSwitcher';
import { useToast } from '../components/ui/Toast';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../lib/errors';

export function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [department, setDepartment] = useState('');
  const [phone, setPhone] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (user) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (evt: FormEvent) => {
    evt.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    setSubmitting(true);
    try {
      await register({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        department: department.trim() || null,
        phone: phone.trim() || null,
      });
      toast.push('Supervisor account created. Please sign in.', 'success');
      navigate('/login', { replace: true });
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to create account.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <section className="auth-hero">
        <div className="row-wrap">
          <div className="brand-mark">
            <HardHat size={22} />
          </div>
          <div>
            <div className="brand-name" style={{ fontSize: 19 }}>
              SafeSite AI
            </div>
            <div className="brand-sub">Supervisor Onboarding</div>
          </div>
        </div>

        <div>
          <h1 className="auth-hero-title">
            Register as a <span>Site Supervisor.</span>
          </h1>
          <p className="auth-hero-sub">
            Public registration creates a standard Supervisor account. An Administrator can assign
            cameras, safety zones, and elevated permissions after onboarding.
          </p>
          <div className="auth-features">
            <div className="auth-feature">
              <ShieldCheck size={18} />
              <span>Privilege escalation is blocked server-side (always SUPERVISOR)</span>
            </div>
          </div>
        </div>

        <div style={{ fontSize: 12, color: '#64748b' }}>
          Need Administrator access? Ask your existing site Admin to update your role.
        </div>
      </section>

      <section className="auth-form-panel">
        <div className="auth-theme-toggle">
          <ThemeSwitcher />
        </div>
        <div className="auth-card">
          <div className="hazard-bar" />
          <div className="auth-card-body">
            <h2 className="auth-card-title">Create Supervisor Account</h2>
            <p className="auth-card-sub">All new accounts start with the SUPERVISOR role.</p>

            <form onSubmit={handleSubmit} className="stack-md" style={{ marginTop: 20 }}>
              {error && <Alert tone="error">{error}</Alert>}

              <div className="form-field">
                <label htmlFor="reg-name" className="form-label">
                  Full name
                </label>
                <input
                  id="reg-name"
                  className="form-input"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  minLength={2}
                  required
                  placeholder="Jordan Patel"
                />
              </div>

              <div className="form-field">
                <label htmlFor="reg-email" className="form-label">
                  Email address
                </label>
                <input
                  id="reg-email"
                  type="email"
                  className="form-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  placeholder="jordan@company.com"
                />
              </div>

              <div className="form-field">
                <label htmlFor="reg-password" className="form-label">
                  Password
                </label>
                <input
                  id="reg-password"
                  type="password"
                  className="form-input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={8}
                  required
                  placeholder="Minimum 8 characters"
                />
              </div>

              <div className="form-grid">
                <div className="form-field">
                  <label htmlFor="reg-dept" className="form-label">
                    Department (optional)
                  </label>
                  <input
                    id="reg-dept"
                    className="form-input"
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                    placeholder="Tower A Safety"
                  />
                </div>
                <div className="form-field">
                  <label htmlFor="reg-phone" className="form-label">
                    Phone (optional)
                  </label>
                  <input
                    id="reg-phone"
                    className="form-input"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+1-555-0100"
                  />
                </div>
              </div>

              <Button type="submit" size="lg" fullWidth loading={submitting}>
                Create Account
              </Button>
            </form>

            <div className="auth-footer">
              Already have an account? <Link to="/login">Sign in</Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

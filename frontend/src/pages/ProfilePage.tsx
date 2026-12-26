import { useEffect, useState, type FormEvent } from 'react';
import { KeyRound, Save, Shield, UserCircle2 } from 'lucide-react';
import * as authApi from '../api/auth';
import * as usersApi from '../api/users';
import { StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Alert } from '../components/ui/EmptyState';
import { useToast } from '../components/ui/Toast';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../lib/errors';
import { formatDateTime } from '../lib/format';

export function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const toast = useToast();

  const [fullName, setFullName] = useState(user?.full_name ?? '');
  const [department, setDepartment] = useState(user?.department ?? '');
  const [phone, setPhone] = useState(user?.phone ?? '');
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [savingPassword, setSavingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  useEffect(() => {
    setFullName(user?.full_name ?? '');
    setDepartment(user?.department ?? '');
    setPhone(user?.phone ?? '');
  }, [user]);

  const handleProfileSave = async (evt: FormEvent) => {
    evt.preventDefault();
    setProfileError(null);
    setSavingProfile(true);
    try {
      await usersApi.updateMyProfile({
        full_name: fullName.trim(),
        department: department.trim() || null,
        phone: phone.trim() || null,
      });
      await refreshUser();
      toast.push('Profile details updated.', 'success');
    } catch (err) {
      setProfileError(extractErrorMessage(err, 'Failed to update profile.'));
    } finally {
      setSavingProfile(false);
    }
  };

  const handlePasswordChange = async (evt: FormEvent) => {
    evt.preventDefault();
    setPasswordError(null);
    if (newPassword.length < 8) {
      setPasswordError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError('New password and confirmation do not match.');
      return;
    }
    setSavingPassword(true);
    try {
      await authApi.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      toast.push('Password changed successfully.', 'success');
    } catch (err) {
      setPasswordError(extractErrorMessage(err, 'Failed to change password.'));
    } finally {
      setSavingPassword(false);
    }
  };

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">My Profile</h1>
          <p className="page-subtitle">
            Review your account metadata, update contact information, or rotate your password.
          </p>
        </div>
      </div>

      <div className="grid-asymmetric">
        <Card
          title={
            <>
              <UserCircle2 size={17} /> Personal Information
            </>
          }
          subtitle="Updates saved via PATCH /api/v1/users/me"
        >
          <form onSubmit={handleProfileSave} className="stack-md">
            {profileError && <Alert tone="error">{profileError}</Alert>}

            <div className="form-field">
              <label htmlFor="profile-email" className="form-label">
                Email address (read-only)
              </label>
              <input
                id="profile-email"
                className="form-input"
                value={user?.email ?? ''}
                disabled
              />
            </div>

            <div className="form-field">
              <label htmlFor="profile-name" className="form-label">
                Full name
              </label>
              <input
                id="profile-name"
                className="form-input"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>

            <div className="grid-2">
              <div className="form-field">
                <label htmlFor="profile-dept" className="form-label">
                  Department
                </label>
                <input
                  id="profile-dept"
                  className="form-input"
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                  placeholder="Site Operations"
                />
              </div>
              <div className="form-field">
                <label htmlFor="profile-phone" className="form-label">
                  Phone
                </label>
                <input
                  id="profile-phone"
                  className="form-input"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+1-555-0100"
                />
              </div>
            </div>

            <div className="row-wrap">
              <Button type="submit" loading={savingProfile}>
                <Save size={14} /> Save Profile
              </Button>
            </div>
          </form>
        </Card>

        <Card
          title={
            <>
              <Shield size={17} /> Account Summary
            </>
          }
          subtitle="Server-verified role & timestamps"
        >
          <div className="stack-md">
            <div className="kv-item">
              <div className="kv-label">Assigned Role</div>
              <div className="kv-value" style={{ marginTop: 4 }}>
                <StatusBadge status={user?.role ?? 'UNKNOWN'} />
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">Account Status</div>
              <div className="kv-value" style={{ marginTop: 4 }}>
                <StatusBadge status={user?.is_active ? 'ACTIVE' : 'INACTIVE'} />
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">User ID</div>
              <div className="kv-value mono" style={{ fontSize: 12 }}>
                {user?.id ?? '—'}
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">Created</div>
              <div className="kv-value" style={{ fontSize: 13 }}>
                {formatDateTime(user?.created_at)}
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">Last Login</div>
              <div className="kv-value" style={{ fontSize: 13 }}>
                {formatDateTime(user?.last_login_at)}
              </div>
            </div>
          </div>
        </Card>
      </div>

      <Card
        title={
          <>
            <KeyRound size={17} /> Change Password
          </>
        }
        subtitle="Uses Argon2id verification via POST /api/v1/auth/change-password"
      >
        <form onSubmit={handlePasswordChange} className="stack-md" style={{ maxWidth: 640 }}>
          {passwordError && <Alert tone="error">{passwordError}</Alert>}

          <div className="form-field">
            <label htmlFor="pw-current" className="form-label">
              Current password
            </label>
            <input
              id="pw-current"
              type="password"
              className="form-input"
              autoComplete="current-password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
          </div>

          <div className="grid-2">
            <div className="form-field">
              <label htmlFor="pw-new" className="form-label">
                New password
              </label>
              <input
                id="pw-new"
                type="password"
                className="form-input"
                autoComplete="new-password"
                minLength={8}
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Minimum 8 characters"
              />
            </div>
            <div className="form-field">
              <label htmlFor="pw-confirm" className="form-label">
                Confirm new password
              </label>
              <input
                id="pw-confirm"
                type="password"
                className="form-input"
                autoComplete="new-password"
                minLength={8}
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
            </div>
          </div>

          <div className="row-wrap">
            <Button type="submit" variant="navy" loading={savingPassword}>
              <KeyRound size={14} /> Update Password
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

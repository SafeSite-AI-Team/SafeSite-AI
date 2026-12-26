import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Edit3,
  Plus,
  RefreshCw,
  Shield,
  Trash2,
  UserCheck,
  UserX,
  Users,
} from 'lucide-react';
import * as usersApi from '../api/users';
import { Badge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, Pagination, type ColumnDef } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { Modal } from '../components/ui/Modal';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../lib/errors';
import { formatDateTime } from '../lib/format';
import type { UserResponse, UserRole } from '../types/api';

const PAGE_SIZE = 10;

export function UsersPage() {
  const { user: currentUser } = useAuth();
  const toast = useToast();

  const [items, setItems] = useState<UserResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);

  const [searchInput, setSearchInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<'' | UserRole>('');
  const [activeFilter, setActiveFilter] = useState<'' | 'true' | 'false'>('');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Dialog states
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<UserResponse | null>(null);
  const [deleting, setDeleting] = useState<UserResponse | null>(null);
  const [hardDelete, setHardDelete] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Create supervisor form
  const [createFullName, setCreateFullName] = useState('');
  const [createEmail, setCreateEmail] = useState('');
  const [createPassword, setCreatePassword] = useState('');
  const [createDept, setCreateDept] = useState('');
  const [createPhone, setCreatePhone] = useState('');

  // Edit user form
  const [editFullName, setEditFullName] = useState('');
  const [editDept, setEditDept] = useState('');
  const [editPhone, setEditPhone] = useState('');

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await usersApi.listUsers({
        page,
        page_size: PAGE_SIZE,
        role: roleFilter || undefined,
        is_active: activeFilter === '' ? undefined : activeFilter === 'true',
        search: searchQuery || undefined,
      });
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load users.'));
    } finally {
      setLoading(false);
    }
  }, [page, roleFilter, activeFilter, searchQuery]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleSearchSubmit = (evt: FormEvent) => {
    evt.preventDefault();
    setPage(1);
    setSearchQuery(searchInput.trim());
  };

  const openCreateModal = () => {
    setCreateFullName('');
    setCreateEmail('');
    setCreatePassword('');
    setCreateDept('');
    setCreatePhone('');
    setCreateOpen(true);
  };

  const openEditModal = (target: UserResponse) => {
    setEditFullName(target.full_name);
    setEditDept(target.department ?? '');
    setEditPhone(target.phone ?? '');
    setEditing(target);
  };

  const handleCreate = async (evt: FormEvent) => {
    evt.preventDefault();
    if (createPassword.length < 8) {
      toast.push('Temporary password must be at least 8 characters.', 'error');
      return;
    }
    setSubmitting(true);
    try {
      await usersApi.createSupervisor({
        full_name: createFullName.trim(),
        email: createEmail.trim(),
        password: createPassword,
        department: createDept.trim() || null,
        phone: createPhone.trim() || null,
      });
      toast.push('Supervisor account created.', 'success');
      setCreateOpen(false);
      void loadUsers();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to create supervisor account.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleEdit = async (evt: FormEvent) => {
    if (!editing) return;
    evt.preventDefault();
    setSubmitting(true);
    try {
      await usersApi.updateUser(editing.id, {
        full_name: editFullName.trim(),
        department: editDept.trim() || null,
        phone: editPhone.trim() || null,
      });
      toast.push(`Updated profile for ${editing.email}.`, 'success');
      setEditing(null);
      void loadUsers();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to update user details.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRoleChange = async (target: UserResponse, nextRole: UserRole) => {
    if (target.role === nextRole) return;
    try {
      await usersApi.changeUserRole(target.id, nextRole);
      toast.push(`Updated ${target.email} role to ${nextRole}.`, 'success');
      void loadUsers();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Unable to change user role.'), 'error');
    }
  };

  const handleToggleActive = async (target: UserResponse) => {
    const nextState = !target.is_active;
    try {
      await usersApi.setUserStatus(target.id, nextState);
      toast.push(
        `${target.email} ${nextState ? 'reactivated' : 'deactivated'}.`,
        'success',
      );
      void loadUsers();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Unable to change account status.'), 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setSubmitting(true);
    try {
      await usersApi.deleteUser(deleting.id, hardDelete);
      toast.push(
        hardDelete
          ? `Permanently removed ${deleting.email}.`
          : `Deactivated ${deleting.email}.`,
        'success',
      );
      setDeleting(null);
      setHardDelete(false);
      void loadUsers();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to delete user.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const columns: ColumnDef<UserResponse>[] = [
    {
      key: 'user',
      header: 'User',
      render: (row) => {
        const isSelf = row.id === currentUser?.id;
        return (
          <div>
            <div className="row-wrap" style={{ gap: 6 }}>
              <strong style={{ color: 'var(--text-heading)' }}>{row.full_name}</strong>
              {isSelf && <Badge tone="info">You</Badge>}
            </div>
            <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{row.email}</div>
          </div>
        );
      },
    },
    {
      key: 'department',
      header: 'Department / Phone',
      render: (row) => (
        <div>
          <div>{row.department || '—'}</div>
          {row.phone && (
            <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>{row.phone}</div>
          )}
        </div>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      render: (row) => {
        const isSelf = row.id === currentUser?.id;
        return (
          <select
            aria-label={`Role for ${row.email}`}
            className="form-select"
            style={{ padding: '5px 8px', fontSize: 12, width: 132 }}
            value={row.role}
            disabled={isSelf}
            title={isSelf ? 'You cannot change your own role here.' : 'Change account role'}
            onChange={(e) => void handleRoleChange(row, e.target.value as UserRole)}
          >
            <option value="ADMIN">ADMIN</option>
            <option value="SUPERVISOR">SUPERVISOR</option>
          </select>
        );
      },
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => <StatusBadge status={row.is_active ? 'ACTIVE' : 'INACTIVE'} />,
    },
    {
      key: 'last_login_at',
      header: 'Last Login',
      render: (row) => formatDateTime(row.last_login_at),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => {
        const isSelf = row.id === currentUser?.id;
        return (
          <div className="row-wrap" style={{ gap: 6 }}>
            <Button
              variant="secondary"
              size="sm"
              aria-label={`Edit ${row.email}`}
              onClick={() => openEditModal(row)}
            >
              <Edit3 size={13} /> Edit
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={isSelf}
              title={isSelf ? 'You cannot deactivate your own account.' : undefined}
              onClick={() => void handleToggleActive(row)}
            >
              {row.is_active ? <UserX size={13} /> : <UserCheck size={13} />}
              {row.is_active ? 'Deactivate' : 'Activate'}
            </Button>
            <Button
              variant="danger"
              size="sm"
              disabled={isSelf}
              aria-label={`Delete ${row.email}`}
              onClick={() => {
                setHardDelete(false);
                setDeleting(row);
              }}
            >
              <Trash2 size={13} />
            </Button>
          </div>
        );
      },
    },
  ];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Users &amp; Roles</h1>
          <p className="page-subtitle">
            Administrator-only management of Supervisor accounts, RBAC roles, and account lifecycle.
          </p>
        </div>
        <div className="page-actions">
          <Button variant="secondary" size="sm" onClick={() => void loadUsers()}>
            <RefreshCw size={14} /> Refresh
          </Button>
          <Button size="sm" onClick={openCreateModal}>
            <Plus size={14} /> Add Supervisor
          </Button>
        </div>
      </div>

      <Alert tone="info">
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <Shield size={15} /> Self-demotion, self-deactivation, and self-deletion controls are
          disabled to prevent accidental administrator lockout. Backend RBAC enforces all
          restrictions server-side.
        </span>
      </Alert>

      {error && <Alert tone="error">{error}</Alert>}

      <Card
        title={
          <>
            <Users size={16} /> Registered Accounts ({total})
          </>
        }
        actions={
          <form onSubmit={handleSearchSubmit} className="row-wrap" style={{ gap: 8 }}>
            <input
              className="form-input"
              style={{ width: 210, padding: '7px 10px', fontSize: 13 }}
              placeholder="Search name or email…"
              aria-label="Search users"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
            <select
              className="form-select"
              style={{ width: 136, padding: '7px 10px', fontSize: 13 }}
              aria-label="Filter by role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value as '' | UserRole);
                setPage(1);
              }}
            >
              <option value="">All roles</option>
              <option value="ADMIN">ADMIN</option>
              <option value="SUPERVISOR">SUPERVISOR</option>
            </select>
            <select
              className="form-select"
              style={{ width: 136, padding: '7px 10px', fontSize: 13 }}
              aria-label="Filter by status"
              value={activeFilter}
              onChange={(e) => {
                setActiveFilter(e.target.value as '' | 'true' | 'false');
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              <option value="true">Active</option>
              <option value="false">Inactive</option>
            </select>
            <Button type="submit" variant="secondary" size="sm">
              Search
            </Button>
          </form>
        }
        flush
      >
        {loading ? (
          <PageLoader label="Loading users…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.id}
              empty={
                <EmptyState
                  icon={<Users size={22} />}
                  title="No users match your filters"
                  description="Adjust your search query or create a new supervisor account."
                />
              }
            />
            <Pagination
              page={page}
              pages={pages}
              total={total}
              pageSize={PAGE_SIZE}
              onPageChange={setPage}
            />
          </>
        )}
      </Card>

      <Modal
        open={createOpen}
        title="Create Supervisor Account"
        onClose={() => setCreateOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" form="create-supervisor-form" loading={submitting}>
              Create Supervisor
            </Button>
          </>
        }
      >
        <form id="create-supervisor-form" onSubmit={handleCreate} className="stack-md">
          <div className="form-field">
            <label htmlFor="sup-name" className="form-label">
              Full name
            </label>
            <input
              id="sup-name"
              className="form-input"
              required
              minLength={2}
              value={createFullName}
              onChange={(e) => setCreateFullName(e.target.value)}
              placeholder="Morgan Lee"
            />
          </div>
          <div className="form-field">
            <label htmlFor="sup-email" className="form-label">
              Email address
            </label>
            <input
              id="sup-email"
              type="email"
              className="form-input"
              required
              value={createEmail}
              onChange={(e) => setCreateEmail(e.target.value)}
              placeholder="morgan@company.com"
            />
          </div>
          <div className="form-field">
            <label htmlFor="sup-password" className="form-label">
              Temporary password
            </label>
            <input
              id="sup-password"
              type="password"
              className="form-input"
              required
              minLength={8}
              value={createPassword}
              onChange={(e) => setCreatePassword(e.target.value)}
              placeholder="Minimum 8 characters"
            />
          </div>
          <div className="grid-2">
            <div className="form-field">
              <label htmlFor="sup-dept" className="form-label">
                Department (optional)
              </label>
              <input
                id="sup-dept"
                className="form-input"
                value={createDept}
                onChange={(e) => setCreateDept(e.target.value)}
                placeholder="Zone B Safety"
              />
            </div>
            <div className="form-field">
              <label htmlFor="sup-phone" className="form-label">
                Phone (optional)
              </label>
              <input
                id="sup-phone"
                className="form-input"
                value={createPhone}
                onChange={(e) => setCreatePhone(e.target.value)}
                placeholder="+1-555-0142"
              />
            </div>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(editing)}
        title={`Edit User — ${editing?.email ?? ''}`}
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditing(null)}>
              Cancel
            </Button>
            <Button type="submit" form="edit-user-form" loading={submitting}>
              Save Changes
            </Button>
          </>
        }
      >
        <form id="edit-user-form" onSubmit={handleEdit} className="stack-md">
          <div className="form-field">
            <label htmlFor="edit-user-name" className="form-label">
              Full name
            </label>
            <input
              id="edit-user-name"
              className="form-input"
              required
              minLength={2}
              value={editFullName}
              onChange={(e) => setEditFullName(e.target.value)}
            />
          </div>
          <div className="grid-2">
            <div className="form-field">
              <label htmlFor="edit-user-dept" className="form-label">
                Department
              </label>
              <input
                id="edit-user-dept"
                className="form-input"
                value={editDept}
                onChange={(e) => setEditDept(e.target.value)}
              />
            </div>
            <div className="form-field">
              <label htmlFor="edit-user-phone" className="form-label">
                Phone
              </label>
              <input
                id="edit-user-phone"
                className="form-input"
                value={editPhone}
                onChange={(e) => setEditPhone(e.target.value)}
              />
            </div>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(deleting)}
        title="Remove User Account"
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" loading={submitting} onClick={() => void handleDelete()}>
              {hardDelete ? 'Permanently Delete' : 'Deactivate Account'}
            </Button>
          </>
        }
      >
        <div className="stack-md">
          <p style={{ color: 'var(--text-secondary)' }}>
            You are about to remove <strong>{deleting?.full_name}</strong> (
            <span className="mono">{deleting?.email}</span>).
          </p>
          <label className="row-wrap" style={{ gap: 8, cursor: 'pointer', fontSize: 13 }}>
            <input
              type="checkbox"
              checked={hardDelete}
              onChange={(e) => setHardDelete(e.target.checked)}
            />
            <span>
              Permanently delete record (<code>hard_delete=true</code>) instead of soft deactivation
            </span>
          </label>
          {hardDelete && (
            <Alert tone="warning">
              Permanent deletion cannot be undone. Historical audit references may remain.
            </Alert>
          )}
        </div>
      </Modal>
    </div>
  );
}

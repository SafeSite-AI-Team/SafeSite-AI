import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Camera,
  Edit3,
  Eye,
  Plus,
  RefreshCw,
  Shield,
  Trash2,
  UserCheck,
} from 'lucide-react';
import * as camerasApi from '../api/cameras';
import * as usersApi from '../api/users';
import { StatusBadge } from '../components/ui/Badge';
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
import type {
  CameraResponse,
  CameraStatus,
  CameraType,
  UserResponse,
} from '../types/api';

const CAMERA_TYPES: CameraType[] = ['RTSP', 'HTTP', 'WEBCAM', 'VIDEO_FILE'];
const CAMERA_STATUSES: CameraStatus[] = ['UNKNOWN', 'ONLINE', 'OFFLINE', 'MAINTENANCE', 'INACTIVE'];

export function CamerasPage() {
  const { isAdmin } = useAuth();
  const toast = useToast();

  const [items, setItems] = useState<CameraResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [typeFilter, setTypeFilter] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [supervisors, setSupervisors] = useState<UserResponse[]>([]);

  // Dialog states
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<CameraResponse | null>(null);
  const [viewing, setViewing] = useState<CameraResponse | null>(null);
  const [assigning, setAssigning] = useState<CameraResponse | null>(null);
  const [deleting, setDeleting] = useState<CameraResponse | null>(null);
  const [hardDelete, setHardDelete] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Create/Edit form state
  const [formCameraId, setFormCameraId] = useState('');
  const [formName, setFormName] = useState('');
  const [formLocation, setFormLocation] = useState('');
  const [formDescription, setFormDescription] = useState('');
  const [formType, setFormType] = useState<CameraType>('RTSP');
  const [formStreamUrl, setFormStreamUrl] = useState('');
  const [formStatus, setFormStatus] = useState<CameraStatus>('UNKNOWN');
  const [formSupIds, setFormSupIds] = useState<string[]>([]);

  const loadCameras = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await camerasApi.listCameras({
        page,
        page_size: 10,
        status: (statusFilter || undefined) as CameraStatus | undefined,
        camera_type: (typeFilter || undefined) as CameraType | undefined,
      });
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load cameras.'));
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, typeFilter]);

  useEffect(() => {
    void loadCameras();
  }, [loadCameras]);

  useEffect(() => {
    if (!isAdmin) return;
    usersApi
      .listUsers({ role: 'SUPERVISOR', page: 1, page_size: 100 })
      .then((res) => setSupervisors(res.items))
      .catch(() => {});
  }, [isAdmin]);

  const openCreate = () => {
    setFormCameraId('');
    setFormName('');
    setFormLocation('');
    setFormDescription('');
    setFormType('RTSP');
    setFormStreamUrl('');
    setFormStatus('UNKNOWN');
    setFormSupIds([]);
    setCreateOpen(true);
  };

  const openEdit = (cam: CameraResponse) => {
    setFormCameraId(cam.camera_id);
    setFormName(cam.camera_name);
    setFormLocation(cam.location);
    setFormDescription(cam.description ?? '');
    setFormType(cam.camera_type);
    setFormStreamUrl('');
    setEditing(cam);
  };

  const openAssign = (cam: CameraResponse) => {
    setFormSupIds([...cam.assigned_supervisor_ids]);
    setAssigning(cam);
  };

  const handleCreate = async (evt: FormEvent) => {
    evt.preventDefault();
    setSubmitting(true);
    try {
      await camerasApi.createCamera({
        camera_id: formCameraId.trim(),
        camera_name: formName.trim(),
        location: formLocation.trim(),
        description: formDescription.trim() || null,
        camera_type: formType,
        stream_url: formStreamUrl.trim() || null,
        status: formStatus,
        assigned_supervisor_ids: formSupIds,
      });
      toast.push(`Camera ${formCameraId.trim()} registered.`, 'success');
      setCreateOpen(false);
      void loadCameras();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to register camera.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpdate = async (evt: FormEvent) => {
    evt.preventDefault();
    if (!editing) return;
    setSubmitting(true);
    try {
      const payload: Record<string, unknown> = {
        camera_name: formName.trim(),
        location: formLocation.trim(),
        description: formDescription.trim() || null,
        camera_type: formType,
      };
      if (formStreamUrl.trim()) {
        payload.stream_url = formStreamUrl.trim();
      }
      await camerasApi.updateCamera(editing.camera_id, payload);
      toast.push(`Camera ${editing.camera_id} updated.`, 'success');
      setEditing(null);
      void loadCameras();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to update camera.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleStatusChange = async (cameraId: string, nextStatus: CameraStatus) => {
    try {
      await camerasApi.updateCameraStatus(cameraId, nextStatus);
      toast.push(`Camera ${cameraId} set to ${nextStatus}.`, 'success');
      void loadCameras();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to update camera status.'), 'error');
    }
  };

  const handleAssignSubmit = async () => {
    if (!assigning) return;
    setSubmitting(true);
    try {
      await camerasApi.assignCameraSupervisors(assigning.camera_id, formSupIds);
      toast.push(`Updated supervisors for ${assigning.camera_id}.`, 'success');
      setAssigning(null);
      void loadCameras();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to update assignments.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setSubmitting(true);
    try {
      const res = await camerasApi.deleteCamera(deleting.camera_id, hardDelete);
      toast.push(res.message, 'success');
      setDeleting(null);
      setHardDelete(false);
      void loadCameras();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to delete camera.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const toggleSupervisor = (id: string) => {
    setFormSupIds((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  };

  const columns: ColumnDef<CameraResponse>[] = [
    {
      key: 'camera_id',
      header: 'Camera ID',
      render: (row) => <span className="mono" style={{ fontWeight: 700 }}>{row.camera_id}</span>,
    },
    {
      key: 'camera_name',
      header: 'Camera & Location',
      render: (row) => (
        <div>
          <div style={{ fontWeight: 600 }}>{row.camera_name}</div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{row.location}</div>
        </div>
      ),
    },
    {
      key: 'camera_type',
      header: 'Type',
      render: (row) => <span className="badge badge-navy">{row.camera_type}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) =>
        isAdmin ? (
          <select
            aria-label={`Status for ${row.camera_id}`}
            className="form-select"
            style={{ padding: '5px 8px', fontSize: 12, width: 138 }}
            value={row.status}
            onChange={(e) => void handleStatusChange(row.camera_id, e.target.value as CameraStatus)}
          >
            {CAMERA_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        ) : (
          <StatusBadge status={row.status} />
        ),
    },
    {
      key: 'supervisors',
      header: 'Assigned',
      render: (row) => (
        <span style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
          {row.assigned_supervisor_ids.length} supervisor(s)
        </span>
      ),
    },
    {
      key: 'updated_at',
      header: 'Updated',
      render: (row) => formatDateTime(row.updated_at),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <div className="row-wrap" style={{ gap: 6 }}>
          <Button variant="ghost" size="sm" onClick={() => setViewing(row)} title="Details">
            <Eye size={14} />
          </Button>
          {isAdmin && (
            <>
              <Button variant="ghost" size="sm" onClick={() => openEdit(row)} title="Edit">
                <Edit3 size={14} />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => openAssign(row)}
                title="Assign supervisors"
              >
                <UserCheck size={14} />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setHardDelete(false);
                  setDeleting(row);
                }}
                title="Deactivate or delete"
                style={{ color: 'var(--danger-text)' }}
              >
                <Trash2 size={14} />
              </Button>
            </>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Cameras</h1>
          <p className="page-subtitle">
            {isAdmin
              ? 'Register and manage site cameras. Stream credentials are encrypted server-side and redacted in API responses.'
              : 'View construction-site cameras assigned to your supervisor account.'}
          </p>
        </div>
        <div className="page-actions">
          <Button variant="secondary" size="sm" onClick={() => void loadCameras()}>
            <RefreshCw size={14} /> Refresh
          </Button>
          {isAdmin && (
            <Button size="sm" onClick={openCreate}>
              <Plus size={14} /> Add Camera
            </Button>
          )}
        </div>
      </div>

      <Alert tone="info">
        Live RTSP stream probing is not implemented in the backend yet. Camera status defaults to{' '}
        <strong>UNKNOWN</strong> until updated by an Administrator.
      </Alert>

      {error && <Alert tone="error">{error}</Alert>}

      <Card
        title={
          <>
            <Camera size={16} /> Registered Cameras ({total})
          </>
        }
        actions={
          <div className="filters-bar">
            <select
              className="form-select"
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              {CAMERA_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
            <select
              className="form-select"
              aria-label="Filter by type"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All types</option>
              {CAMERA_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>
        }
        flush
      >
        {loading ? (
          <PageLoader label="Loading cameras…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.camera_id}
              empty={
                <EmptyState
                  icon={<Camera size={22} />}
                  title="No cameras found"
                  description={
                    isAdmin
                      ? 'Register your first construction-site camera to configure zones and upload videos.'
                      : 'No cameras are currently assigned to your account.'
                  }
                  action={
                    isAdmin ? (
                      <Button size="sm" onClick={openCreate}>
                        <Plus size={14} /> Add Camera
                      </Button>
                    ) : undefined
                  }
                />
              }
            />
            <Pagination
              page={page}
              pages={pages}
              total={total}
              pageSize={10}
              onPageChange={setPage}
            />
          </>
        )}
      </Card>

      {/* Create Camera Modal */}
      <Modal
        open={createOpen}
        title="Register Camera"
        onClose={() => setCreateOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" form="create-camera-form" loading={submitting}>
              Register Camera
            </Button>
          </>
        }
      >
        <form id="create-camera-form" onSubmit={handleCreate} className="form-grid">
          <div className="form-field">
            <label className="form-label" htmlFor="cam-id">
              Camera ID *
            </label>
            <input
              id="cam-id"
              className="form-input mono"
              placeholder="CAM-01"
              pattern="^[A-Za-z0-9_\-]+$"
              required
              value={formCameraId}
              onChange={(e) => setFormCameraId(e.target.value)}
            />
            <span className="form-hint">Letters, numbers, hyphens, underscores only.</span>
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="cam-name">
              Camera name *
            </label>
            <input
              id="cam-name"
              className="form-input"
              placeholder="North Gate Entrance"
              required
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
            />
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="cam-loc">
              Location *
            </label>
            <input
              id="cam-loc"
              className="form-input"
              placeholder="Tower A — Level 2"
              required
              value={formLocation}
              onChange={(e) => setFormLocation(e.target.value)}
            />
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="cam-type">
              Camera type
            </label>
            <select
              id="cam-type"
              className="form-select"
              value={formType}
              onChange={(e) => setFormType(e.target.value as CameraType)}
            >
              {CAMERA_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="cam-status">
              Initial status
            </label>
            <select
              id="cam-status"
              className="form-select"
              value={formStatus}
              onChange={(e) => setFormStatus(e.target.value as CameraStatus)}
            >
              {CAMERA_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="cam-url">
              Stream URL (optional)
            </label>
            <input
              id="cam-url"
              className="form-input mono"
              placeholder="rtsp://host:554/stream1"
              value={formStreamUrl}
              onChange={(e) => setFormStreamUrl(e.target.value)}
            />
          </div>
          <div className="form-field span-2">
            <label className="form-label" htmlFor="cam-desc">
              Description (optional)
            </label>
            <textarea
              id="cam-desc"
              className="form-textarea"
              value={formDescription}
              onChange={(e) => setFormDescription(e.target.value)}
              placeholder="Coverage area, mounting angle, or safety notes…"
            />
          </div>
          {supervisors.length > 0 && (
            <div className="form-field span-2">
              <span className="form-label">Assign supervisors (optional)</span>
              <div className="checklist">
                {supervisors.map((sup) => (
                  <label key={sup.id} className="checkbox-row">
                    <input
                      type="checkbox"
                      checked={formSupIds.includes(sup.id)}
                      onChange={() => toggleSupervisor(sup.id)}
                    />
                    <span>
                      <strong>{sup.full_name}</strong> ({sup.email})
                    </span>
                  </label>
                ))}
              </div>
            </div>
          )}
        </form>
      </Modal>

      {/* Edit Camera Modal */}
      <Modal
        open={Boolean(editing)}
        title={`Edit Camera ${editing?.camera_id ?? ''}`}
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditing(null)}>
              Cancel
            </Button>
            <Button type="submit" form="edit-camera-form" loading={submitting}>
              Save Changes
            </Button>
          </>
        }
      >
        <form id="edit-camera-form" onSubmit={handleUpdate} className="form-grid">
          <div className="form-field">
            <label className="form-label" htmlFor="edit-cam-name">
              Camera name
            </label>
            <input
              id="edit-cam-name"
              className="form-input"
              required
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
            />
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="edit-cam-loc">
              Location
            </label>
            <input
              id="edit-cam-loc"
              className="form-input"
              required
              value={formLocation}
              onChange={(e) => setFormLocation(e.target.value)}
            />
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="edit-cam-type">
              Type
            </label>
            <select
              id="edit-cam-type"
              className="form-select"
              value={formType}
              onChange={(e) => setFormType(e.target.value as CameraType)}
            >
              {CAMERA_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>
          <div className="form-field">
            <label className="form-label" htmlFor="edit-cam-url">
              Replace stream URL (optional)
            </label>
            <input
              id="edit-cam-url"
              className="form-input mono"
              placeholder="Leave blank to keep existing URL"
              value={formStreamUrl}
              onChange={(e) => setFormStreamUrl(e.target.value)}
            />
          </div>
          <div className="form-field span-2">
            <label className="form-label" htmlFor="edit-cam-desc">
              Description
            </label>
            <textarea
              id="edit-cam-desc"
              className="form-textarea"
              value={formDescription}
              onChange={(e) => setFormDescription(e.target.value)}
            />
          </div>
        </form>
      </Modal>

      {/* Camera Details Modal */}
      <Modal
        open={Boolean(viewing)}
        title={`Camera Details — ${viewing?.camera_id ?? ''}`}
        onClose={() => setViewing(null)}
        footer={
          <Button variant="secondary" onClick={() => setViewing(null)}>
            Close
          </Button>
        }
      >
        {viewing && (
          <div className="stack-md">
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-label">Camera ID</div>
                <div className="kv-value mono">{viewing.camera_id}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Status</div>
                <div className="kv-value">
                  <StatusBadge status={viewing.status} />
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Name</div>
                <div className="kv-value">{viewing.camera_name}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Location</div>
                <div className="kv-value">{viewing.location}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Source Type</div>
                <div className="kv-value">{viewing.camera_type}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Stream Credentials</div>
                <div className="kv-value" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Shield size={14} style={{ color: 'var(--orange-600)' }} />
                  {viewing.has_stream_credentials ? 'Encrypted at rest' : 'None stored'}
                </div>
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">Redacted Stream URL</div>
              <div className="kv-value mono" style={{ fontSize: 12.5 }}>
                {viewing.stream_url || '—'}
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">Description</div>
              <div className="kv-value" style={{ fontWeight: 400 }}>
                {viewing.description || '—'}
              </div>
            </div>
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-label">Created</div>
                <div className="kv-value">{formatDateTime(viewing.created_at)}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Updated</div>
                <div className="kv-value">{formatDateTime(viewing.updated_at)}</div>
              </div>
            </div>
          </div>
        )}
      </Modal>

      {/* Assign Supervisors Modal */}
      <Modal
        open={Boolean(assigning)}
        title={`Assign Supervisors — ${assigning?.camera_id ?? ''}`}
        onClose={() => setAssigning(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setAssigning(null)}>
              Cancel
            </Button>
            <Button onClick={() => void handleAssignSubmit()} loading={submitting}>
              Save Assignments
            </Button>
          </>
        }
      >
        {supervisors.length === 0 ? (
          <EmptyState
            title="No supervisor accounts found"
            description="Create a supervisor account in Users & Roles first."
          />
        ) : (
          <div className="checklist">
            {supervisors.map((sup) => (
              <label key={sup.id} className="checkbox-row">
                <input
                  type="checkbox"
                  checked={formSupIds.includes(sup.id)}
                  onChange={() => toggleSupervisor(sup.id)}
                />
                <span>
                  <strong>{sup.full_name}</strong> ({sup.email})
                  {!sup.is_active && ' — Inactive'}
                </span>
              </label>
            ))}
          </div>
        )}
      </Modal>

      {/* Delete / Deactivate Modal */}
      <Modal
        open={Boolean(deleting)}
        title={`Remove Camera ${deleting?.camera_id ?? ''}`}
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={() => void handleDelete()} loading={submitting}>
              {hardDelete ? 'Delete Permanently' : 'Deactivate Camera'}
            </Button>
          </>
        }
      >
        <div className="stack-md">
          <p>
            By default, removing <strong>{deleting?.camera_id}</strong> marks its status as{' '}
            <strong>INACTIVE</strong> while preserving historical references.
          </p>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={hardDelete}
              onChange={(e) => setHardDelete(e.target.checked)}
            />
            <span>Permanently delete camera record from MongoDB</span>
          </label>
        </div>
      </Modal>
    </div>
  );
}

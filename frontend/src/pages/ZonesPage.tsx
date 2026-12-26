import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Edit3, MapPin, Plus, RefreshCw, Trash2 } from 'lucide-react';
import * as camerasApi from '../api/cameras';
import * as zonesApi from '../api/zones';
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
import type { CameraResponse, ZonePoint, ZoneResponse, ZoneType } from '../types/api';

const ZONE_TYPES: ZoneType[] = ['RESTRICTED', 'DANGER', 'MACHINERY', 'SAFE'];

const DEFAULT_POLYGON: ZonePoint[] = [
  { x: 0.1, y: 0.15 },
  { x: 0.9, y: 0.15 },
  { x: 0.9, y: 0.85 },
  { x: 0.1, y: 0.85 },
];

function ZoneSvgPreview({ points, zoneType }: { points: ZonePoint[]; zoneType: ZoneType }) {
  const isNormalized = points.every((p) => p.x <= 1 && p.y <= 1);
  const maxX = isNormalized ? 1 : Math.max(100, ...points.map((p) => p.x));
  const maxY = isNormalized ? 1 : Math.max(100, ...points.map((p) => p.y));
  const svgPoints = points
    .map((p) => `${(p.x / maxX) * 320},${(p.y / maxY) * 180}`)
    .join(' ');
  const color =
    zoneType === 'DANGER'
      ? '#ef4444'
      : zoneType === 'RESTRICTED'
        ? '#f97316'
        : zoneType === 'MACHINERY'
          ? '#f59e0b'
          : '#10b981';

  return (
    <svg viewBox="0 0 320 180" className="zone-preview-svg" role="img" aria-label="Polygon preview">
      <line x1="80" y1="0" x2="80" y2="180" stroke="rgba(255,255,255,0.06)" />
      <line x1="160" y1="0" x2="160" y2="180" stroke="rgba(255,255,255,0.06)" />
      <line x1="240" y1="0" x2="240" y2="180" stroke="rgba(255,255,255,0.06)" />
      <line x1="0" y1="60" x2="320" y2="60" stroke="rgba(255,255,255,0.06)" />
      <line x1="0" y1="120" x2="320" y2="120" stroke="rgba(255,255,255,0.06)" />
      {points.length >= 3 && (
        <polygon points={svgPoints} fill={color} fillOpacity={0.28} stroke={color} strokeWidth={2.5} />
      )}
      {points.map((p, idx) => (
        <circle
          key={idx}
          cx={(p.x / maxX) * 320}
          cy={(p.y / maxY) * 180}
          r={4}
          fill="#fff"
          stroke={color}
          strokeWidth={2}
        />
      ))}
    </svg>
  );
}

export function ZonesPage() {
  const { isAdmin } = useAuth();
  const toast = useToast();

  const [items, setItems] = useState<ZoneResponse[]>([]);
  const [cameras, setCameras] = useState<CameraResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);
  const [cameraFilter, setCameraFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ZoneResponse | null>(null);
  const [deleting, setDeleting] = useState<ZoneResponse | null>(null);
  const [hardDelete, setHardDelete] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [zoneId, setZoneId] = useState('');
  const [zoneName, setZoneName] = useState('');
  const [cameraId, setCameraId] = useState('');
  const [zoneType, setZoneType] = useState<ZoneType>('RESTRICTED');
  const [description, setDescription] = useState('');
  const [points, setPoints] = useState<ZonePoint[]>(DEFAULT_POLYGON);
  const [enabled, setEnabled] = useState(true);

  const loadZones = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [zRes, cRes] = await Promise.all([
        zonesApi.listZones({
          page,
          page_size: 10,
          camera_id: cameraFilter || undefined,
          zone_type: (typeFilter || undefined) as ZoneType | undefined,
        }),
        camerasApi.listCameras({ page: 1, page_size: 100 }),
      ]);
      setItems(zRes.items);
      setTotal(zRes.total);
      setPages(zRes.pages);
      setCameras(cRes.items);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load safety zones.'));
    } finally {
      setLoading(false);
    }
  }, [page, cameraFilter, typeFilter]);

  useEffect(() => {
    void loadZones();
  }, [loadZones]);

  const openCreate = () => {
    setEditing(null);
    setZoneId('');
    setZoneName('');
    setCameraId(cameras[0]?.camera_id ?? '');
    setZoneType('RESTRICTED');
    setDescription('');
    setPoints(DEFAULT_POLYGON.map((p) => ({ ...p })));
    setEnabled(true);
    setModalOpen(true);
  };

  const openEdit = (zone: ZoneResponse) => {
    setEditing(zone);
    setZoneId(zone.zone_id);
    setZoneName(zone.zone_name);
    setCameraId(zone.camera_id);
    setZoneType(zone.zone_type);
    setDescription(zone.description ?? '');
    setPoints(zone.coordinates.map((p) => ({ ...p })));
    setEnabled(zone.enabled);
    setModalOpen(true);
  };

  const updatePoint = (index: number, axis: 'x' | 'y', val: string) => {
    const parsed = Number(val);
    setPoints((prev) =>
      prev.map((p, idx) => (idx === index ? { ...p, [axis]: Number.isFinite(parsed) ? parsed : 0 } : p)),
    );
  };

  const handleSubmit = async (evt: FormEvent) => {
    evt.preventDefault();
    setSubmitting(true);
    try {
      if (editing) {
        await zonesApi.updateZone(editing.zone_id, {
          zone_name: zoneName.trim(),
          camera_id: cameraId,
          zone_type: zoneType,
          description: description.trim() || null,
          coordinates: points,
          enabled,
        });
        toast.push(`Zone ${editing.zone_id} updated.`, 'success');
      } else {
        await zonesApi.createZone({
          zone_id: zoneId.trim(),
          zone_name: zoneName.trim(),
          camera_id: cameraId,
          zone_type: zoneType,
          description: description.trim() || null,
          coordinates: points,
          enabled,
        });
        toast.push(`Zone ${zoneId.trim()} created.`, 'success');
      }
      setModalOpen(false);
      void loadZones();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to save safety zone.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const toggleEnabled = async (zone: ZoneResponse) => {
    try {
      await zonesApi.setZoneStatus(zone.zone_id, !zone.enabled);
      toast.push(`Zone ${zone.zone_id} ${zone.enabled ? 'disabled' : 'enabled'}.`, 'success');
      void loadZones();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to toggle zone status.'), 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setSubmitting(true);
    try {
      const res = await zonesApi.deleteZone(deleting.zone_id, hardDelete);
      toast.push(res.message, 'success');
      setDeleting(null);
      setHardDelete(false);
      void loadZones();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to remove zone.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const columns: ColumnDef<ZoneResponse>[] = [
    {
      key: 'zone_id',
      header: 'Zone ID',
      render: (row) => <span className="mono" style={{ fontWeight: 700 }}>{row.zone_id}</span>,
    },
    {
      key: 'zone_name',
      header: 'Name',
      render: (row) => (
        <div>
          <div style={{ fontWeight: 600 }}>{row.zone_name}</div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
            {row.coordinates.length} polygon vertices
          </div>
        </div>
      ),
    },
    {
      key: 'camera_id',
      header: 'Camera',
      render: (row) => <span className="mono">{row.camera_id}</span>,
    },
    {
      key: 'zone_type',
      header: 'Type',
      render: (row) => <StatusBadge status={row.zone_type} />,
    },
    {
      key: 'enabled',
      header: 'State',
      render: (row) => (
        <Badge tone={row.enabled ? 'success' : 'neutral'}>
          {row.enabled ? 'Enabled' : 'Disabled'}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) =>
        isAdmin ? (
          <div className="row-wrap" style={{ gap: 6 }}>
            <Button variant="secondary" size="sm" onClick={() => void toggleEnabled(row)}>
              {row.enabled ? 'Disable' : 'Enable'}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => openEdit(row)} title="Edit">
              <Edit3 size={14} />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              style={{ color: 'var(--danger-text)' }}
              onClick={() => {
                setHardDelete(false);
                setDeleting(row);
              }}
              title="Delete"
            >
              <Trash2 size={14} />
            </Button>
          </div>
        ) : (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>View only</span>
        ),
    },
  ];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Safety Zones</h1>
          <p className="page-subtitle">
            Define camera-scoped polygon coordinates (normalized 0–1 or pixel coordinates) evaluated
            deterministically during video processing.
          </p>
        </div>
        <div className="page-actions">
          <Button variant="secondary" size="sm" onClick={() => void loadZones()}>
            <RefreshCw size={14} /> Refresh
          </Button>
          {isAdmin && (
            <Button size="sm" onClick={openCreate} disabled={cameras.length === 0}>
              <Plus size={14} /> Add Zone
            </Button>
          )}
        </div>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <Card
        title={
          <>
            <MapPin size={16} /> Configured Zones ({total})
          </>
        }
        actions={
          <div className="filters-bar">
            <select
              className="form-select"
              value={cameraFilter}
              onChange={(e) => {
                setCameraFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All cameras</option>
              {cameras.map((cam) => (
                <option key={cam.camera_id} value={cam.camera_id}>
                  {cam.camera_id}
                </option>
              ))}
            </select>
            <select
              className="form-select"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All types</option>
              {ZONE_TYPES.map((t) => (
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
          <PageLoader label="Loading safety zones…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.zone_id}
              empty={
                <EmptyState
                  icon={<MapPin size={22} />}
                  title="No safety zones configured"
                  description={
                    cameras.length === 0
                      ? 'Register a camera first before creating polygon safety zones.'
                      : 'Create a restricted, danger, or machinery zone to evaluate worker entry.'
                  }
                />
              }
            />
            <Pagination page={page} pages={pages} total={total} pageSize={10} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Modal
        open={modalOpen}
        wide
        title={editing ? `Edit Zone — ${editing.zone_id}` : 'Create Safety Zone'}
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" form="zone-form" loading={submitting}>
              {editing ? 'Save Changes' : 'Create Zone'}
            </Button>
          </>
        }
      >
        <form id="zone-form" onSubmit={handleSubmit} className="stack-md">
          <div className="form-grid">
            <div className="form-field">
              <label className="form-label" htmlFor="z-id">
                Zone ID *
              </label>
              <input
                id="z-id"
                className="form-input mono"
                value={zoneId}
                onChange={(e) => setZoneId(e.target.value)}
                pattern="^[A-Za-z0-9_\-]+$"
                required
                disabled={Boolean(editing)}
                placeholder="ZONE-CRANE-01"
              />
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="z-name">
                Zone Name *
              </label>
              <input
                id="z-name"
                className="form-input"
                value={zoneName}
                onChange={(e) => setZoneName(e.target.value)}
                required
                placeholder="Tower Crane Swing Area"
              />
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="z-cam">
                Camera *
              </label>
              <select
                id="z-cam"
                className="form-select"
                value={cameraId}
                onChange={(e) => setCameraId(e.target.value)}
                required
              >
                {cameras.map((cam) => (
                  <option key={cam.camera_id} value={cam.camera_id}>
                    {cam.camera_id} — {cam.camera_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="z-type">
                Zone Type *
              </label>
              <select
                id="z-type"
                className="form-select"
                value={zoneType}
                onChange={(e) => setZoneType(e.target.value as ZoneType)}
              >
                {ZONE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field span-2">
              <label className="form-label" htmlFor="z-desc">
                Description
              </label>
              <input
                id="z-desc"
                className="form-input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Restricted perimeter beneath suspended load path."
              />
            </div>
          </div>

          <ZoneSvgPreview points={points} zoneType={zoneType} />

          <div className="stack-md">
            <div className="row-between">
              <span className="form-label">Polygon Vertices (minimum 3 distinct points)</span>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setPoints((prev) => [...prev, { x: 0.5, y: 0.5 }])}
              >
                <Plus size={13} /> Add Vertex
              </Button>
            </div>
            <div className="grid-2" style={{ gap: 10 }}>
              {points.map((pt, idx) => (
                <div
                  key={idx}
                  className="row-wrap"
                  style={{
                    background: 'var(--bg-subtle)',
                    padding: '8px 10px',
                    borderRadius: 8,
                    border: '1px solid var(--border)',
                  }}
                >
                  <span style={{ fontSize: 12, fontWeight: 700, width: 28 }}>P{idx + 1}</span>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    aria-label={`Vertex ${idx + 1} X`}
                    className="form-input"
                    style={{ width: 92, padding: '5px 8px' }}
                    value={pt.x}
                    onChange={(e) => updatePoint(idx, 'x', e.target.value)}
                  />
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    aria-label={`Vertex ${idx + 1} Y`}
                    className="form-input"
                    style={{ width: 92, padding: '5px 8px' }}
                    value={pt.y}
                    onChange={(e) => updatePoint(idx, 'y', e.target.value)}
                  />
                  {points.length > 3 && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setPoints((prev) => prev.filter((_, i) => i !== idx))}
                    >
                      <Trash2 size={13} />
                    </Button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            <span>Zone is enabled for safety checks</span>
          </label>
        </form>
      </Modal>

      <Modal
        open={Boolean(deleting)}
        title={`Remove Zone ${deleting?.zone_id ?? ''}`}
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={() => void handleDelete()} loading={submitting}>
              {hardDelete ? 'Delete Permanently' : 'Disable Zone'}
            </Button>
          </>
        }
      >
        <div className="stack-md">
          <p>
            Default action disables <strong>{deleting?.zone_id}</strong> without removing history.
          </p>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={hardDelete}
              onChange={(e) => setHardDelete(e.target.checked)}
            />
            <span>Permanently delete zone from MongoDB</span>
          </label>
        </div>
      </Modal>
    </div>
  );
}

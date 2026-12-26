import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Edit3, Plus, RefreshCw, ShieldCheck, Trash2 } from 'lucide-react';
import * as camerasApi from '../api/cameras';
import * as rulesApi from '../api/safetyRules';
import * as zonesApi from '../api/zones';
import { Badge, SeverityBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, Pagination, type ColumnDef } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { Modal } from '../components/ui/Modal';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../lib/errors';
import { formatEnumLabel } from '../lib/format';
import type {
  CameraResponse,
  RuleSeverity,
  RuleType,
  SafetyRuleResponse,
  ZoneResponse,
} from '../types/api';

const RULE_TYPES: RuleType[] = [
  'HELMET_COMPLIANCE',
  'REFLECTIVE_JACKET_COMPLIANCE',
  'RESTRICTED_AREA_ENTRY',
  'DANGER_ZONE_ENTRY',
  'MISSING_PPE',
  'CUSTOM',
];
const SEVERITIES: RuleSeverity[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];

export function SafetyRulesPage() {
  const { isAdmin } = useAuth();
  const toast = useToast();

  const [items, setItems] = useState<SafetyRuleResponse[]>([]);
  const [cameras, setCameras] = useState<CameraResponse[]>([]);
  const [zones, setZones] = useState<ZoneResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);
  const [typeFilter, setTypeFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<SafetyRuleResponse | null>(null);
  const [deleting, setDeleting] = useState<SafetyRuleResponse | null>(null);
  const [hardDelete, setHardDelete] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [ruleId, setRuleId] = useState('');
  const [ruleName, setRuleName] = useState('');
  const [ruleType, setRuleType] = useState<RuleType>('HELMET_COMPLIANCE');
  const [severity, setSeverity] = useState<RuleSeverity>('HIGH');
  const [description, setDescription] = useState('');
  const [enabled, setEnabled] = useState(true);
  const [cameraIds, setCameraIds] = useState<string[]>([]);
  const [zoneIds, setZoneIds] = useState<string[]>([]);

  const loadRules = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rRes, cRes, zRes] = await Promise.all([
        rulesApi.listSafetyRules({
          page,
          page_size: 10,
          rule_type: (typeFilter || undefined) as RuleType | undefined,
          severity: (severityFilter || undefined) as RuleSeverity | undefined,
        }),
        camerasApi.listCameras({ page: 1, page_size: 100 }),
        zonesApi.listZones({ page: 1, page_size: 100 }),
      ]);
      setItems(rRes.items);
      setTotal(rRes.total);
      setPages(rRes.pages);
      setCameras(cRes.items);
      setZones(zRes.items);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load safety rules.'));
    } finally {
      setLoading(false);
    }
  }, [page, typeFilter, severityFilter]);

  useEffect(() => {
    void loadRules();
  }, [loadRules]);

  const openCreate = () => {
    setEditing(null);
    setRuleId('');
    setRuleName('');
    setRuleType('HELMET_COMPLIANCE');
    setSeverity('HIGH');
    setDescription('');
    setEnabled(true);
    setCameraIds([]);
    setZoneIds([]);
    setModalOpen(true);
  };

  const openEdit = (rule: SafetyRuleResponse) => {
    setEditing(rule);
    setRuleId(rule.rule_id);
    setRuleName(rule.rule_name);
    setRuleType(rule.rule_type);
    setSeverity(rule.severity);
    setDescription(rule.description ?? '');
    setEnabled(rule.enabled);
    setCameraIds([...rule.camera_ids]);
    setZoneIds([...rule.zone_ids]);
    setModalOpen(true);
  };

  const toggleItem = (list: string[], id: string) =>
    list.includes(id) ? list.filter((x) => x !== id) : [...list, id];

  const handleSubmit = async (evt: FormEvent) => {
    evt.preventDefault();
    setSubmitting(true);
    try {
      if (editing) {
        await rulesApi.updateSafetyRule(editing.rule_id, {
          rule_name: ruleName.trim(),
          rule_type: ruleType,
          severity,
          description: description.trim() || null,
          enabled,
          camera_ids: cameraIds,
          zone_ids: zoneIds,
        });
        toast.push(`Rule ${editing.rule_id} updated.`, 'success');
      } else {
        await rulesApi.createSafetyRule({
          rule_id: ruleId.trim(),
          rule_name: ruleName.trim(),
          rule_type: ruleType,
          severity,
          description: description.trim() || null,
          enabled,
          camera_ids: cameraIds,
          zone_ids: zoneIds,
        });
        toast.push(`Rule ${ruleId.trim()} created.`, 'success');
      }
      setModalOpen(false);
      void loadRules();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to save safety rule.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const toggleEnabled = async (rule: SafetyRuleResponse) => {
    try {
      await rulesApi.setSafetyRuleStatus(rule.rule_id, !rule.enabled);
      toast.push(`Rule ${rule.rule_id} ${rule.enabled ? 'disabled' : 'enabled'}.`, 'success');
      void loadRules();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to toggle rule status.'), 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setSubmitting(true);
    try {
      const res = await rulesApi.deleteSafetyRule(deleting.rule_id, hardDelete);
      toast.push(res.message, 'success');
      setDeleting(null);
      setHardDelete(false);
      void loadRules();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to delete rule.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const columns: ColumnDef<SafetyRuleResponse>[] = [
    {
      key: 'rule_id',
      header: 'Rule ID',
      render: (row) => <span className="mono" style={{ fontWeight: 700 }}>{row.rule_id}</span>,
    },
    {
      key: 'rule_name',
      header: 'Rule & Category',
      render: (row) => (
        <div>
          <div style={{ fontWeight: 600 }}>{row.rule_name}</div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
            {formatEnumLabel(row.rule_type)}
          </div>
        </div>
      ),
    },
    {
      key: 'severity',
      header: 'Severity',
      render: (row) => <SeverityBadge severity={row.severity} />,
    },
    {
      key: 'scope',
      header: 'Scope',
      render: (row) => (
        <span style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
          {row.camera_ids.length === 0 ? 'All cameras' : `${row.camera_ids.length} cam(s)`} ·{' '}
          {row.zone_ids.length === 0 ? 'All zones' : `${row.zone_ids.length} zone(s)`}
        </span>
      ),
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
            <Button variant="ghost" size="sm" onClick={() => openEdit(row)}>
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
            >
              <Trash2 size={14} />
            </Button>
          </div>
        ) : (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Enabled only</span>
        ),
    },
  ];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Safety Rules</h1>
          <p className="page-subtitle">
            {isAdmin
              ? 'Configure deterministic PPE and restricted-zone rules enforced during video processing.'
              : 'Viewing active safety rules currently enforced on your site.'}
          </p>
        </div>
        <div className="page-actions">
          <Button variant="secondary" size="sm" onClick={() => void loadRules()}>
            <RefreshCw size={14} /> Refresh
          </Button>
          {isAdmin && (
            <Button size="sm" onClick={openCreate}>
              <Plus size={14} /> Add Rule
            </Button>
          )}
        </div>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <Card
        title={
          <>
            <ShieldCheck size={16} /> Configured Rules ({total})
          </>
        }
        actions={
          <div className="filters-bar">
            <select
              className="form-select"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All rule types</option>
              {RULE_TYPES.map((t) => (
                <option key={t} value={t}>
                  {formatEnumLabel(t)}
                </option>
              ))}
            </select>
            <select
              className="form-select"
              value={severityFilter}
              onChange={(e) => {
                setSeverityFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All severities</option>
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
        }
        flush
      >
        {loading ? (
          <PageLoader label="Loading safety rules…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.rule_id}
              empty={
                <EmptyState
                  icon={<ShieldCheck size={22} />}
                  title="No safety rules configured"
                  description="Create helmet, vest, or zone-entry rules so video processing can generate verified incidents."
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
        title={editing ? `Edit Rule — ${editing.rule_id}` : 'Create Safety Rule'}
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" form="rule-form" loading={submitting}>
              {editing ? 'Save Changes' : 'Create Rule'}
            </Button>
          </>
        }
      >
        <form id="rule-form" onSubmit={handleSubmit} className="stack-md">
          <div className="form-grid">
            <div className="form-field">
              <label className="form-label" htmlFor="r-id">
                Rule ID *
              </label>
              <input
                id="r-id"
                className="form-input mono"
                value={ruleId}
                onChange={(e) => setRuleId(e.target.value)}
                pattern="^[A-Za-z0-9_\-]+$"
                required
                disabled={Boolean(editing)}
                placeholder="RULE-HELMET-01"
              />
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="r-name">
                Rule Name *
              </label>
              <input
                id="r-name"
                className="form-input"
                value={ruleName}
                onChange={(e) => setRuleName(e.target.value)}
                required
                placeholder="Mandatory Hard Hat Policy"
              />
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="r-type">
                Rule Category *
              </label>
              <select
                id="r-type"
                className="form-select"
                value={ruleType}
                onChange={(e) => setRuleType(e.target.value as RuleType)}
              >
                {RULE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {formatEnumLabel(t)}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="r-sev">
                Severity *
              </label>
              <select
                id="r-sev"
                className="form-select"
                value={severity}
                onChange={(e) => setSeverity(e.target.value as RuleSeverity)}
              >
                {SEVERITIES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field span-2">
              <label className="form-label" htmlFor="r-desc">
                Description
              </label>
              <textarea
                id="r-desc"
                className="form-textarea"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>

          <div className="grid-2">
            <div className="form-field">
              <span className="form-label">Cameras (empty = applies to all)</span>
              <div className="checklist">
                {cameras.length === 0 ? (
                  <span className="form-hint">No cameras registered.</span>
                ) : (
                  cameras.map((cam) => (
                    <label key={cam.camera_id} className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={cameraIds.includes(cam.camera_id)}
                        onChange={() => setCameraIds((prev) => toggleItem(prev, cam.camera_id))}
                      />
                      <span>
                        <strong className="mono">{cam.camera_id}</strong> ({cam.camera_name})
                      </span>
                    </label>
                  ))
                )}
              </div>
            </div>
            <div className="form-field">
              <span className="form-label">Zones (empty = applies globally)</span>
              <div className="checklist">
                {zones.length === 0 ? (
                  <span className="form-hint">No zones configured.</span>
                ) : (
                  zones.map((z) => (
                    <label key={z.zone_id} className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={zoneIds.includes(z.zone_id)}
                        onChange={() => setZoneIds((prev) => toggleItem(prev, z.zone_id))}
                      />
                      <span>
                        <strong className="mono">{z.zone_id}</strong> ({z.camera_id})
                      </span>
                    </label>
                  ))
                )}
              </div>
            </div>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            <span>Rule is enabled</span>
          </label>
        </form>
      </Modal>

      <Modal
        open={Boolean(deleting)}
        title={`Remove Rule ${deleting?.rule_id ?? ''}`}
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={() => void handleDelete()} loading={submitting}>
              {hardDelete ? 'Delete Permanently' : 'Disable Rule'}
            </Button>
          </>
        }
      >
        <div className="stack-md">
          <p>
            Default action disables <strong>{deleting?.rule_id}</strong> safely.
          </p>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={hardDelete}
              onChange={(e) => setHardDelete(e.target.checked)}
            />
            <span>Permanently delete rule from MongoDB</span>
          </label>
        </div>
      </Modal>
    </div>
  );
}

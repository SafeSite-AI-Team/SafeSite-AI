import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { AlertTriangle, ExternalLink, RefreshCw } from 'lucide-react';
import * as camerasApi from '../api/cameras';
import * as incidentsApi from '../api/incidents';
import { SeverityBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, Pagination, type ColumnDef } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { extractErrorMessage } from '../lib/errors';
import { formatDateTime, formatEnumLabel, formatPercent } from '../lib/format';
import type {
  CameraResponse,
  IncidentEventType,
  IncidentResponse,
  IncidentStatus,
  RuleSeverity,
} from '../types/api';

const EVENT_TYPES: IncidentEventType[] = [
  'MISSING_HELMET',
  'MISSING_REFLECTIVE_JACKET',
  'RESTRICTED_ZONE_ENTRY',
  'DANGER_ZONE_ENTRY',
  'MACHINERY_ZONE_ENTRY',
];
const SEVERITIES: RuleSeverity[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];
const STATUSES: IncidentStatus[] = ['OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'DISMISSED'];

export function IncidentsPage() {
  const toast = useToast();
  const [searchParams] = useSearchParams();

  const [items, setItems] = useState<IncidentResponse[]>([]);
  const [cameras, setCameras] = useState<CameraResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);

  const [cameraFilter, setCameraFilter] = useState('');
  const [eventFilter, setEventFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') ?? '');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadIncidents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [incRes, camRes] = await Promise.all([
        incidentsApi.listIncidents({
          page,
          page_size: 12,
          camera_id: cameraFilter || undefined,
          event_type: (eventFilter || undefined) as IncidentEventType | undefined,
          severity: (severityFilter || undefined) as RuleSeverity | undefined,
          status: (statusFilter || undefined) as IncidentStatus | undefined,
        }),
        camerasApi.listCameras({ page: 1, page_size: 100 }),
      ]);
      setItems(incRes.items);
      setTotal(incRes.total);
      setPages(incRes.pages);
      setCameras(camRes.items);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load incidents.'));
    } finally {
      setLoading(false);
    }
  }, [page, cameraFilter, eventFilter, severityFilter, statusFilter]);

  useEffect(() => {
    void loadIncidents();
  }, [loadIncidents]);

  const handleQuickStatus = async (incidentId: string, nextStatus: IncidentStatus) => {
    try {
      await incidentsApi.updateIncidentStatus(incidentId, nextStatus);
      toast.push(`Incident updated to ${nextStatus}.`, 'success');
      void loadIncidents();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to update incident status.'), 'error');
    }
  };

  const columns: ColumnDef<IncidentResponse>[] = [
    {
      key: 'incident_id',
      header: 'Violation',
      render: (row) => (
        <div>
          <Link
            to={`/incidents/${encodeURIComponent(row.incident_id)}`}
            style={{ fontWeight: 700, color: 'var(--text-heading)' }}
          >
            {formatEnumLabel(row.event_type)}
          </Link>
          <div className="mono" style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
            {row.incident_id}
          </div>
        </div>
      ),
    },
    {
      key: 'camera_id',
      header: 'Camera / Zone',
      render: (row) => (
        <div>
          <span className="mono" style={{ fontWeight: 600 }}>
            {row.camera_id}
          </span>
          {row.zone_id && (
            <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>Zone: {row.zone_id}</div>
          )}
        </div>
      ),
    },
    {
      key: 'severity',
      header: 'Severity',
      render: (row) => <SeverityBadge severity={row.severity} />,
    },
    {
      key: 'confidence',
      header: 'Confidence',
      render: (row) => formatPercent(row.confidence),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <select
          aria-label={`Status for ${row.incident_id}`}
          className="form-select"
          style={{ padding: '5px 8px', fontSize: 12, width: 148 }}
          value={row.status}
          onChange={(e) => void handleQuickStatus(row.incident_id, e.target.value as IncidentStatus)}
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      ),
    },
    {
      key: 'timestamp',
      header: 'Recorded',
      render: (row) => formatDateTime(row.timestamp),
    },
    {
      key: 'actions',
      header: 'Inspect',
      render: (row) => (
        <Link
          to={`/incidents/${encodeURIComponent(row.incident_id)}`}
          className="btn btn-secondary btn-sm"
        >
          <ExternalLink size={13} /> Open
        </Link>
      ),
    },
  ];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Incidents</h1>
          <p className="page-subtitle">
            Review validated safety violations, inspect protected evidence frames, and generate
            grounded AI explanations.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void loadIncidents()}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <Card
        title={
          <>
            <AlertTriangle size={16} /> Safety Incidents ({total})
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
              value={eventFilter}
              onChange={(e) => {
                setEventFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All violations</option>
              {EVENT_TYPES.map((ev) => (
                <option key={ev} value={ev}>
                  {formatEnumLabel(ev)}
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
            <select
              className="form-select"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              {STATUSES.map((s) => (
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
          <PageLoader label="Loading incidents…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.incident_id}
              empty={
                <EmptyState
                  icon={<AlertTriangle size={22} />}
                  title="No incidents match your filters"
                  description="Incidents are generated deterministically when uploaded videos violate active safety rules."
                />
              }
            />
            <Pagination page={page} pages={pages} total={total} pageSize={12} onPageChange={setPage} />
          </>
        )}
      </Card>
    </div>
  );
}

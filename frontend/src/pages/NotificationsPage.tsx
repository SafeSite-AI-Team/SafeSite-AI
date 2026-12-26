import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Bell,
  CheckCheck,
  ExternalLink,
  RefreshCw,
} from 'lucide-react';
import * as incidentsApi from '../api/incidents';
import { SeverityBadge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Pagination } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { extractErrorMessage } from '../lib/errors';
import { formatDateTime, formatEnumLabel, formatPercent } from '../lib/format';
import type { IncidentResponse, IncidentStatus } from '../types/api';

const STATUS_TABS: Array<{ value: '' | IncidentStatus; label: string }> = [
  { value: 'OPEN', label: 'Unread / Open' },
  { value: 'ACKNOWLEDGED', label: 'Acknowledged' },
  { value: 'RESOLVED', label: 'Resolved' },
  { value: '', label: 'All Alerts' },
];

export function NotificationsPage() {
  const toast = useToast();

  const [items, setItems] = useState<IncidentResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<'' | IncidentStatus>('OPEN');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await incidentsApi.listIncidents({
        page,
        page_size: 12,
        status: statusFilter || undefined,
      });
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load safety notifications.'));
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  const handleStatusUpdate = async (incidentId: string, nextStatus: IncidentStatus) => {
    setUpdatingId(incidentId);
    try {
      await incidentsApi.updateIncidentStatus(incidentId, nextStatus);
      toast.push(`Alert marked as ${nextStatus}.`, 'success');
      void loadNotifications();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Unable to update alert status.'), 'error');
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title page-title-icon">
            <Bell size={22} className="title-accent-icon" />
            Safety Notifications
          </h1>
          <p className="page-subtitle">
            Review real-time safety alerts sourced directly from verified incidents in MongoDB Atlas.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void loadNotifications()}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </div>

      <Alert tone="info">
        Alerts below are powered live by <code>/api/v1/incidents</code>. Open incidents appear as
        unread alerts until acknowledged or resolved.
      </Alert>

      {error && <Alert tone="error">{error}</Alert>}

      <div className="filter-tabs" role="tablist" aria-label="Filter notifications by status">
        {STATUS_TABS.map((tab) => {
          const active = statusFilter === tab.value;
          return (
            <button
              key={tab.label}
              type="button"
              role="tab"
              aria-selected={active}
              className={`filter-tab ${active ? 'active' : ''}`}
              onClick={() => {
                setStatusFilter(tab.value);
                setPage(1);
              }}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <Card
        title={
          <>
            <Bell size={16} /> Alerts ({total})
          </>
        }
        flush
      >
        {loading ? (
          <PageLoader label="Loading notifications…" />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Bell size={22} />}
            title="No notifications in this view"
            description="Safety violation alerts matching the selected filter will appear here."
          />
        ) : (
          <>
            <div className="notification-list">
              {items.map((inc) => (
                <article
                  key={inc.incident_id}
                  className={`notification-row ${inc.status === 'OPEN' ? 'unread' : ''}`}
                >
                  <div className="notification-icon-wrap">
                    <AlertTriangle size={17} />
                  </div>
                  <div className="notification-content">
                    <div className="row-wrap" style={{ gap: 8 }}>
                      <span className="notification-title">{formatEnumLabel(inc.event_type)}</span>
                      <SeverityBadge severity={inc.severity} />
                      <StatusBadge status={inc.status} />
                    </div>
                    <p className="notification-meta">
                      Camera <span className="mono">{inc.camera_id}</span>
                      {inc.zone_id ? ` · Zone ${inc.zone_id}` : ''} · Confidence{' '}
                      {formatPercent(inc.confidence)} · {formatDateTime(inc.timestamp)}
                    </p>
                    <p className="notification-id mono">{inc.incident_id}</p>
                  </div>
                  <div className="notification-actions">
                    {inc.status === 'OPEN' && (
                      <Button
                        variant="secondary"
                        size="sm"
                        loading={updatingId === inc.incident_id}
                        onClick={() => void handleStatusUpdate(inc.incident_id, 'ACKNOWLEDGED')}
                      >
                        <CheckCheck size={14} /> Acknowledge
                      </Button>
                    )}
                    <Link
                      to={`/incidents/${encodeURIComponent(inc.incident_id)}`}
                      className="btn btn-primary btn-sm"
                    >
                      <ExternalLink size={13} /> Inspect
                    </Link>
                  </div>
                </article>
              ))}
            </div>
            <Pagination page={page} pages={pages} total={total} pageSize={12} onPageChange={setPage} />
          </>
        )}
      </Card>
    </div>
  );
}

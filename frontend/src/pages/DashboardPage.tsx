import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  Bot,
  Camera,
  CheckCircle2,
  FileBarChart2,
  FileText,
  RefreshCw,
  ShieldAlert,
  Video,
} from 'lucide-react';
import * as aiApi from '../api/ai';
import * as camerasApi from '../api/cameras';
import * as documentsApi from '../api/documents';
import * as incidentsApi from '../api/incidents';
import * as videosApi from '../api/videos';
import { SeverityBadge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card, StatCard } from '../components/ui/Card';
import { DataTable, type ColumnDef } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { PageLoader } from '../components/ui/Spinner';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../lib/errors';
import { formatDateTime, formatEnumLabel, formatPercent } from '../lib/format';
import type {
  CameraResponse,
  GroqStatusResponse,
  IncidentResponse,
  KnowledgeBaseStatusResponse,
  ModelStatusResponse,
} from '../types/api';

const SEVERITY_COLORS: Record<string, string> = {
  CRITICAL: '#ef4444',
  HIGH: '#f97316',
  MEDIUM: '#f59e0b',
  LOW: '#3b82f6',
};

const EVENT_COLORS = ['#3b82f6', '#f97316', '#10b981', '#eab308', '#ef4444'];

export function DashboardPage() {
  const { user, isAdmin } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [cameras, setCameras] = useState<CameraResponse[]>([]);
  const [cameraTotal, setCameraTotal] = useState(0);
  const [incidents, setIncidents] = useState<IncidentResponse[]>([]);
  const [incidentTotal, setIncidentTotal] = useState(0);
  const [modelStatus, setModelStatus] = useState<ModelStatusResponse | null>(null);
  const [aiStatus, setAiStatus] = useState<GroqStatusResponse | null>(null);
  const [kbStatus, setKbStatus] = useState<KnowledgeBaseStatusResponse | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [camRes, incRes, modelRes, aiRes, kbRes] = await Promise.all([
        camerasApi.listCameras({ page: 1, page_size: 100 }),
        incidentsApi.listIncidents({ page: 1, page_size: 100 }),
        videosApi.getModelStatus().catch(() => null),
        aiApi.getAiStatus().catch(() => null),
        documentsApi.getKnowledgeBaseStatus().catch(() => null),
      ]);
      setCameras(camRes.items);
      setCameraTotal(camRes.total);
      setIncidents(incRes.items);
      setIncidentTotal(incRes.total);
      setModelStatus(modelRes);
      setAiStatus(aiRes);
      setKbStatus(kbRes);
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to load dashboard metrics.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const metrics = useMemo(() => {
    const onlineCameras = cameras.filter((c) => c.status === 'ONLINE').length;
    const inactiveCameras = cameras.filter((c) => c.status === 'INACTIVE').length;
    const offlineCameras = cameras.filter((c) => c.status === 'OFFLINE').length;
    const pendingIncidents = incidents.filter(
      (i) => i.status === 'OPEN' || i.status === 'ACKNOWLEDGED',
    ).length;
    const resolvedIncidents = incidents.filter((i) => i.status === 'RESOLVED').length;
    const criticalIncidents = incidents.filter((i) => i.severity === 'CRITICAL').length;

    const severityMap = new Map<string, number>([
      ['CRITICAL', 0],
      ['HIGH', 0],
      ['MEDIUM', 0],
      ['LOW', 0],
    ]);
    const eventMap = new Map<string, number>();
    const statusMap = new Map<string, number>();

    for (const inc of incidents) {
      severityMap.set(inc.severity, (severityMap.get(inc.severity) ?? 0) + 1);
      eventMap.set(inc.event_type, (eventMap.get(inc.event_type) ?? 0) + 1);
      statusMap.set(inc.status, (statusMap.get(inc.status) ?? 0) + 1);
    }

    const severityData = Array.from(severityMap.entries()).map(([name, count]) => ({
      name,
      count,
      fill: SEVERITY_COLORS[name] ?? '#64748b',
    }));

    const eventData = Array.from(eventMap.entries()).map(([name, value]) => ({
      name: formatEnumLabel(name),
      value,
    }));

    const statusData = Array.from(statusMap.entries()).map(([name, count]) => ({
      name: formatEnumLabel(name),
      count,
    }));

    return {
      onlineCameras,
      inactiveCameras,
      offlineCameras,
      pendingIncidents,
      resolvedIncidents,
      criticalIncidents,
      severityData,
      eventData,
      statusData,
    };
  }, [cameras, incidents]);

  const recentColumns: ColumnDef<IncidentResponse>[] = [
    {
      key: 'event_type',
      header: 'Violation',
      render: (row) => (
        <Link
          to={`/incidents/${encodeURIComponent(row.incident_id)}`}
          style={{ fontWeight: 600, color: 'var(--text-heading)' }}
        >
          {formatEnumLabel(row.event_type)}
        </Link>
      ),
    },
    {
      key: 'camera_id',
      header: 'Camera',
      render: (row) => <span className="mono">{row.camera_id}</span>,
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
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'timestamp',
      header: 'Recorded',
      render: (row) => formatDateTime(row.timestamp),
    },
  ];

  if (loading) {
    return <PageLoader label="Loading real-time safety overview…" />;
  }

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 4 }}>
        <div>
          <h1 className="page-title">
            {isAdmin ? 'Administrator Command Center' : 'Supervisor Safety Overview'}
          </h1>
          <p className="page-subtitle">
            Welcome back, <strong>{user?.full_name}</strong>. Showing verified records from MongoDB
            Atlas ({isAdmin ? 'site-wide scope' : 'assigned cameras only'}).
          </p>
        </div>
        <div className="page-actions">
          <Button variant="secondary" size="sm" onClick={() => void loadData()}>
            <RefreshCw size={14} /> Refresh
          </Button>
          <Link to="/videos" className="btn btn-primary btn-sm">
            <Video size={14} /> Upload Video
          </Link>
        </div>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      {(cameraTotal > cameras.length || incidentTotal > incidents.length) && (
        <Alert tone="info">
          Breakdown charts reflect the most recent {incidents.length} of {incidentTotal} total
          incidents and {cameras.length} of {cameraTotal} total cameras.
        </Alert>
      )}

      <div className="stats-grid">
        <StatCard
          label={isAdmin ? 'Total Cameras' : 'Assigned Cameras'}
          value={cameraTotal}
          meta={`${metrics.onlineCameras} online · ${metrics.inactiveCameras} inactive · ${metrics.offlineCameras} offline`}
          icon={<Camera size={18} />}
          accent="navy"
        />
        <StatCard
          label="Total Incidents"
          value={incidentTotal}
          meta={`${metrics.criticalIncidents} critical in loaded window`}
          icon={<AlertTriangle size={18} />}
          accent="orange"
        />
        <StatCard
          label="Pending Incidents"
          value={metrics.pendingIncidents}
          meta="OPEN or ACKNOWLEDGED status"
          icon={<ShieldAlert size={18} />}
          accent={metrics.pendingIncidents > 0 ? 'danger' : 'success'}
        />
        <StatCard
          label="Resolved Incidents"
          value={metrics.resolvedIncidents}
          meta={
            kbStatus
              ? `${kbStatus.documents_indexed}/${kbStatus.documents_total} KB docs indexed`
              : 'Knowledge base status unavailable'
          }
          icon={<CheckCircle2 size={18} />}
          accent="success"
        />
      </div>

      <div className="grid-asymmetric">
        <Card
          title="Incident Severity Breakdown"
          subtitle="Computed deterministically from loaded verified incidents"
        >
          {incidents.length === 0 ? (
            <EmptyState
              icon={<ShieldAlert size={22} />}
              title="No incidents recorded yet"
              description="Zero safety incidents exist in your scope. Upload and process a video with a configured YOLO model to generate verified detections."
            />
          ) : (
            <div className="chart-container">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={metrics.severityData} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                  <XAxis dataKey="name" tick={{ fontSize: 12, fill: 'var(--chart-tick)' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: 'var(--chart-tick)' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--chart-tooltip-bg)',
                      borderColor: 'var(--chart-tooltip-border)',
                      color: 'var(--chart-tooltip-text)',
                      borderRadius: 8,
                    }}
                  />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {metrics.severityData.map((entry) => (
                      <Cell key={entry.name} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card
          title="Violation Types"
          subtitle={isAdmin ? 'Site-wide event distribution' : 'Assigned camera event distribution'}
        >
          {metrics.eventData.length === 0 ? (
            <EmptyState
              icon={<FileBarChart2 size={22} />}
              title="Awaiting incident data"
              description="Violation categories appear here once verified incidents are recorded."
            />
          ) : (
            <div className="chart-container">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={metrics.eventData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={88}
                    paddingAngle={3}
                  >
                    {metrics.eventData.map((entry, idx) => (
                      <Cell key={entry.name} fill={EVENT_COLORS[idx % EVENT_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--chart-tooltip-bg)',
                      borderColor: 'var(--chart-tooltip-border)',
                      color: 'var(--chart-tooltip-text)',
                      borderRadius: 8,
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <div className="grid-asymmetric">
        <Card
          title="Recent Incidents"
          subtitle="Latest 8 incidents in your authorized scope"
          actions={
            <Link to="/incidents" className="btn btn-secondary btn-sm">
              View All Incidents
            </Link>
          }
          flush
        >
          <DataTable
            columns={recentColumns}
            rows={incidents.slice(0, 8)}
            rowKey={(row) => row.incident_id}
            empty={
              <EmptyState
                icon={<AlertTriangle size={22} />}
                title="No recent incidents"
                description="Your site currently has no recorded safety violations."
              />
            }
          />
        </Card>

        <Card
          title="System Readiness"
          subtitle="Live backend service & AI runtime checks"
        >
          <div className="stack-md">
            <div className="kv-item">
              <div className="row-between">
                <span className="kv-label">YOLO PPE Model</span>
                <StatusBadge status={modelStatus?.status ?? 'unavailable'} />
              </div>
              <div className="kv-value" style={{ fontSize: 12.5, fontWeight: 500 }}>
                {modelStatus?.message ?? 'Unable to query model status.'}
              </div>
            </div>

            <div className="kv-item">
              <div className="row-between">
                <span className="kv-label">Groq Cloud LLM</span>
                <StatusBadge status={aiStatus?.status ?? 'unavailable'} />
              </div>
              <div className="kv-value" style={{ fontSize: 12.5, fontWeight: 500 }}>
                {aiStatus?.model
                  ? `Model: ${aiStatus.model}`
                  : (aiStatus?.message ?? 'Unable to query Groq status.')}
              </div>
            </div>

            <div className="kv-item">
              <div className="row-between">
                <span className="kv-label">FAISS &amp; Embeddings</span>
                <StatusBadge
                  status={
                    kbStatus?.faiss.consistent && kbStatus?.embeddings.ready
                      ? 'ready'
                      : 'extracted_only'
                  }
                />
              </div>
              <div className="kv-value" style={{ fontSize: 12.5, fontWeight: 500 }}>
                {kbStatus
                  ? `${kbStatus.faiss.vector_count} vectors · ${kbStatus.documents_indexed} indexed docs`
                  : 'Knowledge base status unavailable.'}
              </div>
            </div>

            <div className="row-wrap" style={{ paddingTop: 4 }}>
              <Link to="/chat" className="btn btn-navy btn-sm">
                <Bot size={14} /> Open AI Chatbot
              </Link>
              <Link to="/documents" className="btn btn-secondary btn-sm">
                <FileText size={14} /> Knowledge Base
              </Link>
              <Link to="/reports" className="btn btn-secondary btn-sm">
                <FileBarChart2 size={14} /> Generate Report
              </Link>
            </div>
          </div>
        </Card>
      </div>

      {!isAdmin && (
        <Card
          title="My Assigned Cameras"
          subtitle="Cameras your supervisor account is authorized to monitor"
          actions={
            <Link to="/cameras" className="btn btn-secondary btn-sm">
              Open Cameras
            </Link>
          }
          flush
        >
          <DataTable
            columns={[
              {
                key: 'camera_id',
                header: 'Camera ID',
                render: (row) => <span className="mono" style={{ fontWeight: 600 }}>{row.camera_id}</span>,
              },
              { key: 'camera_name', header: 'Name', render: (row) => row.camera_name },
              { key: 'location', header: 'Location', render: (row) => row.location },
              {
                key: 'status',
                header: 'Status',
                render: (row) => <StatusBadge status={row.status} />,
              },
            ]}
            rows={cameras.slice(0, 6)}
            rowKey={(row) => row.camera_id}
            empty={
              <EmptyState
                icon={<Camera size={22} />}
                title="No cameras assigned yet"
                description="Ask an Administrator to assign construction-site cameras to your supervisor account."
              />
            }
          />
        </Card>
      )}
    </div>
  );
}

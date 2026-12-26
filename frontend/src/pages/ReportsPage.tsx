import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Download, Eye, FileBarChart2, RefreshCw } from 'lucide-react';
import * as camerasApi from '../api/cameras';
import * as reportsApi from '../api/reports';
import { Badge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, Pagination, type ColumnDef } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { Modal } from '../components/ui/Modal';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { extractErrorMessage } from '../lib/errors';
import { formatDate, formatDateTime, formatEnumLabel } from '../lib/format';
import type { CameraResponse, ReportPeriod, ReportResponse } from '../types/api';

export function ReportsPage() {
  const toast = useToast();

  const [items, setItems] = useState<ReportResponse[]>([]);
  const [cameras, setCameras] = useState<CameraResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);
  const [periodFilter, setPeriodFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Generator form
  const [genPeriod, setGenPeriod] = useState<ReportPeriod>('DAILY');
  const [targetDate, setTargetDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [cameraScope, setCameraScope] = useState('');
  const [includeAi, setIncludeAi] = useState(true);
  const [generating, setGenerating] = useState(false);

  const [activeReport, setActiveReport] = useState<ReportResponse | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rRes, cRes] = await Promise.all([
        reportsApi.listReports({
          page,
          page_size: 10,
          period: (periodFilter || undefined) as ReportPeriod | undefined,
        }),
        camerasApi.listCameras({ page: 1, page_size: 100 }),
      ]);
      setItems(rRes.items);
      setTotal(rRes.total);
      setPages(rRes.pages);
      setCameras(cRes.items);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load safety reports.'));
    } finally {
      setLoading(false);
    }
  }, [page, periodFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleGenerate = async (evt: FormEvent) => {
    evt.preventDefault();
    setGenerating(true);
    try {
      const payload = {
        target_date: targetDate || null,
        camera_id: cameraScope || null,
        include_ai_narrative: includeAi,
      };
      const report =
        genPeriod === 'DAILY'
          ? await reportsApi.generateDailyReport(payload)
          : await reportsApi.generateWeeklyReport(payload);
      toast.push(`${genPeriod} report generated (${report.report_id}).`, 'success');
      setActiveReport(report);
      void loadData();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Report generation failed.'), 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (reportId: string) => {
    try {
      const blob = await reportsApi.downloadReportBlob(reportId);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `${reportId}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to download report.'), 'error');
    }
  };

  const columns: ColumnDef<ReportResponse>[] = [
    {
      key: 'report_id',
      header: 'Report',
      render: (row) => (
        <div>
          <span className="mono" style={{ fontWeight: 700 }}>
            {row.report_id}
          </span>
          <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
            {formatDate(row.period_start)} – {formatDate(row.period_end)}
          </div>
        </div>
      ),
    },
    {
      key: 'period',
      header: 'Period',
      render: (row) => <Badge tone="navy">{row.period}</Badge>,
    },
    {
      key: 'scope',
      header: 'Camera Scope',
      render: (row) => row.camera_scope || 'All authorized',
    },
    {
      key: 'total',
      header: 'Incidents',
      render: (row) => <strong>{row.statistics.total_incidents}</strong>,
    },
    {
      key: 'narrative',
      header: 'AI Narrative',
      render: (row) => <StatusBadge status={row.narrative_status} />,
    },
    {
      key: 'created_at',
      header: 'Generated',
      render: (row) => formatDateTime(row.created_at),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <div className="row-wrap" style={{ gap: 6 }}>
          <Button variant="secondary" size="sm" onClick={() => setActiveReport(row)}>
            <Eye size={13} /> View
          </Button>
          <Button variant="ghost" size="sm" onClick={() => void handleDownload(row.report_id)}>
            <Download size={14} />
          </Button>
        </div>
      ),
    },
  ];

  const eventChartData = activeReport
    ? Object.entries(activeReport.statistics.by_event_type).map(([name, count]) => ({
        name: formatEnumLabel(name),
        count,
      }))
    : [];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Reports &amp; Analytics</h1>
          <p className="page-subtitle">
            Generate deterministic UTC daily and weekly reports from MongoDB Atlas with optional
            Groq narrative summaries.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void loadData()}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <Card
        title={
          <>
            <FileBarChart2 size={16} /> Generate Safety Report
          </>
        }
        subtitle="Statistics are computed deterministically by the backend — the LLM never invents counts"
      >
        <form onSubmit={handleGenerate} className="stack-md">
          <div className="form-grid" style={{ gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
            <div className="form-field">
              <label className="form-label" htmlFor="rep-period">
                Period
              </label>
              <select
                id="rep-period"
                className="form-select"
                value={genPeriod}
                onChange={(e) => setGenPeriod(e.target.value as ReportPeriod)}
              >
                <option value="DAILY">Daily (UTC day)</option>
                <option value="WEEKLY">Weekly (Mon–Sun UTC)</option>
              </select>
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="rep-date">
                Target Date
              </label>
              <input
                id="rep-date"
                type="date"
                className="form-input"
                value={targetDate}
                onChange={(e) => setTargetDate(e.target.value)}
              />
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="rep-cam">
                Camera Scope
              </label>
              <select
                id="rep-cam"
                className="form-select"
                value={cameraScope}
                onChange={(e) => setCameraScope(e.target.value)}
              >
                <option value="">All authorized cameras</option>
                {cameras.map((cam) => (
                  <option key={cam.camera_id} value={cam.camera_id}>
                    {cam.camera_id}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field" style={{ justifyContent: 'flex-end' }}>
              <label className="checkbox-row" style={{ marginBottom: 10 }}>
                <input
                  type="checkbox"
                  checked={includeAi}
                  onChange={(e) => setIncludeAi(e.target.checked)}
                />
                <span>Include Groq AI narrative</span>
              </label>
            </div>
          </div>
          <div>
            <Button type="submit" loading={generating}>
              <FileBarChart2 size={15} /> Generate {genPeriod === 'DAILY' ? 'Daily' : 'Weekly'} Report
            </Button>
          </div>
        </form>
      </Card>

      <Card
        title={`Generated Reports (${total})`}
        actions={
          <div className="filters-bar">
            <select
              className="form-select"
              value={periodFilter}
              onChange={(e) => {
                setPeriodFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All periods</option>
              <option value="DAILY">DAILY</option>
              <option value="WEEKLY">WEEKLY</option>
            </select>
          </div>
        }
        flush
      >
        {loading ? (
          <PageLoader label="Loading safety reports…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.report_id}
              empty={
                <EmptyState
                  icon={<FileBarChart2 size={22} />}
                  title="No reports generated yet"
                  description="Use the generator above to compute a verified daily or weekly safety report."
                />
              }
            />
            <Pagination page={page} pages={pages} total={total} pageSize={10} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Modal
        open={Boolean(activeReport)}
        wide
        title={`Safety Report — ${activeReport?.report_id ?? ''}`}
        onClose={() => setActiveReport(null)}
        footer={
          activeReport ? (
            <>
              <Button variant="secondary" onClick={() => setActiveReport(null)}>
                Close
              </Button>
              <Button onClick={() => void handleDownload(activeReport.report_id)}>
                <Download size={14} /> Download JSON
              </Button>
            </>
          ) : undefined
        }
      >
        {activeReport && (
          <div className="stack-md">
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-label">Period</div>
                <div className="kv-value">
                  {activeReport.period} ({formatDate(activeReport.period_start)} –{' '}
                  {formatDate(activeReport.period_end)})
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Total Verified Incidents</div>
                <div className="kv-value">{activeReport.statistics.total_incidents}</div>
              </div>
            </div>

            {activeReport.statistics.data_notes.length > 0 && (
              <Alert tone="info">
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {activeReport.statistics.data_notes.map((n, idx) => (
                    <li key={idx}>{n}</li>
                  ))}
                </ul>
              </Alert>
            )}

            {eventChartData.length > 0 && (
              <div className="chart-container">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={eventChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'var(--chart-tick)' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: 'var(--chart-tick)' }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: 'var(--chart-tooltip-bg)',
                        borderColor: 'var(--chart-tooltip-border)',
                        color: 'var(--chart-tooltip-text)',
                        borderRadius: 8,
                      }}
                    />
                    <Bar dataKey="count" fill="#f97316" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            {activeReport.statistics.repeated_patterns.length > 0 && (
              <div className="stack-md" style={{ gap: 6 }}>
                <h3 style={{ fontSize: 13.5, color: 'var(--text-heading)' }}>Repeated Patterns</h3>
                {activeReport.statistics.repeated_patterns.map((p, idx) => (
                  <div key={idx} className="citation-item row-between">
                    <span>
                      <strong className="mono">{p.camera_id}</strong> —{' '}
                      {formatEnumLabel(p.event_type)}
                    </span>
                    <Badge tone="danger">{p.count} occurrences</Badge>
                  </div>
                ))}
              </div>
            )}

            {activeReport.narrative_warning && (
              <Alert tone="warning">{activeReport.narrative_warning}</Alert>
            )}

            {activeReport.narrative && (
              <div className="stack-md" style={{ gap: 6 }}>
                <h3 style={{ fontSize: 13.5, color: 'var(--text-heading)' }}>
                  AI Narrative ({activeReport.model ?? 'Groq'})
                </h3>
                <div className="narrative-box">{activeReport.narrative}</div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}

import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  BookOpen,
  Image as ImageIcon,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import * as incidentsApi from '../api/incidents';
import { Badge, SeverityBadge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { extractErrorMessage } from '../lib/errors';
import { formatBytes, formatDateTime, formatEnumLabel, formatPercent } from '../lib/format';
import type {
  EvidenceResponse,
  IncidentExplanationResponse,
  IncidentResponse,
  IncidentStatus,
} from '../types/api';

const STATUSES: IncidentStatus[] = ['OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'DISMISSED'];

export function IncidentDetailPage() {
  const { incidentId } = useParams<{ incidentId: string }>();
  const toast = useToast();

  const [incident, setIncident] = useState<IncidentResponse | null>(null);
  const [evidenceList, setEvidenceList] = useState<EvidenceResponse[]>([]);
  const [imageUrls, setImageUrls] = useState<Record<string, string>>({});
  const [explanation, setExplanation] = useState<IncidentExplanationResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [generatingExplain, setGeneratingExplain] = useState(false);

  const loadIncident = useCallback(async () => {
    if (!incidentId) return;
    setLoading(true);
    setError(null);
    try {
      const [inc, evs] = await Promise.all([
        incidentsApi.getIncident(incidentId),
        incidentsApi.listIncidentEvidence(incidentId),
      ]);
      setIncident(inc);
      setEvidenceList(evs);

      try {
        const exp = await incidentsApi.getIncidentExplanation(incidentId);
        setExplanation(exp);
      } catch {
        setExplanation(null);
      }

      const urls: Record<string, string> = {};
      await Promise.all(
        evs.map(async (ev) => {
          try {
            const blob = await incidentsApi.fetchEvidenceBlob(incidentId, ev.evidence_id);
            urls[ev.evidence_id] = URL.createObjectURL(blob);
          } catch {
            // Skip unreadable image silently and show fallback text.
          }
        }),
      );
      setImageUrls((prev) => {
        Object.values(prev).forEach((u) => URL.revokeObjectURL(u));
        return urls;
      });
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to load incident details.'));
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  useEffect(() => {
    void loadIncident();
    return () => {
      setImageUrls((prev) => {
        Object.values(prev).forEach((u) => URL.revokeObjectURL(u));
        return {};
      });
    };
  }, [loadIncident]);

  const handleStatusChange = async (next: IncidentStatus) => {
    if (!incident) return;
    setUpdatingStatus(true);
    try {
      const updated = await incidentsApi.updateIncidentStatus(incident.incident_id, next);
      setIncident(updated);
      toast.push(`Incident status updated to ${next}.`, 'success');
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to update status.'), 'error');
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleExplain = async (forceRegenerate = false) => {
    if (!incident) return;
    setGeneratingExplain(true);
    try {
      const res = await incidentsApi.explainIncident(incident.incident_id, {
        force_regenerate: forceRegenerate,
      });
      setExplanation(res);
      toast.push(
        res.cached ? 'Loaded cached AI explanation.' : 'Generated grounded AI explanation.',
        'success',
      );
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to generate AI explanation.'), 'error');
    } finally {
      setGeneratingExplain(false);
    }
  };

  if (loading) {
    return <PageLoader label="Loading incident investigation data…" />;
  }

  if (error || !incident) {
    return (
      <div className="stack-md">
        <Link to="/incidents" className="btn btn-secondary btn-sm" style={{ alignSelf: 'flex-start' }}>
          <ArrowLeft size={14} /> Back to Incidents
        </Link>
        <Alert tone="error">{error ?? 'Incident not found.'}</Alert>
      </div>
    );
  }

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div className="stack-md" style={{ gap: 6 }}>
          <Link
            to="/incidents"
            style={{ fontSize: 12.5, fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 5 }}
          >
            <ArrowLeft size={14} /> Back to Incidents
          </Link>
          <div className="row-wrap">
            <h1 className="page-title">{formatEnumLabel(incident.event_type)}</h1>
            <SeverityBadge severity={incident.severity} />
            <StatusBadge status={incident.status} />
          </div>
          <p className="page-subtitle mono">{incident.incident_id}</p>
        </div>

        <div className="page-actions">
          <select
            aria-label="Update incident status"
            className="form-select"
            style={{ width: 170 }}
            value={incident.status}
            disabled={updatingStatus}
            onChange={(e) => void handleStatusChange(e.target.value as IncidentStatus)}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid-asymmetric">
        <Card
          title={
            <>
              <ImageIcon size={16} /> Captured Evidence ({evidenceList.length})
            </>
          }
          subtitle="Authenticated download via /api/v1/incidents/{id}/evidence/{ev_id}/file"
        >
          {evidenceList.length === 0 ? (
            <EmptyState
              icon={<ImageIcon size={22} />}
              title="No evidence frames attached"
              description="No image file was recorded for this incident."
            />
          ) : (
            <div className="stack-md">
              {evidenceList.map((ev) => (
                <div key={ev.evidence_id} className="stack-md" style={{ gap: 8 }}>
                  <div className="evidence-frame">
                    {imageUrls[ev.evidence_id] ? (
                      <img src={imageUrls[ev.evidence_id]} alt={`Evidence ${ev.evidence_id}`} />
                    ) : (
                      <span style={{ color: '#94a3b8', fontSize: 13 }}>
                        Evidence image could not be loaded.
                      </span>
                    )}
                  </div>
                  <div className="row-between" style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                    <span className="mono">{ev.evidence_id}</span>
                    <span>
                      {ev.width}×{ev.height} · {formatBytes(ev.size_bytes)} · Frame {ev.frame_index}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card title="Incident Record" subtitle="Deterministic observation & rule metadata">
          <div className="stack-md">
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-label">Camera ID</div>
                <div className="kv-value mono">{incident.camera_id}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Video ID</div>
                <div className="kv-value mono" style={{ fontSize: 12 }}>
                  {incident.video_id}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Zone ID</div>
                <div className="kv-value mono">{incident.zone_id ?? 'Global'}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Detection Confidence</div>
                <div className="kv-value">{formatPercent(incident.confidence)}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Rule Triggered</div>
                <div className="kv-value">{incident.rule_name}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Temporary Track ID</div>
                <div className="kv-value mono">
                  {incident.track_id !== null ? `#${incident.track_id}` : '—'}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Timestamp</div>
                <div className="kv-value">{formatDateTime(incident.timestamp)}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Frame / Offset</div>
                <div className="kv-value">
                  #{incident.frame_index} ({incident.timestamp_seconds.toFixed(2)}s)
                </div>
              </div>
            </div>
            <Alert tone="info">
              Temporary ByteTrack IDs are short-lived visual tracks within a single video — they do{' '}
              <strong>not</strong> represent verified worker identities.
            </Alert>
            <div className="kv-item">
              <div className="kv-label">Rule Finding</div>
              <div className="kv-value" style={{ fontWeight: 400 }}>
                {incident.details}
              </div>
            </div>
          </div>
        </Card>
      </div>

      <Card
        title={
          <>
            <Sparkles size={16} style={{ color: 'var(--orange-500)' }} /> Grounded AI Incident
            Explanation
          </>
        }
        subtitle={
          explanation
            ? `Model: ${explanation.model} · Generated ${formatDateTime(explanation.generated_at)}`
            : 'Uses Groq Cloud + retrieved safety manual excerpts when available'
        }
        actions={
          explanation ? (
            <Button
              variant="secondary"
              size="sm"
              loading={generatingExplain}
              onClick={() => void handleExplain(true)}
            >
              <RefreshCw size={14} /> Regenerate
            </Button>
          ) : (
            <Button size="sm" loading={generatingExplain} onClick={() => void handleExplain(false)}>
              <Sparkles size={14} /> Generate Explanation
            </Button>
          )
        }
      >
        {!explanation ? (
          <EmptyState
            icon={<Sparkles size={22} />}
            title="No AI explanation generated yet"
            description="Generate an explanation grounded in this verified incident record, rule configuration, and uploaded safety documents."
            action={
              <Button loading={generatingExplain} onClick={() => void handleExplain(false)}>
                <Sparkles size={14} /> Generate AI Explanation
              </Button>
            }
          />
        ) : (
          <div className="stack-md">
            <div className="row-wrap">
              <Badge tone={explanation.grounded_in_documents ? 'success' : 'warning'}>
                {explanation.grounded_in_documents
                  ? 'Grounded in uploaded documents'
                  : 'No document excerpts matched'}
              </Badge>
              {explanation.cached && <Badge tone="navy">Cached</Badge>}
            </div>
            {explanation.retrieval_warning && (
              <Alert tone="warning">{explanation.retrieval_warning}</Alert>
            )}
            <div className="narrative-box">{explanation.explanation}</div>

            {explanation.sources.length > 0 && (
              <div className="stack-md" style={{ gap: 8 }}>
                <h3 style={{ fontSize: 13.5, display: 'flex', alignItems: 'center', gap: 6 }}>
                  <BookOpen size={15} /> Retrieved Document Sources ({explanation.sources.length})
                </h3>
                {explanation.sources.map((src) => (
                  <div key={src.chunk_id} className="citation-item">
                    <div className="row-between" style={{ marginBottom: 4 }}>
                      <strong>
                        {src.document_title}{' '}
                        {src.page_number !== null ? `(p. ${src.page_number})` : `(chunk ${src.chunk_index})`}
                      </strong>
                      <span className="mono" style={{ fontSize: 11 }}>
                        score {src.score.toFixed(3)}
                      </span>
                    </div>
                    <div style={{ color: 'var(--text-secondary)' }}>{src.snippet}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}

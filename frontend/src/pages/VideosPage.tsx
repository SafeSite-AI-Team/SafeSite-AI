import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import {
  Cpu,
  Eye,
  Play,
  RefreshCw,
  Upload,
  Video,
} from 'lucide-react';
import * as camerasApi from '../api/cameras';
import * as videosApi from '../api/videos';
import { Badge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, Pagination, type ColumnDef } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { Modal } from '../components/ui/Modal';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { extractErrorMessage } from '../lib/errors';
import { formatBytes, formatDateTime, formatDuration } from '../lib/format';
import type {
  CameraResponse,
  ModelCapabilitiesSchema,
  ModelStatusResponse,
  VideoResponse,
  VideoStatus,
  WorkersStatusResponse,
} from '../types/api';

function hasKnownCapabilities(caps: ModelCapabilitiesSchema | undefined): boolean {
  if (!caps) return false;
  return (
    Array.isArray(caps.class_names) ||
    typeof caps.supports_person === 'boolean' ||
    typeof caps.can_validate_helmet === 'boolean' ||
    typeof caps.can_validate_vest === 'boolean'
  );
}

function CapabilitySupportBadge({
  supported,
  label,
}: {
  supported: boolean | undefined;
  label?: string;
}) {
  if (typeof supported !== 'boolean') {
    return <Badge tone="neutral">{label ?? 'Unknown'}</Badge>;
  }
  return supported ? (
    <Badge tone="success">{label ?? 'Supported'}</Badge>
  ) : (
    <Badge tone="warning">{label ?? 'Unsupported'}</Badge>
  );
}

function getCapabilityWarnings(
  caps: ModelCapabilitiesSchema | undefined,
  modelStatus: ModelStatusResponse | null,
): string[] {
  if (!hasKnownCapabilities(caps)) {
    if (modelStatus && modelStatus.status !== 'ready') {
      return [
        `Model capabilities are unknown. Current detector status is ${modelStatus.status.toUpperCase()}; live status checks do not load YOLO weights or invent class names.`,
      ];
    }
    return [
      'Model class names and PPE capabilities are unknown until this video is processed with a loaded model.',
    ];
  }

  const messages: string[] = [];
  if (caps?.supports_person === false) {
    messages.push('Person/worker detection is unsupported by this model.');
  }
  if (caps?.can_validate_helmet === false) {
    messages.push('Helmet validation is unsupported (missing helmet/no-helmet classes).');
  } else if (caps?.supports_helmet === true && caps?.supports_no_helmet === false) {
    messages.push(
      'Helmet check uses positive helmet detection only (no explicit no-helmet class), which can increase false positives under occlusion.',
    );
  }
  if (caps?.can_validate_vest === false) {
    messages.push('Reflective vest validation is unsupported (missing vest/no-vest classes).');
  } else if (caps?.supports_vest === true && caps?.supports_no_vest === false) {
    messages.push(
      'Reflective vest check uses positive vest detection only (no explicit no-vest class), which can increase false positives under occlusion.',
    );
  }
  return messages;
}

export function VideosPage() {
  const toast = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [items, setItems] = useState<VideoResponse[]>([]);
  const [cameras, setCameras] = useState<CameraResponse[]>([]);
  const [modelStatus, setModelStatus] = useState<ModelStatusResponse | null>(null);
  const [workersStatus, setWorkersStatus] = useState<WorkersStatusResponse | null>(null);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);
  const [cameraFilter, setCameraFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Upload form
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadCameraId, setUploadCameraId] = useState('');
  const [uploadDesc, setUploadDesc] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragging, setDragging] = useState(false);

  // Process modal
  const [processingTarget, setProcessingTarget] = useState<VideoResponse | null>(null);
  const [frameInterval, setFrameInterval] = useState(5);
  const [confidenceThreshold, setConfidenceThreshold] = useState(0.35);
  const [enableTracking, setEnableTracking] = useState(true);
  const [maxFrames, setMaxFrames] = useState('');
  const [runningProcess, setRunningProcess] = useState(false);

  // Details modal
  const [viewing, setViewing] = useState<VideoResponse | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [vRes, cRes, mRes, wRes] = await Promise.all([
        videosApi.listVideos({
          page,
          page_size: 10,
          camera_id: cameraFilter || undefined,
          status: (statusFilter || undefined) as VideoStatus | undefined,
        }),
        camerasApi.listCameras({ page: 1, page_size: 100 }),
        videosApi.getModelStatus().catch(() => null),
        videosApi.getWorkersStatus().catch(() => null),
      ]);
      setItems(vRes.items);
      setTotal(vRes.total);
      setPages(vRes.pages);
      setCameras(cRes.items);
      setModelStatus(mRes);
      setWorkersStatus(wRes);
      if (cRes.items.length > 0) {
        setUploadCameraId((prev) => prev || cRes.items[0].camera_id);
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load videos.'));
    } finally {
      setLoading(false);
    }
  }, [page, cameraFilter, statusFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleUpload = async (evt: FormEvent) => {
    evt.preventDefault();
    if (!selectedFile) {
      toast.push('Please select a video file to upload.', 'error');
      return;
    }
    if (!uploadCameraId) {
      toast.push('Please register and select a camera first.', 'error');
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    try {
      const created = await videosApi.uploadVideo(
        selectedFile,
        uploadCameraId,
        uploadDesc,
        setUploadProgress,
      );
      toast.push(`Uploaded ${created.original_filename} (${created.video_id}).`, 'success');
      setSelectedFile(null);
      setUploadDesc('');
      setUploadProgress(0);
      if (fileInputRef.current) fileInputRef.current.value = '';
      void loadData();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Video upload failed.'), 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleProcess = async () => {
    if (!processingTarget) return;
    setRunningProcess(true);
    try {
      const opts = {
        frame_interval: frameInterval,
        confidence_threshold: confidenceThreshold,
        enable_tracking: enableTracking,
        ...(maxFrames.trim() ? { max_frames: Number(maxFrames) } : {}),
      };
      const res = await videosApi.processVideo(processingTarget.video_id, opts);
      toast.push(
        `Processed ${res.processing_summary.sampled_frames} frames · ${res.processing_summary.incidents_created} incident(s) created.`,
        'success',
      );
      setProcessingTarget(null);
      setViewing(res.video);
      void loadData();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Video processing failed.'), 'error');
      void loadData();
    } finally {
      setRunningProcess(false);
    }
  };

  const columns: ColumnDef<VideoResponse>[] = [
    {
      key: 'video',
      header: 'Video File',
      render: (row) => (
        <div>
          <div style={{ fontWeight: 600 }}>{row.original_filename}</div>
          <div className="mono" style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
            {row.video_id}
          </div>
        </div>
      ),
    },
    {
      key: 'camera',
      header: 'Camera',
      render: (row) => <span className="mono">{row.camera_id}</span>,
    },
    {
      key: 'metadata',
      header: 'Specs',
      render: (row) =>
        row.metadata ? (
          <span style={{ fontSize: 12.5 }}>
            {row.metadata.width}×{row.metadata.height} · {row.metadata.fps} fps ·{' '}
            {formatDuration(row.metadata.duration_seconds)}
          </span>
        ) : (
          '—'
        ),
    },
    {
      key: 'size',
      header: 'Size',
      render: (row) => formatBytes(row.size_bytes),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'summary',
      header: 'Incidents',
      render: (row) =>
        row.processing_summary ? row.processing_summary.incidents_created : '—',
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <div className="row-wrap" style={{ gap: 6 }}>
          <Button variant="ghost" size="sm" onClick={() => setViewing(row)} title="View details">
            <Eye size={14} />
          </Button>
          <Button
            variant="navy"
            size="sm"
            onClick={() => {
              setFrameInterval(5);
              setConfidenceThreshold(modelStatus?.confidence_threshold ?? 0.35);
              setEnableTracking(true);
              setMaxFrames('');
              setProcessingTarget(row);
            }}
          >
            <Play size={13} /> Process
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Videos &amp; Computer Vision</h1>
          <p className="page-subtitle">
            Upload site recordings (MP4, AVI, MOV, MKV, WEBM) and trigger OpenCV + YOLO safety
            validation.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void loadData()}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </div>

      {modelStatus && modelStatus.status !== 'ready' && modelStatus.status !== 'configured' && (
        <Alert tone="warning">
          <strong>YOLO model status: {modelStatus.status.toUpperCase()}.</strong>{' '}
          {modelStatus.message} Video uploads and metadata probing still work; processing will
          return HTTP 503 until a trained PPE <code>.pt</code> model and <code>ultralytics</code>{' '}
          are configured.
        </Alert>
      )}

      {modelStatus && modelStatus.status === 'configured' && (
        <Alert tone="info">
          <strong>Isolated Vision Worker Ready (Lazy Start):</strong> {modelStatus.message}
        </Alert>
      )}

      {error && <Alert tone="error">{error}</Alert>}

      <div className="grid-asymmetric">
        <Card
          title={
            <>
              <Upload size={16} /> Upload Recorded Site Video
            </>
          }
          subtitle="Files are validated server-side and stored with generated UUID filenames"
        >
          <form onSubmit={handleUpload} className="stack-md">
            <div
              className={`dropzone ${dragging ? 'dragging' : ''}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                const dropped = e.dataTransfer.files?.[0];
                if (dropped) setSelectedFile(dropped);
              }}
            >
              <Upload size={26} style={{ color: 'var(--orange-500)' }} />
              <div style={{ fontWeight: 600, color: 'var(--text-heading)' }}>
                {selectedFile ? selectedFile.name : 'Click to select or drag & drop video'}
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                {selectedFile
                  ? `${formatBytes(selectedFile.size)} · Ready to upload`
                  : 'Accepted: .mp4, .avi, .mov, .mkv, .webm'}
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".mp4,.avi,.mov,.mkv,.webm,video/*"
                hidden
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              />
            </div>

            <div className="form-grid">
              <div className="form-field">
                <label className="form-label" htmlFor="vid-cam">
                  Camera *
                </label>
                <select
                  id="vid-cam"
                  className="form-select"
                  required
                  value={uploadCameraId}
                  onChange={(e) => setUploadCameraId(e.target.value)}
                >
                  {cameras.length === 0 && <option value="">No cameras available</option>}
                  {cameras.map((cam) => (
                    <option key={cam.camera_id} value={cam.camera_id}>
                      {cam.camera_id} — {cam.camera_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="vid-desc">
                  Description (optional)
                </label>
                <input
                  id="vid-desc"
                  className="form-input"
                  value={uploadDesc}
                  onChange={(e) => setUploadDesc(e.target.value)}
                  placeholder="Shift A crane inspection clip"
                />
              </div>
            </div>

            {uploading && (
              <div className="stack-md" style={{ gap: 6 }}>
                <div className="row-between" style={{ fontSize: 12 }}>
                  <span>Uploading video…</span>
                  <strong>{uploadProgress}%</strong>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${uploadProgress}%` }} />
                </div>
              </div>
            )}

            <Button type="submit" loading={uploading} disabled={!selectedFile || !uploadCameraId}>
              <Upload size={15} /> Upload Video
            </Button>
          </form>
        </Card>

        <Card
          title={
            <>
              <Cpu size={16} /> CV Detector Readiness
            </>
          }
          subtitle="Config & file check only (/api/v1/videos/model-status) — does not load YOLO weights"
        >
          {modelStatus ? (
            <div className="stack-md" style={{ gap: 10 }}>
              <div className="kv-grid">
                <div className="kv-item">
                  <div className="kv-label">Model Status</div>
                  <div className="kv-value">
                    <StatusBadge status={modelStatus.status} />
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-label">Model Loaded</div>
                  <div className="kv-value">
                    {modelStatus.model_loaded ? 'Loaded (in worker)' : 'Not loaded'}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-label">Vision Worker</div>
                  <div className="kv-value">
                    {workersStatus?.vision.worker_running
                      ? `Running (${workersStatus.vision.status})`
                      : 'Stopped (lazy start)'}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-label">Embedding Worker (RAG)</div>
                  <div className="kv-value">
                    {workersStatus?.embedding.worker_running
                      ? workersStatus.embedding.model_loaded
                        ? `Loaded (${workersStatus.embedding.embedding_dim ?? '?'}d)`
                        : 'Running (idle)'
                      : 'Stopped (lazy start)'}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-label">Weights File</div>
                  <div className="kv-value mono" style={{ fontSize: 12 }}>
                    {modelStatus.model_file ?? 'Unconfigured'}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-label">Arch / Device</div>
                  <div className="kv-value mono" style={{ fontSize: 12 }}>
                    {modelStatus.model_architecture ?? '—'} · {modelStatus.device ?? '—'}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-label">Tracker</div>
                  <div className="kv-value mono" style={{ fontSize: 12 }}>
                    {modelStatus.tracker}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-label">Conf / IOU</div>
                  <div className="kv-value">
                    {modelStatus.confidence_threshold} / {modelStatus.iou_threshold}
                  </div>
                </div>
              </div>
              {modelStatus.class_names && modelStatus.class_names.length > 0 && (
                <div className="kv-item">
                  <div className="kv-label">Loaded Model Classes</div>
                  <div className="row-wrap" style={{ marginTop: 4, gap: 5 }}>
                    {modelStatus.class_names.map((cls) => (
                      <Badge key={cls} tone="navy">
                        {cls}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
              {(modelStatus.last_error ||
                workersStatus?.vision.last_error ||
                workersStatus?.embedding.last_error) && (
                <Alert tone="error">
                  {modelStatus.last_error ||
                    workersStatus?.vision.last_error ||
                    workersStatus?.embedding.last_error}
                </Alert>
              )}
              {workersStatus?.api_process_isolation && (
                <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
                  API OpenMP isolation:{' '}
                  <strong>
                    {workersStatus.api_process_isolation.isolated
                      ? 'Isolated (FAISS only in API process)'
                      : 'Warning: Torch module detected in API process'}
                  </strong>
                </div>
              )}
            </div>
          ) : (
            <Alert tone="warning">Unable to retrieve model status.</Alert>
          )}
        </Card>
      </div>

      <Card
        title={
          <>
            <Video size={16} /> Uploaded Videos ({total})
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
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              <option value="UPLOADED">UPLOADED</option>
              <option value="PROCESSING">PROCESSING</option>
              <option value="COMPLETED">COMPLETED</option>
              <option value="FAILED">FAILED</option>
            </select>
          </div>
        }
        flush
      >
        {loading ? (
          <PageLoader label="Loading uploaded videos…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.video_id}
              empty={
                <EmptyState
                  icon={<Video size={22} />}
                  title="No uploaded videos"
                  description="Upload a recorded site video above to inspect metadata or run safety detection."
                />
              }
            />
            <Pagination page={page} pages={pages} total={total} pageSize={10} onPageChange={setPage} />
          </>
        )}
      </Card>

      {/* Process Video Modal */}
      <Modal
        open={Boolean(processingTarget)}
        title={`Process Video — ${processingTarget?.original_filename ?? ''}`}
        onClose={() => setProcessingTarget(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setProcessingTarget(null)}>
              Cancel
            </Button>
            <Button onClick={() => void handleProcess()} loading={runningProcess}>
              <Play size={14} /> Run Processing
            </Button>
          </>
        }
      >
        <div className="stack-md">
          {modelStatus?.status !== 'ready' && modelStatus?.status !== 'configured' && (
            <Alert tone="warning">
              The backend reports <strong>{modelStatus?.status ?? 'unconfigured'}</strong>. Running
              processing will fail truthfully with HTTP 503 until weights are configured.
            </Alert>
          )}
          <div className="form-grid">
            <div className="form-field">
              <label className="form-label" htmlFor="proc-interval">
                Frame Interval
              </label>
              <input
                id="proc-interval"
                type="number"
                min={1}
                max={300}
                className="form-input"
                value={frameInterval}
                onChange={(e) => setFrameInterval(Number(e.target.value) || 1)}
              />
              <span className="form-hint">Process 1 out of every N frames.</span>
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="proc-conf">
                Confidence Threshold
              </label>
              <input
                id="proc-conf"
                type="number"
                min={0.05}
                max={1}
                step={0.05}
                className="form-input"
                value={confidenceThreshold}
                onChange={(e) => setConfidenceThreshold(Number(e.target.value) || 0.35)}
              />
            </div>
            <div className="form-field">
              <label className="form-label" htmlFor="proc-max">
                Max Sampled Frames (optional)
              </label>
              <input
                id="proc-max"
                type="number"
                min={1}
                max={10000}
                className="form-input"
                placeholder="Entire video"
                value={maxFrames}
                onChange={(e) => setMaxFrames(e.target.value)}
              />
            </div>
            <div className="form-field" style={{ justifyContent: 'center' }}>
              <label className="checkbox-row" style={{ marginTop: 18 }}>
                <input
                  type="checkbox"
                  checked={enableTracking}
                  onChange={(e) => setEnableTracking(e.target.checked)}
                />
                <span>Enable ByteTrack worker tracking</span>
              </label>
            </div>
          </div>
        </div>
      </Modal>

      {/* Video Details Modal */}
      <Modal
        open={Boolean(viewing)}
        wide
        title={`Video Details — ${viewing?.original_filename ?? ''}`}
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
                <div className="kv-label">Video ID</div>
                <div className="kv-value mono">{viewing.video_id}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Status</div>
                <div className="kv-value">
                  <StatusBadge status={viewing.status} />
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Camera</div>
                <div className="kv-value mono">{viewing.camera_id}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Uploaded</div>
                <div className="kv-value">{formatDateTime(viewing.created_at)}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Dimensions &amp; FPS</div>
                <div className="kv-value">
                  {viewing.metadata
                    ? `${viewing.metadata.width}×${viewing.metadata.height} @ ${viewing.metadata.fps} fps`
                    : '—'}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Duration / Frames</div>
                <div className="kv-value">
                  {viewing.metadata
                    ? `${formatDuration(viewing.metadata.duration_seconds)} (${viewing.metadata.frame_count} frames)`
                    : '—'}
                </div>
              </div>
            </div>

            {viewing.error_message && <Alert tone="error">{viewing.error_message}</Alert>}

            {/* Model Readiness & PPE Capabilities */}
            {(() => {
              const caps = viewing.processing_summary?.capabilities;
              const known = hasKnownCapabilities(caps);
              const classNames = Array.isArray(caps?.class_names) ? caps.class_names : null;
              const capWarnings = getCapabilityWarnings(caps, modelStatus);
              const helmetSupported =
                typeof caps?.can_validate_helmet === 'boolean'
                  ? caps.can_validate_helmet
                  : typeof caps?.supports_person === 'boolean'
                    ? Boolean(
                        caps.supports_person && (caps.supports_helmet || caps.supports_no_helmet),
                      )
                    : undefined;
              const vestSupported =
                typeof caps?.can_validate_vest === 'boolean'
                  ? caps.can_validate_vest
                  : typeof caps?.supports_person === 'boolean'
                    ? Boolean(caps.supports_person && (caps.supports_vest || caps.supports_no_vest))
                    : undefined;

              return (
                <div className="stack-md">
                  <div className="row-between">
                    <h3 style={{ fontSize: 14, color: 'var(--text-heading)' }}>
                      Model Readiness &amp; PPE Capabilities
                    </h3>
                    <StatusBadge status={modelStatus?.status ?? 'unavailable'} />
                  </div>

                  <div className="kv-grid">
                    <div className="kv-item">
                      <div className="kv-label">Model Readiness</div>
                      <div className="kv-value" style={{ fontSize: 12.5, fontWeight: 500 }}>
                        {modelStatus?.message ?? 'Unable to retrieve model status.'}
                      </div>
                    </div>
                    <div className="kv-item">
                      <div className="kv-label">Person Detection</div>
                      <div className="kv-value">
                        <CapabilitySupportBadge supported={caps?.supports_person} />
                      </div>
                    </div>
                    <div className="kv-item">
                      <div className="kv-label">Helmet Validation</div>
                      <div className="kv-value">
                        <CapabilitySupportBadge supported={helmetSupported} />
                      </div>
                    </div>
                    <div className="kv-item">
                      <div className="kv-label">Reflective Vest Validation</div>
                      <div className="kv-value">
                        <CapabilitySupportBadge supported={vestSupported} />
                      </div>
                    </div>
                  </div>

                  <div className="kv-item">
                    <div className="kv-label">Available Model Classes</div>
                    {!known || classNames === null ? (
                      <div className="kv-value" style={{ fontSize: 12.5, fontWeight: 500 }}>
                        Unknown — YOLO weights are not loaded during status checks. Process a video
                        with a configured model to inspect advertised class names.
                      </div>
                    ) : classNames.length === 0 ? (
                      <div className="kv-value" style={{ fontSize: 12.5, fontWeight: 500 }}>
                        No class names were reported by this processing run.
                      </div>
                    ) : (
                      <div className="row-wrap" style={{ marginTop: 6, gap: 6 }}>
                        {classNames.map((name) => (
                          <Badge key={name} tone="navy">
                            {name}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>

                  {capWarnings.length > 0 && (
                    <Alert tone={modelStatus?.status === 'ready' && !known ? 'info' : 'warning'}>
                      <ul style={{ margin: 0, paddingLeft: 18 }}>
                        {capWarnings.map((w, idx) => (
                          <li key={idx}>{w}</li>
                        ))}
                      </ul>
                    </Alert>
                  )}
                </div>
              );
            })()}

            {viewing.processing_summary && (
              <div className="stack-md">
                <h3 style={{ fontSize: 14, color: 'var(--text-heading)' }}>Processing Summary</h3>
                <div className="kv-grid">
                  <div className="kv-item">
                    <div className="kv-label">Model</div>
                    <div className="kv-value mono">{viewing.processing_summary.model_name}</div>
                  </div>
                  <div className="kv-item">
                    <div className="kv-label">Sampled Frames</div>
                    <div className="kv-value">{viewing.processing_summary.sampled_frames}</div>
                  </div>
                  <div className="kv-item">
                    <div className="kv-label">Model Detections (Observations)</div>
                    <div className="kv-value">{viewing.processing_summary.detections_recorded}</div>
                  </div>
                  <div className="kv-item">
                    <div className="kv-label">Rule Engine Incidents / Evidence</div>
                    <div className="kv-value">
                      {viewing.processing_summary.incidents_created} incidents ·{' '}
                      {viewing.processing_summary.evidence_saved} frames
                    </div>
                  </div>
                </div>
                <Alert tone="info">
                  Raw object-detection counts and confidence scores reflect model observations only.
                  Incidents are recorded separately when enabled deterministic safety rules pass
                  temporal validation.
                </Alert>
                {viewing.processing_summary.warnings.length > 0 && (
                  <Alert tone="warning">
                    <ul style={{ margin: 0, paddingLeft: 18 }}>
                      {viewing.processing_summary.warnings.map((w, idx) => (
                        <li key={idx}>{w}</li>
                      ))}
                    </ul>
                  </Alert>
                )}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}

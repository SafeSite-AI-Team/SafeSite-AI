import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as camerasApi from '../api/cameras';
import * as videosApi from '../api/videos';
import { ToastProvider } from '../components/ui/Toast';
import { VideosPage } from '../pages/VideosPage';
import type { ModelStatusResponse, VideoResponse } from '../types/api';

vi.mock('../api/cameras');
vi.mock('../api/videos');

const BASE_CAMERA = {
  id: 'c-1',
  camera_id: 'CAM-01',
  camera_name: 'Main Gate',
  location: 'North Entry',
  description: null,
  camera_type: 'VIDEO_FILE' as const,
  stream_url: null,
  has_stream_credentials: false,
  status: 'UNKNOWN' as const,
  assigned_supervisor_ids: [],
  created_at: '2026-12-20T08:00:00Z',
  updated_at: '2026-12-20T08:00:00Z',
};

const makeVideo = (overrides: Partial<VideoResponse>): VideoResponse => ({
  id: 'v-1',
  video_id: 'vid_test_01',
  camera_id: 'CAM-01',
  original_filename: 'site_clip.mp4',
  content_type: 'video/mp4',
  file_extension: '.mp4',
  size_bytes: 102400,
  sha256: 'abc123',
  description: null,
  status: 'UPLOADED',
  uploaded_by: 'u-1',
  metadata: {
    width: 1280,
    height: 720,
    fps: 25,
    frame_count: 100,
    duration_seconds: 4,
  },
  processing_summary: null,
  error_message: null,
  created_at: '2026-12-23T08:00:00Z',
  updated_at: '2026-12-23T08:00:00Z',
  processed_at: null,
  ...overrides,
});

const UNCONFIGURED_STATUS: ModelStatusResponse = {
  status: 'unconfigured',
  configured: false,
  model_file: null,
  weights_exist: false,
  ultralytics_installed: false,
  tracker: 'bytetrack.yaml',
  confidence_threshold: 0.35,
  iou_threshold: 0.45,
  message: 'YOLO_MODEL_PATH is not set in backend/.env.',
};

const READY_STATUS: ModelStatusResponse = {
  status: 'ready',
  configured: true,
  model_file: 'ppe_site.pt',
  weights_exist: true,
  ultralytics_installed: true,
  tracker: 'bytetrack.yaml',
  confidence_threshold: 0.35,
  iou_threshold: 0.45,
  message: 'Model weights and Ultralytics package are available.',
};

const STOPPED_WORKERS = {
  vision: {
    status: 'stopped',
    worker_running: false,
    pid: null,
    model_loaded: false,
    model_architecture: null,
    device: null,
    class_names: null,
    capabilities: null,
    last_error: null,
  },
  embedding: {
    status: 'stopped',
    worker_running: false,
    pid: null,
    model_name: 'sentence-transformers/all-MiniLM-L6-v2',
    model_loaded: false,
    embedding_dim: null,
    device: null,
    last_error: null,
  },
  api_process_isolation: {
    faiss_in_api_process: true,
    forbidden_torch_modules_loaded: [],
    isolated: true,
  },
};

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <VideosPage />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe('VideosPage PPE model capability visibility', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(videosApi.getWorkersStatus).mockResolvedValue(STOPPED_WORKERS);
    vi.mocked(camerasApi.listCameras).mockResolvedValue({
      items: [BASE_CAMERA],
      total: 1,
      page: 1,
      page_size: 100,
      pages: 1,
    });
  });

  it('handles unconfigured models honestly with Unknown capabilities and no invented classes', async () => {
    vi.mocked(videosApi.getModelStatus).mockResolvedValue(UNCONFIGURED_STATUS);
    vi.mocked(videosApi.listVideos).mockResolvedValue({
      items: [makeVideo({})],
      total: 1,
      page: 1,
      page_size: 10,
      pages: 1,
    });

    const user = userEvent.setup();
    renderPage();

    const viewBtn = await screen.findByTitle('View details');
    await user.click(viewBtn);

    const dialog = await screen.findByRole('dialog', { name: /Video Details — site_clip\.mp4/i });
    expect(within(dialog).getByText('Model Readiness & PPE Capabilities')).toBeInTheDocument();
    expect(within(dialog).getAllByText('Unknown')).toHaveLength(3);
    expect(
      within(dialog).getByText(/YOLO weights are not loaded during status checks/i),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Current detector status is UNCONFIGURED/i),
    ).toBeInTheDocument();
  });

  it('displays class names, partial PPE support warnings, and separates detections from rules', async () => {
    vi.mocked(videosApi.getModelStatus).mockResolvedValue(READY_STATUS);
    vi.mocked(videosApi.listVideos).mockResolvedValue({
      items: [
        makeVideo({
          status: 'COMPLETED',
          processing_summary: {
            model_name: 'helmet_only.pt',
            tracker: 'bytetrack.yaml',
            frame_interval: 5,
            sampled_frames: 20,
            detections_recorded: 14,
            incidents_created: 2,
            evidence_saved: 2,
            capabilities: {
              class_names: ['person', 'helmet'],
              supports_person: true,
              supports_helmet: true,
              supports_no_helmet: false,
              supports_vest: false,
              supports_no_vest: false,
              can_validate_helmet: true,
              can_validate_vest: false,
            },
            warnings: ['Reflective vest validation skipped by backend.'],
          },
        }),
      ],
      total: 1,
      page: 1,
      page_size: 10,
      pages: 1,
    });

    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByTitle('View details'));
    const dialog = await screen.findByRole('dialog', { name: /Video Details — site_clip\.mp4/i });

    expect(within(dialog).getByText('person')).toBeInTheDocument();
    expect(within(dialog).getByText('helmet')).toBeInTheDocument();
    expect(within(dialog).getAllByText('Supported')).toHaveLength(2);
    expect(within(dialog).getAllByText('Unsupported')).toHaveLength(1);
    expect(
      within(dialog).getByText(/positive helmet detection only \(no explicit no-helmet class\)/i),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Reflective vest validation is unsupported/i),
    ).toBeInTheDocument();
    expect(within(dialog).getByText('Model Detections (Observations)')).toBeInTheDocument();
    expect(within(dialog).getByText('Rule Engine Incidents / Evidence')).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Raw object-detection counts and confidence scores reflect model observations only/i),
    ).toBeInTheDocument();
  });

  it('shows all three PPE capabilities as Supported when configured model advertises full PPE classes', async () => {
    vi.mocked(videosApi.getModelStatus).mockResolvedValue(READY_STATUS);
    vi.mocked(videosApi.listVideos).mockResolvedValue({
      items: [
        makeVideo({
          status: 'COMPLETED',
          processing_summary: {
            model_name: 'ppe_site.pt',
            tracker: 'bytetrack.yaml',
            frame_interval: 5,
            sampled_frames: 20,
            detections_recorded: 30,
            incidents_created: 1,
            evidence_saved: 1,
            capabilities: {
              class_names: ['person', 'helmet', 'no-helmet', 'vest', 'no-vest'],
              supports_person: true,
              supports_helmet: true,
              supports_no_helmet: true,
              supports_vest: true,
              supports_no_vest: true,
              can_validate_helmet: true,
              can_validate_vest: true,
            },
            warnings: [],
          },
        }),
      ],
      total: 1,
      page: 1,
      page_size: 10,
      pages: 1,
    });

    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByTitle('View details'));
    const dialog = await screen.findByRole('dialog', { name: /Video Details — site_clip\.mp4/i });

    for (const cls of ['person', 'helmet', 'no-helmet', 'vest', 'no-vest']) {
      expect(within(dialog).getByText(cls)).toBeInTheDocument();
    }
    expect(within(dialog).getAllByText('Supported')).toHaveLength(3);
    expect(within(dialog).queryByText('Unsupported')).not.toBeInTheDocument();
    expect(
      within(dialog).queryByText(/Reflective vest validation is unsupported/i),
    ).not.toBeInTheDocument();
  });

  it('falls back to Unknown when processing_summary.capabilities is empty', async () => {
    vi.mocked(videosApi.getModelStatus).mockResolvedValue(READY_STATUS);
    vi.mocked(videosApi.listVideos).mockResolvedValue({
      items: [
        makeVideo({
          status: 'COMPLETED',
          processing_summary: {
            model_name: 'legacy.pt',
            tracker: 'bytetrack.yaml',
            frame_interval: 5,
            sampled_frames: 10,
            detections_recorded: 0,
            incidents_created: 0,
            evidence_saved: 0,
            capabilities: {},
            warnings: [],
          },
        }),
      ],
      total: 1,
      page: 1,
      page_size: 10,
      pages: 1,
    });

    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByTitle('View details'));
    const dialog = await screen.findByRole('dialog', { name: /Video Details — site_clip\.mp4/i });

    expect(within(dialog).getAllByText('Unknown')).toHaveLength(3);
    expect(
      within(dialog).getByText(/Model class names and PPE capabilities are unknown until/i),
    ).toBeInTheDocument();
  });
});

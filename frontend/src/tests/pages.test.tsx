import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as aiApi from '../api/ai';
import * as authApi from '../api/auth';
import * as camerasApi from '../api/cameras';
import * as documentsApi from '../api/documents';
import * as incidentsApi from '../api/incidents';
import * as videosApi from '../api/videos';
import { ToastProvider } from '../components/ui/Toast';
import { AuthProvider } from '../context/AuthContext';
import { ThemeProvider } from '../context/ThemeContext';
import { AUTH_TOKEN_STORAGE_KEY } from '../lib/config';
import { ChatbotPage } from '../pages/ChatbotPage';
import { DashboardPage } from '../pages/DashboardPage';

vi.mock('../api/ai');
vi.mock('../api/auth');
vi.mock('../api/cameras');
vi.mock('../api/documents');
vi.mock('../api/incidents');
vi.mock('../api/videos');

function renderWithProviders(ui: React.ReactElement) {
  return render(
    <ThemeProvider>
      <MemoryRouter>
        <ToastProvider>
          <AuthProvider>{ui}</AuthProvider>
        </ToastProvider>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

describe('key page states and integrations', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'valid-token');
    vi.mocked(authApi.getMe).mockResolvedValue({
      id: 'u-1',
      email: 'admin@example.com',
      full_name: 'Site Admin',
      role: 'ADMIN',
      is_active: true,
      department: 'Operations',
      phone: null,
      created_at: '2026-12-01T08:00:00Z',
      updated_at: '2026-12-01T08:00:00Z',
      last_login_at: '2026-12-23T08:00:00Z',
    });
    vi.mocked(documentsApi.getKnowledgeBaseStatus).mockResolvedValue({
      faiss: {
        faiss_installed: true,
        index_exists: true,
        meta_exists: true,
        consistent: true,
        vector_count: 12,
        dimension: 384,
        error: null,
      },
      embeddings: {
        embedding_model: 'all-MiniLM-L6-v2',
        sentence_transformers_installed: true,
        ready: true,
        message: 'Ready',
      },
      documents_total: 2,
      documents_indexed: 2,
      documents_extracted_only: 0,
      documents_ocr_required: 0,
      chunks_in_db: 12,
      chunks_indexed_in_db: 12,
      consistent_with_db: true,
    });
    vi.mocked(aiApi.getAiStatus).mockResolvedValue({
      status: 'configured',
      configured: true,
      api_key_set: true,
      model: 'openai/gpt-oss-120b',
      sdk_installed: true,
      timeout_seconds: 30,
      max_retries: 2,
      message: 'Ready',
    });
    vi.mocked(videosApi.getModelStatus).mockResolvedValue({
      status: 'unconfigured',
      configured: false,
      model_file: null,
      weights_exist: false,
      ultralytics_installed: false,
      tracker: 'bytetrack',
      confidence_threshold: 0.35,
      iou_threshold: 0.45,
      message: 'YOLO model not configured.',
    });
  });

  it('renders honest empty state when MongoDB has zero incidents', async () => {
    vi.mocked(camerasApi.listCameras).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      pages: 0,
    });
    vi.mocked(incidentsApi.listIncidents).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      pages: 0,
    });

    renderWithProviders(<DashboardPage />);

    expect(await screen.findByText('Administrator Command Center')).toBeInTheDocument();
    expect(await screen.findByText('No incidents recorded yet')).toBeInTheDocument();
    expect(screen.getByText(/Zero safety incidents exist in your scope\./i)).toBeInTheDocument();
    expect(screen.getByText('YOLO model not configured.')).toBeInTheDocument();
  });

  it('sends a chatbot question and renders grounded citations', async () => {
    vi.mocked(aiApi.sendChatQuestion).mockResolvedValue({
      answer: 'Wear an ANSI-approved hard hat in all active crane zones.',
      model: 'openai/gpt-oss-120b',
      grounded_in_documents: true,
      retrieval_status: 'ok',
      retrieval_warning: null,
      sources: [
        {
          document_id: 'doc-1',
          document_title: 'Site Safety Manual',
          chunk_id: 'chk-1',
          chunk_index: 0,
          page_number: 4,
          score: 0.884,
          snippet: 'Hard hats are mandatory across all crane lift zones.',
        },
      ],
      latency_ms: 420,
      usage: null,
    });

    const user = userEvent.setup();
    renderWithProviders(<ChatbotPage />);

    const textarea = await screen.findByPlaceholderText(/Ask about PPE/i);
    await user.type(textarea, 'Are helmets required near cranes?');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    expect(
      await screen.findByText('Wear an ANSI-approved hard hat in all active crane zones.'),
    ).toBeInTheDocument();
    expect(screen.getByText(/Site Safety Manual/i)).toBeInTheDocument();
    expect(screen.getByText(/Grounded in manuals/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(aiApi.sendChatQuestion).toHaveBeenCalledWith({
        question: 'Are helmets required near cranes?',
        history: [],
      });
    });
  });
});

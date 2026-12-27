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
import { DocumentsPage } from '../pages/DocumentsPage';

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

  it('truncates long assistant history, guards short input, and rolls back failed turns', async () => {
    const longAnswer = 'S'.repeat(2600);
    vi.mocked(aiApi.sendChatQuestion)
      .mockResolvedValueOnce({
        answer: longAnswer,
        model: 'openai/gpt-oss-120b',
        grounded_in_documents: false,
        retrieval_status: 'no_indexed_documents',
        retrieval_warning: null,
        sources: [],
        latency_ms: 500,
        usage: null,
      })
      .mockRejectedValueOnce(new Error('Temporary backend failure'))
      .mockResolvedValueOnce({
        answer: 'Recovered answer.',
        model: 'openai/gpt-oss-120b',
        grounded_in_documents: false,
        retrieval_status: 'no_indexed_documents',
        retrieval_warning: null,
        sources: [],
        latency_ms: 350,
        usage: null,
      });

    const user = userEvent.setup();
    renderWithProviders(<ChatbotPage />);

    const textarea = await screen.findByPlaceholderText(/Ask about PPE/i);
    const sendBtn = screen.getByRole('button', { name: /Send/i });

    // Short 1-char question fails cleanly on the client without hitting the API.
    await user.type(textarea, '?');
    await user.click(sendBtn);
    expect(
      await screen.findByText('Please enter a question with at least 2 characters.'),
    ).toBeInTheDocument();
    expect(aiApi.sendChatQuestion).not.toHaveBeenCalled();

    // First valid turn produces a 2600-char reply.
    await user.clear(textarea);
    await user.type(textarea, 'What PPE is required?');
    await user.click(sendBtn);
    expect(await screen.findByText(longAnswer)).toBeInTheDocument();

    // Second turn fails: error shown, failed bubble removed, input restored, history capped at 2000.
    await user.type(textarea, 'Follow-up failure test');
    await user.click(sendBtn);
    expect(await screen.findByText('Temporary backend failure')).toBeInTheDocument();
    expect(
      screen.queryByText('Follow-up failure test', { selector: '.chat-bubble > div' }),
    ).not.toBeInTheDocument();
    expect(textarea).toHaveValue('Follow-up failure test');

    const failedCallPayload = vi.mocked(aiApi.sendChatQuestion).mock.calls[1][0];
    expect(failedCallPayload.history).toEqual([
      { role: 'user', content: 'What PPE is required?' },
      { role: 'assistant', content: 'S'.repeat(2000) },
    ]);

    // Retry succeeds and excludes the previously failed turn from history.
    await user.click(sendBtn);
    expect(await screen.findByText('Recovered answer.')).toBeInTheDocument();
    const retryPayload = vi.mocked(aiApi.sendChatQuestion).mock.calls[2][0];
    expect(retryPayload.history).toEqual([
      { role: 'user', content: 'What PPE is required?' },
      { role: 'assistant', content: 'S'.repeat(2000) },
    ]);
  });

  it('shows runtime unavailability details and KB status errors on DocumentsPage', async () => {
    vi.mocked(documentsApi.listDocuments).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      pages: 0,
    });
    vi.mocked(documentsApi.getKnowledgeBaseStatus)
      .mockResolvedValueOnce({
        faiss: {
          faiss_installed: false,
          index_exists: false,
          meta_exists: false,
          consistent: false,
          vector_count: 0,
          dimension: null,
          error: "The 'faiss-cpu' package is not installed.",
        },
        embeddings: {
          embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
          sentence_transformers_installed: false,
          ready: false,
          message: "The 'sentence-transformers' package is not installed.",
        },
        documents_total: 0,
        documents_indexed: 0,
        documents_extracted_only: 0,
        documents_ocr_required: 0,
        chunks_in_db: 0,
        chunks_indexed_in_db: 0,
        consistent_with_db: false,
      })
      .mockRejectedValueOnce(new Error('Status endpoint timed out'));

    const user = userEvent.setup();
    renderWithProviders(<DocumentsPage />);

    expect(
      await screen.findByText(/The 'sentence-transformers' package is not installed\./i),
    ).toBeInTheDocument();
    expect(screen.getByText(/The 'faiss-cpu' package is not installed\./i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Refresh/i }));
    expect(await screen.findByText('Status endpoint timed out')).toBeInTheDocument();
  });

  it('labels lexical fallback citations truthfully on ChatbotPage', async () => {
    vi.mocked(aiApi.sendChatQuestion).mockResolvedValue({
      answer: 'Wear ANSI hard hats in crane zones [Crane Safety PDF, p.1].',
      model: 'openai/gpt-oss-120b',
      grounded_in_documents: true,
      retrieval_status: 'keyword_fallback',
      retrieval_warning:
        'Semantic FAISS embeddings are unavailable on this host; excerpts were matched using MongoDB lexical search.',
      sources: [
        {
          document_id: 'doc-lex-1',
          document_title: 'Crane Safety PDF',
          chunk_id: 'doc-lex-1_c0000',
          chunk_index: 0,
          page_number: 1,
          score: 0.72,
          snippet: 'Workers must wear ANSI hard hats in crane zones.',
        },
      ],
      latency_ms: 410,
      usage: null,
    });

    const user = userEvent.setup();
    renderWithProviders(<ChatbotPage />);
    const textarea = await screen.findByPlaceholderText(/Ask about PPE/i);
    await user.type(textarea, 'What is required in crane zones?');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    expect(await screen.findByText('Grounded (lexical search)')).toBeInTheDocument();
    expect(screen.getByText(/Crane Safety PDF · p\. 1/i)).toBeInTheDocument();
    expect(screen.getByText(/MongoDB lexical search/i)).toBeInTheDocument();
  });

  it('shows semantic_mongodb badge and Stored Vectors (MongoDB) status honestly', async () => {
    vi.mocked(documentsApi.getKnowledgeBaseStatus).mockResolvedValue({
      faiss: {
        faiss_installed: false,
        index_exists: false,
        meta_exists: false,
        consistent: true,
        vector_count: 143,
        dimension: 384,
        vector_backend: 'mongodb_numpy',
        error:
          'faiss-cpu is not installed; using MongoDB-persisted float32 vectors (exact cosine similarity).',
      },
      embeddings: {
        embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
        embedding_backend: 'fastembed_onnx',
        sentence_transformers_installed: false,
        fastembed_installed: true,
        ready: true,
        message: 'FastEmbed ONNX runtime installed (no PyTorch).',
      },
      documents_total: 1,
      documents_indexed: 1,
      documents_extracted_only: 0,
      documents_ocr_required: 0,
      chunks_in_db: 143,
      chunks_indexed_in_db: 143,
      consistent_with_db: true,
    });
    vi.mocked(documentsApi.listDocuments).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      pages: 0,
    });
    vi.mocked(aiApi.sendChatQuestion).mockResolvedValue({
      answer: 'Use guardrails or personal fall arrest systems [OSHA3886.pdf, p.6].',
      model: 'openai/gpt-oss-120b',
      grounded_in_documents: true,
      retrieval_status: 'semantic_mongodb',
      retrieval_warning: null,
      sources: [],
      latency_ms: 380,
      usage: null,
    });

    const user = userEvent.setup();
    renderWithProviders(<DocumentsPage />);
    expect(await screen.findByText('Stored Vectors (MongoDB)')).toBeInTheDocument();
    expect(screen.getByText('143 (384d)')).toBeInTheDocument();
    expect(screen.getByText('Consistent')).toBeInTheDocument();

    renderWithProviders(<ChatbotPage />);
    const textarea = await screen.findByPlaceholderText(/Ask about PPE/i);
    await user.type(textarea, 'OSHA fall protection?');
    await user.click(screen.getByRole('button', { name: /Send/i }));
    expect(await screen.findByText('Grounded (semantic search)')).toBeInTheDocument();
  });

  it('resumes partial rebuild responses until complete on DocumentsPage', async () => {
    vi.mocked(documentsApi.listDocuments).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      pages: 0,
    });
    vi.mocked(documentsApi.getKnowledgeBaseStatus).mockResolvedValue({
      faiss: {
        faiss_installed: false,
        index_exists: false,
        meta_exists: false,
        consistent: false,
        vector_count: 0,
        dimension: null,
        vector_backend: 'mongodb_numpy',
        error: 'faiss-cpu is not installed.',
      },
      embeddings: {
        embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
        embedding_backend: 'fastembed_onnx',
        sentence_transformers_installed: false,
        fastembed_installed: true,
        ready: true,
        message: 'FastEmbed ONNX ready.',
      },
      documents_total: 1,
      documents_indexed: 0,
      documents_extracted_only: 1,
      documents_ocr_required: 0,
      chunks_in_db: 32,
      chunks_indexed_in_db: 0,
      consistent_with_db: false,
    });
    vi.mocked(documentsApi.rebuildKnowledgeBase)
      .mockResolvedValueOnce({
        documents_processed: 1,
        chunks_reindexed: 16,
        vector_count: 16,
        embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
        status: 'partial',
      })
      .mockResolvedValueOnce({
        documents_processed: 1,
        chunks_reindexed: 16,
        vector_count: 32,
        embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
        status: 'rebuilt',
      });

    const user = userEvent.setup();
    renderWithProviders(<DocumentsPage />);
    const rebuildBtn = await screen.findByRole('button', { name: /Rebuild FAISS Index/i });
    await user.click(rebuildBtn);

    expect(
      await screen.findByText(/Index rebuilt: 32 vector\(s\) ready \(32 newly indexed\)\./i),
    ).toBeInTheDocument();
    expect(documentsApi.rebuildKnowledgeBase).toHaveBeenCalledTimes(2);
  });
});

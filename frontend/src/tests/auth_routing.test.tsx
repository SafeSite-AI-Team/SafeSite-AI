import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import * as authApi from '../api/auth';
import * as aiApi from '../api/ai';
import * as camerasApi from '../api/cameras';
import * as documentsApi from '../api/documents';
import * as healthApi from '../api/health';
import * as incidentsApi from '../api/incidents';
import * as usersApi from '../api/users';
import * as videosApi from '../api/videos';
import { ToastProvider } from '../components/ui/Toast';
import { AuthProvider } from '../context/AuthContext';
import { ThemeProvider } from '../context/ThemeContext';
import { AUTH_TOKEN_STORAGE_KEY } from '../lib/config';
import type { UserResponse } from '../types/api';

vi.mock('../api/auth');
vi.mock('../api/ai');
vi.mock('../api/cameras');
vi.mock('../api/documents');
vi.mock('../api/health');
vi.mock('../api/incidents');
vi.mock('../api/users');
vi.mock('../api/videos');

const makeUser = (role: 'ADMIN' | 'SUPERVISOR'): UserResponse => ({
  id: role === 'ADMIN' ? 'u-admin' : 'u-sup',
  email: role === 'ADMIN' ? 'admin@example.com' : 'supervisor@example.com',
  full_name: role === 'ADMIN' ? 'Site Admin' : 'Field Supervisor',
  role,
  is_active: true,
  department: 'Safety',
  phone: null,
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
  last_login_at: '2026-12-23T08:00:00Z',
});

function renderAt(path: string) {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[path]}>
        <ToastProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </ToastProvider>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

describe('authentication and RBAC routing', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();

    vi.mocked(healthApi.getHealth).mockResolvedValue({
      status: 'healthy',
      service: 'SafeSite AI',
      version: '0.1.0',
      environment: 'test',
      timestamp: '2026-12-23T10:00:00Z',
      database_status: 'connected',
      storage: {},
    });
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
    vi.mocked(documentsApi.getKnowledgeBaseStatus).mockResolvedValue({
      faiss: {
        faiss_installed: true,
        index_exists: false,
        meta_exists: false,
        consistent: true,
        vector_count: 0,
        dimension: null,
        error: null,
      },
      embeddings: {
        embedding_model: 'all-MiniLM-L6-v2',
        sentence_transformers_installed: true,
        ready: true,
        message: 'Ready',
      },
      documents_total: 0,
      documents_indexed: 0,
      documents_extracted_only: 0,
      documents_ocr_required: 0,
      chunks_in_db: 0,
      chunks_indexed_in_db: 0,
      consistent_with_db: true,
    });
    vi.mocked(usersApi.listUsers).mockResolvedValue({
      items: [makeUser('ADMIN')],
      total: 1,
      page: 1,
      page_size: 10,
      pages: 1,
    });
  });

  afterEach(() => {
    localStorage.clear();
  });

  it('redirects unauthenticated users to /login', async () => {
    renderAt('/cameras');
    expect(await screen.findByText('SafeSite AI')).toBeInTheDocument();
  });

  it('signs in through the login form and shows ADMIN navigation', async () => {
    vi.mocked(authApi.login).mockResolvedValue({
      access_token: 'jwt-test-token',
      token_type: 'bearer',
      expires_in: 3600,
      expires_at: '2026-12-23T12:00:00Z',
      user: makeUser('ADMIN'),
    });

    const user = userEvent.setup();
    renderAt('/login');

    await user.type(screen.getByLabelText('Email address'), 'admin@example.com');
    await user.type(screen.getByLabelText('Password'), 'secret-pass-123');
    await user.click(screen.getByRole('button', { name: 'Sign In' }));

    expect(await screen.findByText('Administrator Command Center')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Users' })).toBeInTheDocument();
    expect(localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBe('jwt-test-token');
  });

  it('blocks SUPERVISOR from /users and hides Users & Roles nav link', async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'sup-token');
    vi.mocked(authApi.getMe).mockResolvedValue(makeUser('SUPERVISOR'));

    renderAt('/users');

    expect(await screen.findByText(/Access restricted\./i)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Users' })).not.toBeInTheDocument();
  });

  it('clears expired token on startup and prompts to sign in again', async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'expired-token');
    vi.mocked(authApi.getMe).mockRejectedValue(new Error('401 Unauthorized'));

    renderAt('/');

    await waitFor(() => {
      expect(screen.getByText('SafeSite AI')).toBeInTheDocument();
    });
    expect(localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBeNull();
    expect(
      screen.getByText(/Your previous session expired or was revoked/i),
    ).toBeInTheDocument();
  });
});

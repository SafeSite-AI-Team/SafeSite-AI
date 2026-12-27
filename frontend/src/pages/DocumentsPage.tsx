import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import {
  Database,
  FileText,
  RefreshCw,
  Trash2,
  Upload,
} from 'lucide-react';
import * as documentsApi from '../api/documents';
import { Badge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, Pagination, type ColumnDef } from '../components/ui/DataTable';
import { Alert, EmptyState } from '../components/ui/EmptyState';
import { Modal } from '../components/ui/Modal';
import { PageLoader } from '../components/ui/Spinner';
import { useToast } from '../components/ui/Toast';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../lib/errors';
import { formatBytes, formatDateTime } from '../lib/format';
import type {
  DocumentAccessScope,
  DocumentResponse,
  DocumentStatus,
  KnowledgeBaseStatusResponse,
} from '../types/api';

export function DocumentsPage() {
  const { isAdmin } = useAuth();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);

  const [items, setItems] = useState<DocumentResponse[]>([]);
  const [kbStatus, setKbStatus] = useState<KnowledgeBaseStatusResponse | null>(null);
  const [kbError, setKbError] = useState<string | null>(null);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Upload form
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [accessScope, setAccessScope] = useState<DocumentAccessScope>('ALL_AUTHENTICATED');
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);

  const [rebuilding, setRebuilding] = useState(false);
  const [deleting, setDeleting] = useState<DocumentResponse | null>(null);
  const [submittingDelete, setSubmittingDelete] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    setKbError(null);
    try {
      const [docsRes, kbRes] = await Promise.all([
        documentsApi.listDocuments({
          page,
          page_size: 10,
          status: (statusFilter || undefined) as DocumentStatus | undefined,
        }),
        documentsApi.getKnowledgeBaseStatus().catch((kbErr: unknown) => {
          setKbError(extractErrorMessage(kbErr, 'Unable to load knowledge base status.'));
          return null;
        }),
      ]);
      setItems(docsRes.items);
      setTotal(docsRes.total);
      setPages(docsRes.pages);
      setKbStatus(kbRes);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load safety documents.'));
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleUpload = async (evt: FormEvent) => {
    evt.preventDefault();
    if (!selectedFile) {
      toast.push('Please select a PDF, DOCX, or TXT document.', 'error');
      return;
    }
    setUploading(true);
    setProgress(0);
    try {
      const doc = await documentsApi.uploadDocument(
        selectedFile,
        { title, description, access_scope: accessScope },
        setProgress,
      );
      toast.push(`Document "${doc.title}" processed (${doc.status}).`, 'success');
      setSelectedFile(null);
      setTitle('');
      setDescription('');
      setProgress(0);
      if (fileRef.current) fileRef.current.value = '';
      void loadData();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Document upload failed.'), 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleRebuild = async () => {
    setRebuilding(true);
    try {
      let totalNew = 0;
      let lastRes = await documentsApi.rebuildKnowledgeBase();
      totalNew += lastRes.chunks_reindexed;
      let guard = 0;
      while (lastRes.status === 'partial' && lastRes.chunks_reindexed > 0 && guard < 40) {
        guard += 1;
        lastRes = await documentsApi.rebuildKnowledgeBase();
        totalNew += lastRes.chunks_reindexed;
      }
      if (lastRes.status === 'partial') {
        toast.push(
          `Index partially rebuilt (${lastRes.vector_count} vectors stored so far). Click Rebuild again to continue.`,
          'info',
        );
      } else {
        toast.push(
          `Index rebuilt: ${lastRes.vector_count} vector(s) ready (${totalNew} newly indexed).`,
          'success',
        );
      }
      void loadData();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Knowledge base rebuild failed.'), 'error');
      void loadData();
    } finally {
      setRebuilding(false);
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setSubmittingDelete(true);
    try {
      const res = await documentsApi.deleteDocument(deleting.document_id);
      toast.push(res.message, 'success');
      setDeleting(null);
      void loadData();
    } catch (err) {
      toast.push(extractErrorMessage(err, 'Failed to delete document.'), 'error');
    } finally {
      setSubmittingDelete(false);
    }
  };

  const columns: ColumnDef<DocumentResponse>[] = [
    {
      key: 'title',
      header: 'Document',
      render: (row) => (
        <div>
          <div style={{ fontWeight: 600 }}>{row.title}</div>
          <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
            {row.original_filename} · {formatBytes(row.size_bytes)}
          </div>
          {row.warnings.length > 0 && (
            <div style={{ fontSize: 11.5, color: 'var(--warning-text)', marginTop: 2 }}>
              {row.warnings[0]}
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'format',
      header: 'Format',
      render: (row) => <span className="badge badge-navy">{row.file_extension.replace('.', '').toUpperCase()}</span>,
    },
    {
      key: 'scope',
      header: 'Access',
      render: (row) => (
        <Badge tone={row.access_scope === 'ADMIN_ONLY' ? 'orange' : 'info'}>
          {row.access_scope === 'ADMIN_ONLY' ? 'Admin only' : 'All users'}
        </Badge>
      ),
    },
    {
      key: 'chunks',
      header: 'Chunks / Vectors',
      render: (row) => `${row.indexed_chunk_count} / ${row.chunk_count}`,
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'created_at',
      header: 'Uploaded',
      render: (row) => formatDateTime(row.created_at),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) =>
        isAdmin ? (
          <Button
            variant="ghost"
            size="sm"
            style={{ color: 'var(--danger-text)' }}
            onClick={() => setDeleting(row)}
            title="Delete document and vectors"
          >
            <Trash2 size={14} />
          </Button>
        ) : (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Read only</span>
        ),
    },
  ];

  return (
    <div className="stack-lg">
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="page-title">Document Knowledge Base</h1>
          <p className="page-subtitle">
            Manage PDF, DOCX, and TXT safety manuals indexed into FAISS for grounded RAG retrieval.
          </p>
        </div>
        <div className="page-actions">
          <Button variant="secondary" size="sm" onClick={() => void loadData()}>
            <RefreshCw size={14} /> Refresh
          </Button>
          {isAdmin && (
            <Button variant="navy" size="sm" loading={rebuilding} onClick={() => void handleRebuild()}>
              <Database size={14} /> Rebuild FAISS Index
            </Button>
          )}
        </div>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <div className={isAdmin ? 'grid-asymmetric' : 'stack-md'}>
        {isAdmin && (
          <Card
            title={
              <>
                <Upload size={16} /> Upload Safety Document
              </>
            }
            subtitle="Supports PDF (selectable text), DOCX, and TXT · Scanned PDFs flagged OCR_REQUIRED"
          >
            <form onSubmit={handleUpload} className="stack-md">
              <div className="dropzone" onClick={() => fileRef.current?.click()}>
                <FileText size={24} style={{ color: 'var(--orange-500)' }} />
                <div style={{ fontWeight: 600 }}>
                  {selectedFile ? selectedFile.name : 'Click to choose PDF, DOCX, or TXT'}
                </div>
                <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                  {selectedFile ? formatBytes(selectedFile.size) : 'Max size enforced by backend settings'}
                </div>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".pdf,.docx,.txt"
                  hidden
                  onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                />
              </div>

              <div className="form-grid">
                <div className="form-field">
                  <label className="form-label" htmlFor="doc-title">
                    Title (optional)
                  </label>
                  <input
                    id="doc-title"
                    className="form-input"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Site PPE Manual 2026"
                  />
                </div>
                <div className="form-field">
                  <label className="form-label" htmlFor="doc-scope">
                    Access Scope
                  </label>
                  <select
                    id="doc-scope"
                    className="form-select"
                    value={accessScope}
                    onChange={(e) => setAccessScope(e.target.value as DocumentAccessScope)}
                  >
                    <option value="ALL_AUTHENTICATED">All authenticated users</option>
                    <option value="ADMIN_ONLY">Admin only</option>
                  </select>
                </div>
                <div className="form-field span-2">
                  <label className="form-label" htmlFor="doc-desc">
                    Description (optional)
                  </label>
                  <input
                    id="doc-desc"
                    className="form-input"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="Regulatory guidance or standard operating procedure"
                  />
                </div>
              </div>

              {uploading && (
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${progress}%` }} />
                </div>
              )}

              <Button type="submit" loading={uploading} disabled={!selectedFile}>
                <Upload size={15} /> Upload &amp; Index
              </Button>
            </form>
          </Card>
        )}

        <Card
          title={
            <>
              <Database size={16} /> FAISS Knowledge Base Status
            </>
          }
          subtitle="Live alignment between MongoDB chunks and FAISS index"
        >
          {kbStatus ? (
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-label">Index Consistency</div>
                <div className="kv-value">
                  <Badge tone={kbStatus.consistent_with_db ? 'success' : 'danger'}>
                    {kbStatus.consistent_with_db ? 'Consistent' : 'Out of sync'}
                  </Badge>
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">
                  {kbStatus.faiss.vector_backend === 'mongodb_numpy'
                    ? 'Stored Vectors (MongoDB)'
                    : 'FAISS Vectors'}
                </div>
                <div className="kv-value">
                  {kbStatus.faiss.vector_count}
                  {kbStatus.faiss.dimension ? ` (${kbStatus.faiss.dimension}d)` : ''}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Indexed Docs</div>
                <div className="kv-value">
                  {kbStatus.documents_indexed} / {kbStatus.documents_total}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">OCR Required / Extracted Only</div>
                <div className="kv-value">
                  {kbStatus.documents_ocr_required} / {kbStatus.documents_extracted_only}
                </div>
              </div>
              <div className="kv-item" style={{ gridColumn: '1 / -1' }}>
                <div className="kv-label">Embedding Model</div>
                <div className="kv-value mono" style={{ fontSize: 12 }}>
                  {kbStatus.embeddings.embedding_model} ({kbStatus.embeddings.ready ? 'ready' : 'missing'})
                </div>
                {(!kbStatus.embeddings.ready || kbStatus.faiss.error) && (
                  <div style={{ fontSize: 11.5, color: 'var(--text-muted)', marginTop: 4 }}>
                    {[kbStatus.embeddings.ready ? null : kbStatus.embeddings.message, kbStatus.faiss.error]
                      .filter(Boolean)
                      .join(' · ')}{' '}
                    {kbStatus.embeddings.ready
                      ? 'Vectors persist in MongoDB Atlas across restarts.'
                      : 'Text chunks remain stored in MongoDB and searchable via lexical fallback.'}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <Alert tone="warning">{kbError ?? 'Unable to load knowledge base status.'}</Alert>
          )}
        </Card>
      </div>

      <Card
        title={
          <>
            <FileText size={16} /> Uploaded Documents ({total})
          </>
        }
        actions={
          <div className="filters-bar">
            <select
              className="form-select"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              <option value="INDEXED">INDEXED</option>
              <option value="EXTRACTED_ONLY">EXTRACTED_ONLY</option>
              <option value="OCR_REQUIRED">OCR_REQUIRED</option>
              <option value="FAILED">FAILED</option>
            </select>
          </div>
        }
        flush
      >
        {loading ? (
          <PageLoader label="Loading documents…" />
        ) : (
          <>
            <DataTable
              columns={columns}
              rows={items}
              rowKey={(row) => row.document_id}
              empty={
                <EmptyState
                  icon={<FileText size={22} />}
                  title="No safety documents uploaded"
                  description="Upload construction safety manuals to ground AI chatbot answers and incident explanations."
                />
              }
            />
            <Pagination page={page} pages={pages} total={total} pageSize={10} onPageChange={setPage} />
          </>
        )}
      </Card>

      <Modal
        open={Boolean(deleting)}
        title={`Delete Document — ${deleting?.title ?? ''}`}
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={() => void handleDelete()} loading={submittingDelete}>
              Delete Document &amp; Vectors
            </Button>
          </>
        }
      >
        <p>
          Deleting <strong>{deleting?.title}</strong> will permanently remove its file, MongoDB
          metadata, text chunks, and associated FAISS index vectors.
        </p>
      </Modal>
    </div>
  );
}

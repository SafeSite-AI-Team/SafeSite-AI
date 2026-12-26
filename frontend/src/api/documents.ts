import { apiClient } from '../lib/apiClient';
import type {
  DocumentAccessScope,
  DocumentResponse,
  DocumentStatus,
  KnowledgeBaseRebuildResponse,
  KnowledgeBaseStatusResponse,
  MessageResponse,
  PaginatedResponse,
} from '../types/api';

export interface ListDocumentsParams {
  page?: number;
  page_size?: number;
  status?: DocumentStatus;
}

export async function getKnowledgeBaseStatus(): Promise<KnowledgeBaseStatusResponse> {
  const { data } = await apiClient.get<KnowledgeBaseStatusResponse>(
    '/documents/knowledge-base/status',
  );
  return data;
}

export async function rebuildKnowledgeBase(): Promise<KnowledgeBaseRebuildResponse> {
  const { data } = await apiClient.post<KnowledgeBaseRebuildResponse>(
    '/documents/knowledge-base/rebuild',
    {},
    { timeout: 300000 },
  );
  return data;
}

export async function listDocuments(
  params: ListDocumentsParams = {},
): Promise<PaginatedResponse<DocumentResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<DocumentResponse>>('/documents', {
    params,
  });
  return data;
}

export async function uploadDocument(
  file: File,
  options: {
    title?: string;
    description?: string;
    access_scope: DocumentAccessScope;
  },
  onProgress?: (percent: number) => void,
): Promise<DocumentResponse> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('access_scope', options.access_scope);
  if (options.title?.trim()) {
    formData.append('title', options.title.trim());
  }
  if (options.description?.trim()) {
    formData.append('description', options.description.trim());
  }

  const { data } = await apiClient.post<DocumentResponse>('/documents/upload', formData, {
    timeout: 300000,
    onUploadProgress: (evt) => {
      if (onProgress && evt.total) {
        onProgress(Math.min(100, Math.round((evt.loaded * 100) / evt.total)));
      }
    },
  });
  return data;
}

export async function deleteDocument(documentId: string): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(
    `/documents/${encodeURIComponent(documentId)}`,
  );
  return data;
}

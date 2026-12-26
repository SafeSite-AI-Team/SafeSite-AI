import { apiClient } from '../lib/apiClient';
import type {
  ModelStatusResponse,
  PaginatedResponse,
  VideoProcessRequest,
  VideoProcessResponse,
  VideoResponse,
  VideoStatus,
  WorkersStatusResponse,
} from '../types/api';

export interface ListVideosParams {
  page?: number;
  page_size?: number;
  camera_id?: string;
  status?: VideoStatus;
}

export async function getModelStatus(): Promise<ModelStatusResponse> {
  const { data } = await apiClient.get<ModelStatusResponse>('/videos/model-status');
  return data;
}

export async function getWorkersStatus(): Promise<WorkersStatusResponse> {
  const { data } = await apiClient.get<WorkersStatusResponse>('/workers/status');
  return data;
}

export async function listVideos(
  params: ListVideosParams = {},
): Promise<PaginatedResponse<VideoResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<VideoResponse>>('/videos', { params });
  return data;
}

export async function getVideo(videoId: string): Promise<VideoResponse> {
  const { data } = await apiClient.get<VideoResponse>(`/videos/${encodeURIComponent(videoId)}`);
  return data;
}

export async function uploadVideo(
  file: File,
  cameraId: string,
  description: string,
  onProgress?: (percent: number) => void,
): Promise<VideoResponse> {
  const formData = new FormData();
  formData.append('camera_id', cameraId);
  if (description.trim()) {
    formData.append('description', description.trim());
  }
  formData.append('file', file);

  const { data } = await apiClient.post<VideoResponse>('/videos/upload', formData, {
    timeout: 300000,
    onUploadProgress: (evt) => {
      if (onProgress && evt.total) {
        onProgress(Math.min(100, Math.round((evt.loaded * 100) / evt.total)));
      }
    },
  });
  return data;
}

export async function processVideo(
  videoId: string,
  options: VideoProcessRequest = {},
): Promise<VideoProcessResponse> {
  const { data } = await apiClient.post<VideoProcessResponse>(
    `/videos/${encodeURIComponent(videoId)}/process`,
    options,
    { timeout: 300000 },
  );
  return data;
}

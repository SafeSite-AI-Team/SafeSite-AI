import { apiClient } from '../lib/apiClient';
import type {
  CameraCreateRequest,
  CameraResponse,
  CameraStatus,
  CameraType,
  CameraUpdateRequest,
  MessageResponse,
  PaginatedResponse,
} from '../types/api';

export interface ListCamerasParams {
  page?: number;
  page_size?: number;
  status?: CameraStatus;
  camera_type?: CameraType;
}

export async function listCameras(
  params: ListCamerasParams = {},
): Promise<PaginatedResponse<CameraResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<CameraResponse>>('/cameras', { params });
  return data;
}

export async function getCamera(cameraId: string): Promise<CameraResponse> {
  const { data } = await apiClient.get<CameraResponse>(`/cameras/${encodeURIComponent(cameraId)}`);
  return data;
}

export async function createCamera(payload: CameraCreateRequest): Promise<CameraResponse> {
  const { data } = await apiClient.post<CameraResponse>('/cameras', payload);
  return data;
}

export async function updateCamera(
  cameraId: string,
  payload: CameraUpdateRequest,
): Promise<CameraResponse> {
  const { data } = await apiClient.patch<CameraResponse>(
    `/cameras/${encodeURIComponent(cameraId)}`,
    payload,
  );
  return data;
}

export async function assignCameraSupervisors(
  cameraId: string,
  supervisor_ids: string[],
): Promise<CameraResponse> {
  const { data } = await apiClient.put<CameraResponse>(
    `/cameras/${encodeURIComponent(cameraId)}/supervisors`,
    { supervisor_ids },
  );
  return data;
}

export async function updateCameraStatus(
  cameraId: string,
  status: CameraStatus,
): Promise<CameraResponse> {
  const { data } = await apiClient.patch<CameraResponse>(
    `/cameras/${encodeURIComponent(cameraId)}/status`,
    { status },
  );
  return data;
}

export async function deleteCamera(cameraId: string, hardDelete = false): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(
    `/cameras/${encodeURIComponent(cameraId)}`,
    { params: { hard_delete: hardDelete } },
  );
  return data;
}

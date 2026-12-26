import { apiClient } from '../lib/apiClient';
import type {
  MessageResponse,
  PaginatedResponse,
  ZoneCreateRequest,
  ZoneResponse,
  ZoneType,
  ZoneUpdateRequest,
} from '../types/api';

export interface ListZonesParams {
  page?: number;
  page_size?: number;
  camera_id?: string;
  zone_type?: ZoneType;
  enabled?: boolean;
}

export async function listZones(
  params: ListZonesParams = {},
): Promise<PaginatedResponse<ZoneResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<ZoneResponse>>('/zones', { params });
  return data;
}

export async function createZone(payload: ZoneCreateRequest): Promise<ZoneResponse> {
  const { data } = await apiClient.post<ZoneResponse>('/zones', payload);
  return data;
}

export async function updateZone(zoneId: string, payload: ZoneUpdateRequest): Promise<ZoneResponse> {
  const { data } = await apiClient.patch<ZoneResponse>(`/zones/${encodeURIComponent(zoneId)}`, payload);
  return data;
}

export async function setZoneStatus(zoneId: string, enabled: boolean): Promise<ZoneResponse> {
  const { data } = await apiClient.patch<ZoneResponse>(
    `/zones/${encodeURIComponent(zoneId)}/status`,
    { enabled },
  );
  return data;
}

export async function deleteZone(zoneId: string, hardDelete = false): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(`/zones/${encodeURIComponent(zoneId)}`, {
    params: { hard_delete: hardDelete },
  });
  return data;
}

import { apiClient } from '../lib/apiClient';
import type {
  EvidenceResponse,
  IncidentEventType,
  IncidentExplanationResponse,
  IncidentResponse,
  IncidentStatus,
  PaginatedResponse,
  RuleSeverity,
} from '../types/api';

export interface ListIncidentsParams {
  page?: number;
  page_size?: number;
  camera_id?: string;
  video_id?: string;
  event_type?: IncidentEventType;
  severity?: RuleSeverity;
  status?: IncidentStatus;
}

export async function listIncidents(
  params: ListIncidentsParams = {},
): Promise<PaginatedResponse<IncidentResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<IncidentResponse>>('/incidents', {
    params,
  });
  return data;
}

export async function getIncident(incidentId: string): Promise<IncidentResponse> {
  const { data } = await apiClient.get<IncidentResponse>(
    `/incidents/${encodeURIComponent(incidentId)}`,
  );
  return data;
}

export async function updateIncidentStatus(
  incidentId: string,
  status: IncidentStatus,
): Promise<IncidentResponse> {
  const { data } = await apiClient.patch<IncidentResponse>(
    `/incidents/${encodeURIComponent(incidentId)}/status`,
    { status },
  );
  return data;
}

export async function listIncidentEvidence(incidentId: string): Promise<EvidenceResponse[]> {
  const { data } = await apiClient.get<EvidenceResponse[]>(
    `/incidents/${encodeURIComponent(incidentId)}/evidence`,
  );
  return data;
}

export async function fetchEvidenceBlob(incidentId: string, evidenceId: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>(
    `/incidents/${encodeURIComponent(incidentId)}/evidence/${encodeURIComponent(evidenceId)}/file`,
    { responseType: 'blob' },
  );
  return data;
}

export async function getIncidentExplanation(
  incidentId: string,
): Promise<IncidentExplanationResponse> {
  const { data } = await apiClient.get<IncidentExplanationResponse>(
    `/incidents/${encodeURIComponent(incidentId)}/explanation`,
  );
  return data;
}

export async function explainIncident(
  incidentId: string,
  options: { force_regenerate?: boolean; top_k?: number } = {},
): Promise<IncidentExplanationResponse> {
  const { data } = await apiClient.post<IncidentExplanationResponse>(
    `/incidents/${encodeURIComponent(incidentId)}/explain`,
    options,
  );
  return data;
}

import { apiClient } from '../lib/apiClient';
import type {
  PaginatedResponse,
  ReportGenerateRequest,
  ReportPeriod,
  ReportResponse,
} from '../types/api';

export interface ListReportsParams {
  page?: number;
  page_size?: number;
  period?: ReportPeriod;
}

export async function generateDailyReport(
  options: ReportGenerateRequest = {},
): Promise<ReportResponse> {
  const { data } = await apiClient.post<ReportResponse>('/reports/daily', options, {
    timeout: 90000,
  });
  return data;
}

export async function generateWeeklyReport(
  options: ReportGenerateRequest = {},
): Promise<ReportResponse> {
  const { data } = await apiClient.post<ReportResponse>('/reports/weekly', options, {
    timeout: 90000,
  });
  return data;
}

export async function listReports(
  params: ListReportsParams = {},
): Promise<PaginatedResponse<ReportResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<ReportResponse>>('/reports', { params });
  return data;
}

export async function getReport(reportId: string): Promise<ReportResponse> {
  const { data } = await apiClient.get<ReportResponse>(`/reports/${encodeURIComponent(reportId)}`);
  return data;
}

export async function downloadReportBlob(reportId: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>(
    `/reports/${encodeURIComponent(reportId)}/download`,
    { responseType: 'blob' },
  );
  return data;
}

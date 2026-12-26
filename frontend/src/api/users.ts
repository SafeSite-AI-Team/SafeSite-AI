import { apiClient } from '../lib/apiClient';
import type {
  MessageResponse,
  PaginatedResponse,
  SupervisorCreateRequest,
  UserResponse,
  UserRole,
} from '../types/api';

export interface ListUsersParams {
  page?: number;
  page_size?: number;
  role?: UserRole;
  is_active?: boolean;
  search?: string;
}

export async function getMyProfile(): Promise<UserResponse> {
  const { data } = await apiClient.get<UserResponse>('/users/me');
  return data;
}

export async function updateMyProfile(payload: {
  full_name?: string;
  department?: string | null;
  phone?: string | null;
}): Promise<UserResponse> {
  const { data } = await apiClient.patch<UserResponse>('/users/me', payload);
  return data;
}

export async function listUsers(params: ListUsersParams = {}): Promise<PaginatedResponse<UserResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<UserResponse>>('/users', { params });
  return data;
}

export async function createSupervisor(payload: SupervisorCreateRequest): Promise<UserResponse> {
  const { data } = await apiClient.post<UserResponse>('/users/supervisors', payload);
  return data;
}

export async function updateUser(
  userId: string,
  payload: { full_name?: string; department?: string | null; phone?: string | null },
): Promise<UserResponse> {
  const { data } = await apiClient.patch<UserResponse>(`/users/${encodeURIComponent(userId)}`, payload);
  return data;
}

export async function changeUserRole(userId: string, role: UserRole): Promise<UserResponse> {
  const { data } = await apiClient.patch<UserResponse>(
    `/users/${encodeURIComponent(userId)}/role`,
    { role },
  );
  return data;
}

export async function setUserStatus(userId: string, is_active: boolean): Promise<UserResponse> {
  const { data } = await apiClient.patch<UserResponse>(
    `/users/${encodeURIComponent(userId)}/status`,
    { is_active },
  );
  return data;
}

export async function deleteUser(userId: string, hardDelete = false): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(`/users/${encodeURIComponent(userId)}`, {
    params: { hard_delete: hardDelete },
  });
  return data;
}

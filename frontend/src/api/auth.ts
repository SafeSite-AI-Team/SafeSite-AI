import { apiClient } from '../lib/apiClient';
import type {
  MessageResponse,
  RegisterRequest,
  TokenResponse,
  UserResponse,
} from '../types/api';

export async function login(email: string, password: string): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>('/auth/login', { email, password });
  return data;
}

export async function register(payload: RegisterRequest): Promise<UserResponse> {
  const { data } = await apiClient.post<UserResponse>('/auth/register', payload);
  return data;
}

export async function logout(): Promise<MessageResponse> {
  const { data } = await apiClient.post<MessageResponse>('/auth/logout');
  return data;
}

export async function getMe(): Promise<UserResponse> {
  const { data } = await apiClient.get<UserResponse>('/auth/me');
  return data;
}

export async function changePassword(
  current_password: string,
  new_password: string,
): Promise<MessageResponse> {
  const { data } = await apiClient.post<MessageResponse>('/auth/change-password', {
    current_password,
    new_password,
  });
  return data;
}

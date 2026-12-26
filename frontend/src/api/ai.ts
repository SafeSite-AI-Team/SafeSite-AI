import { apiClient } from '../lib/apiClient';
import type { ChatRequest, ChatResponse, GroqStatusResponse } from '../types/api';

export async function getAiStatus(): Promise<GroqStatusResponse> {
  const { data } = await apiClient.get<GroqStatusResponse>('/ai/status');
  return data;
}

export async function sendChatQuestion(payload: ChatRequest): Promise<ChatResponse> {
  const { data } = await apiClient.post<ChatResponse>('/ai/chat', payload, { timeout: 90000 });
  return data;
}

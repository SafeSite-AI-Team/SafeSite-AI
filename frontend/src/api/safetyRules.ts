import { apiClient } from '../lib/apiClient';
import type {
  MessageResponse,
  PaginatedResponse,
  RuleSeverity,
  RuleType,
  SafetyRuleCreateRequest,
  SafetyRuleResponse,
  SafetyRuleUpdateRequest,
} from '../types/api';

export interface ListRulesParams {
  page?: number;
  page_size?: number;
  rule_type?: RuleType;
  severity?: RuleSeverity;
  enabled?: boolean;
}

export async function listSafetyRules(
  params: ListRulesParams = {},
): Promise<PaginatedResponse<SafetyRuleResponse>> {
  const { data } = await apiClient.get<PaginatedResponse<SafetyRuleResponse>>('/safety-rules', {
    params,
  });
  return data;
}

export async function createSafetyRule(
  payload: SafetyRuleCreateRequest,
): Promise<SafetyRuleResponse> {
  const { data } = await apiClient.post<SafetyRuleResponse>('/safety-rules', payload);
  return data;
}

export async function updateSafetyRule(
  ruleId: string,
  payload: SafetyRuleUpdateRequest,
): Promise<SafetyRuleResponse> {
  const { data } = await apiClient.patch<SafetyRuleResponse>(
    `/safety-rules/${encodeURIComponent(ruleId)}`,
    payload,
  );
  return data;
}

export async function setSafetyRuleStatus(
  ruleId: string,
  enabled: boolean,
): Promise<SafetyRuleResponse> {
  const { data } = await apiClient.patch<SafetyRuleResponse>(
    `/safety-rules/${encodeURIComponent(ruleId)}/status`,
    { enabled },
  );
  return data;
}

export async function deleteSafetyRule(ruleId: string, hardDelete = false): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(
    `/safety-rules/${encodeURIComponent(ruleId)}`,
    { params: { hard_delete: hardDelete } },
  );
  return data;
}

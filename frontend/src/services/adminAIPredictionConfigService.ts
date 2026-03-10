import { adminApiClient } from './adminApiClient';
import type { AIPredictionConfigListResponse, AIPredictionConfigItem, UpdateAIPredictionConfigRequest } from '../types/admin';

class AdminAIPredictionConfigService {
  async getList(page?: number, limit?: number): Promise<AIPredictionConfigListResponse> {
    const params = new URLSearchParams();
    if (page) params.append('page', String(page));
    if (limit) params.append('limit', String(limit));
    const qs = params.toString();
    const endpoint = `/admin/ai-prediction-configs${qs ? `?${qs}` : ''}`;
    return adminApiClient.get<AIPredictionConfigListResponse>(endpoint);
  }

  async updateConfig(id: number, request: UpdateAIPredictionConfigRequest): Promise<AIPredictionConfigItem> {
    return adminApiClient.put<AIPredictionConfigItem>(`/admin/ai-prediction-configs/${id}`, request);
  }
}

export const adminAIPredictionConfigService = new AdminAIPredictionConfigService();

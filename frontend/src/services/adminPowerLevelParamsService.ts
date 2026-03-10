import { adminApiClient } from './adminApiClient';
import type { PowerLevelParamsItem, PowerLevelParamsListResponse } from '../types/admin';

class AdminPowerLevelParamsService {
  async getPowerLevelParams(params?: { page?: number; limit?: number }): Promise<PowerLevelParamsListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/power-level-params${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<PowerLevelParamsListResponse>(endpoint);
  }

  async updatePowerLevelParams(
    id: number,
    body: {
      level?: number;
      requisite_one?: string;
      requisite_two?: string;
      requisite_three?: string;
      reward_ratio?: string;
    },
  ): Promise<PowerLevelParamsItem> {
    return adminApiClient.put<PowerLevelParamsItem>(`/admin/power-level-params/${id}`, body);
  }
}

export const adminPowerLevelParamsService = new AdminPowerLevelParamsService();


import { adminApiClient } from './adminApiClient';
import type { TeamLevelParamsItem, TeamLevelParamsListResponse } from '../types/admin';

class AdminTeamLevelParamsService {
  async getList(params?: { page?: number; limit?: number }): Promise<TeamLevelParamsListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/team-level-params${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<TeamLevelParamsListResponse>(endpoint);
  }

  async update(
    id: number,
    body: {
      requisite?: string;
      reward_ratio?: string;
    },
  ): Promise<TeamLevelParamsItem> {
    return adminApiClient.put<TeamLevelParamsItem>(`/admin/team-level-params/${id}`, body);
  }
}

export const adminTeamLevelParamsService = new AdminTeamLevelParamsService();

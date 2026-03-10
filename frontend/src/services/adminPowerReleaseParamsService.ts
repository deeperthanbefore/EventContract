import { adminApiClient } from './adminApiClient';
import type { PowerReleaseParamsItem, PowerReleaseParamsListResponse } from '../types/admin';

class AdminPowerReleaseParamsService {
  async getList(params?: { page?: number; limit?: number }): Promise<PowerReleaseParamsListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/power-release-params${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<PowerReleaseParamsListResponse>(endpoint);
  }

  async create(body: { start_amount: string; end_amount: string; ratio: string }): Promise<PowerReleaseParamsItem> {
    return adminApiClient.post<PowerReleaseParamsItem>('/admin/power-release-params', body);
  }

  async update(
    id: number,
    body: { start_amount?: string; end_amount?: string; ratio?: string },
  ): Promise<PowerReleaseParamsItem> {
    return adminApiClient.put<PowerReleaseParamsItem>(`/admin/power-release-params/${id}`, body);
    }

  async remove(id: number): Promise<PowerReleaseParamsItem> {
    return adminApiClient.delete<PowerReleaseParamsItem>(`/admin/power-release-params/${id}`);
  }
}

export const adminPowerReleaseParamsService = new AdminPowerReleaseParamsService();

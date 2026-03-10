import { adminApiClient } from './adminApiClient';
import type { PowerParamsItem, PowerParamsListResponse } from '../types/admin';

class AdminPowerParamsService {
  async getPowerParams(params?: { page?: number; limit?: number }): Promise<PowerParamsListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/power-params${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<PowerParamsListResponse>(endpoint);
  }

  async createPowerParams(body: { start_amount: string; end_amount: string; ratio: string }): Promise<PowerParamsItem> {
    return adminApiClient.post<PowerParamsItem>('/admin/power-params', body);
  }

  async updatePowerParams(
    id: number,
    body: { start_amount?: string; end_amount?: string; ratio?: string },
  ): Promise<PowerParamsItem> {
    return adminApiClient.put<PowerParamsItem>(`/admin/power-params/${id}`, body);
  }

  async deletePowerParams(id: number): Promise<PowerParamsItem> {
    return adminApiClient.delete<PowerParamsItem>(`/admin/power-params/${id}`);
  }
}

export const adminPowerParamsService = new AdminPowerParamsService();


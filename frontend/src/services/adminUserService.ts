import { adminApiClient } from './adminApiClient';
import type { AdminUserListResponse, AdminUserBalanceItem, AdminUserInsuranceLogListResponse } from '../types/admin';

class AdminUserService {
  async getUsers(params?: { page?: number; limit?: number; wallet_address?: string; unilive_id?: string; referrer_wallet_address?: string; user_level_type?: number; insurance_switch?: number }): Promise<AdminUserListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    if (params?.wallet_address) query.append('wallet_address', params.wallet_address);
    if (params?.unilive_id) query.append('unilive_id', params.unilive_id);
    if (params?.referrer_wallet_address) query.append('referrer_wallet_address', params.referrer_wallet_address);
    if (params?.user_level_type !== undefined) query.append('user_level_type', String(params.user_level_type));
    if (params?.insurance_switch !== undefined) query.append('insurance_switch', String(params.insurance_switch));
    const endpoint = `/admin/users${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<AdminUserListResponse>(endpoint);
  }

  async getUserBalances(userId: number): Promise<AdminUserBalanceItem[]> {
    const resp = await adminApiClient.get<{ items: AdminUserBalanceItem[] }>(`/admin/users/${userId}/balances`);
    return resp.items;
  }

  async getUserInsuranceLogs(userId: number, params?: { page?: number; limit?: number }): Promise<AdminUserInsuranceLogListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/users/${userId}/insurance-logs${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<AdminUserInsuranceLogListResponse>(endpoint);
  }

  async adjustUserBalance(userId: number, data: {
    token_symbol: string;
    amount: string;
    remark?: string;
  }): Promise<void> {
    return adminApiClient.post(`/admin/users/${userId}/balance-adjustment`, data);
  }

  async depositUserBalance(userId: number, data: {
    token_symbol: string;
    amount: string;
    tx_hash: string;
    remark?: string;
  }): Promise<void> {
    return adminApiClient.post(`/admin/users/${userId}/deposit`, data);
  }
}

export const adminUserService = new AdminUserService();

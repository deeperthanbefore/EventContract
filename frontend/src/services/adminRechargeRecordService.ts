import { adminApiClient } from './adminApiClient'
import type { AdminRechargeRecordListResponse } from '../types/admin'

class AdminRechargeRecordService {
  async getRechargeRecords(params?: { page?: number; limit?: number; wallet_address?: string; unilive_id?: string }): Promise<AdminRechargeRecordListResponse> {
    const query = new URLSearchParams()
    if (params?.page) query.append('page', String(params.page))
    if (params?.limit) query.append('limit', String(params.limit))
    if (params?.wallet_address) query.append('wallet_address', params.wallet_address)
    if (params?.unilive_id) query.append('unilive_id', params.unilive_id)
    const endpoint = `/admin/recharge-records${query.toString() ? `?${query.toString()}` : ''}`
    return adminApiClient.get<AdminRechargeRecordListResponse>(endpoint)
  }
}

export const adminRechargeRecordService = new AdminRechargeRecordService()

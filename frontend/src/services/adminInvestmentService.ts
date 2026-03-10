import { adminApiClient } from './adminApiClient'
import type { AdminInvestmentListResponse } from '../types/admin'

class AdminInvestmentService {
  async getInvestments(params?: { page?: number; limit?: number; wallet_address?: string; unilive_id?: string; created_at_start?: string; created_at_end?: string }): Promise<AdminInvestmentListResponse> {
    const query = new URLSearchParams()
    if (params?.page) query.append('page', String(params.page))
    if (params?.limit) query.append('limit', String(params.limit))
    if (params?.wallet_address) query.append('wallet_address', params.wallet_address)
    if (params?.unilive_id) query.append('unilive_id', params.unilive_id)
    if (params?.created_at_start) query.append('created_at_start', params.created_at_start)
    if (params?.created_at_end) query.append('created_at_end', params.created_at_end)
    const endpoint = `/admin/investments${query.toString() ? `?${query.toString()}` : ''}`
    return adminApiClient.get<AdminInvestmentListResponse>(endpoint)
  }
}

export const adminInvestmentService = new AdminInvestmentService()

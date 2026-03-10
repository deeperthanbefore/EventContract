import { adminApiClient } from './adminApiClient'
import type { AdminPositionListResponse } from '../types/admin'

class AdminPositionService {
  async getPositions(params?: { page?: number; limit?: number; wallet_address?: string; type?: number; direction?: string; created_at_start?: string; created_at_end?: string }): Promise<AdminPositionListResponse> {
    const query = new URLSearchParams()
    if (params?.page) query.append('page', String(params.page))
    if (params?.limit) query.append('limit', String(params.limit))
    if (params?.wallet_address) query.append('wallet_address', params.wallet_address)
    if (params?.type !== undefined) query.append('type', String(params.type))
    if (params?.direction) query.append('direction', params.direction)
    if (params?.created_at_start) query.append('created_at_start', params.created_at_start)
    if (params?.created_at_end) query.append('created_at_end', params.created_at_end)
    const endpoint = `/admin/positions${query.toString() ? `?${query.toString()}` : ''}`
    return adminApiClient.get<AdminPositionListResponse>(endpoint)
  }
}

export const adminPositionService = new AdminPositionService()

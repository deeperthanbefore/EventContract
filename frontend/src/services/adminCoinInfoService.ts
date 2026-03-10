import { adminApiClient } from './adminApiClient'

export interface AdminCoinInfoItem {
  id: number
  name: string
  symbol: string
  icon_url: string | null
  type: number | null
  sort: number | null
  created_at: string
}

export interface AdminCoinInfoListResponse {
  items: AdminCoinInfoItem[]
  total: number
  page: number
  limit: number
}

class AdminCoinInfoService {
  async list(params?: { page?: number; limit?: number; name?: string; type?: number }): Promise<AdminCoinInfoListResponse> {
    const query = new URLSearchParams()
    if (params?.page) query.append('page', String(params.page))
    if (params?.limit) query.append('limit', String(params.limit))
    if (params?.name) query.append('name', params.name)
    if (params?.type !== undefined) query.append('type', String(params.type))
    const endpoint = `/admin/coin-info${query.toString() ? `?${query.toString()}` : ''}`
    return adminApiClient.get<AdminCoinInfoListResponse>(endpoint)
  }

  async create(data: { name: string; symbol: string; icon_url?: string; sort?: number; type: number }): Promise<{ id: number }> {
    return adminApiClient.post('/admin/coin-info', data)
  }

  async update(id: number, data: { name?: string; symbol?: string; icon_url?: string; sort?: number; type?: number }): Promise<{ id: number }> {
    return adminApiClient.patch(`/admin/coin-info/${id}`, data)
  }

  async remove(id: number): Promise<{ id: number }> {
    return adminApiClient.delete(`/admin/coin-info/${id}`)
  }
}

export const adminCoinInfoService = new AdminCoinInfoService()

import { adminApiClient } from './adminApiClient'
import type { AdminUserPowerWalletListResponse } from '../types/admin'

class AdminUserPowerWalletService {
  async getUserPowerWallets(params?: { page?: number; limit?: number; wallet_address?: string; unilive_id?: string; created_at_start?: string; created_at_end?: string }): Promise<AdminUserPowerWalletListResponse> {
    const query = new URLSearchParams()
    if (params?.page) query.append('page', String(params.page))
    if (params?.limit) query.append('limit', String(params.limit))
    if (params?.wallet_address) query.append('wallet_address', params.wallet_address)
    if (params?.unilive_id) query.append('unilive_id', params.unilive_id)
    if (params?.created_at_start) query.append('created_at_start', params.created_at_start)
    if (params?.created_at_end) query.append('created_at_end', params.created_at_end)
    const endpoint = `/admin/user-power-wallets${query.toString() ? `?${query.toString()}` : ''}`
    return adminApiClient.get<AdminUserPowerWalletListResponse>(endpoint)
  }
}

export const adminUserPowerWalletService = new AdminUserPowerWalletService()


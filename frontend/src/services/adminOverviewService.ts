import { adminApiClient } from './adminApiClient'
import type { AdminOverviewResponse } from '../types/admin'

class AdminOverviewService {
  async getOverview(): Promise<AdminOverviewResponse> {
    return adminApiClient.get<AdminOverviewResponse>('/admin/overview')
  }
}

export const adminOverviewService = new AdminOverviewService()

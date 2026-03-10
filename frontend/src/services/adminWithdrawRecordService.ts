import { adminApiClient } from './adminApiClient'
import type { AdminWithdrawRecordListResponse } from '../types/admin'

class AdminWithdrawRecordService {
  async getWithdrawRecords(params?: { page?: number; limit?: number; wallet_address?: string; unilive_id?: string; audit_status?: number; token_symbol?: string }): Promise<AdminWithdrawRecordListResponse> {
    const query = new URLSearchParams()
    if (params?.page) query.append('page', String(params.page))
    if (params?.limit) query.append('limit', String(params.limit))
    if (params?.wallet_address) query.append('wallet_address', params.wallet_address)
    if (params?.unilive_id) query.append('unilive_id', params.unilive_id)
    if (params?.audit_status !== undefined) query.append('audit_status', String(params.audit_status))
    if (params?.token_symbol) query.append('token_symbol', params.token_symbol)
    const endpoint = `/admin/withdraw-records${query.toString() ? `?${query.toString()}` : ''}`
    return adminApiClient.get<AdminWithdrawRecordListResponse>(endpoint)
  }

  async auditWithdrawRecord(data: { id: number; audit_status: number; reject_reason?: string; tx_hash?: string }): Promise<void> {
    return adminApiClient.post('/admin/withdraw-records/audit', data)
  }

  async getWithdrawContractInfo(): Promise<{ contract_address: string; abi: unknown[] }> {
    return adminApiClient.get<{ contract_address: string; abi: unknown[] }>('/admin/withdraw-records/withdraw-contract-info')
  }
}

export const adminWithdrawRecordService = new AdminWithdrawRecordService()

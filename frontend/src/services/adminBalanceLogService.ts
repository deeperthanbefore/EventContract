import { adminApiClient } from './adminApiClient';

export interface AdminBalanceLogItem {
  id: number;
  user_id: number;
  unilive_id: string;
  wallet_address: string;
  token_symbol: string;
  trade_type: number;
  trade_item: number;
  title: string | null;
  note: string | null;
  value: string;
  before_balance: string;
  after_balance: string;
  created_at: string;
}

export interface AdminBalanceLogListResponse {
  total: number;
  page: number;
  page_size: number;
  items: AdminBalanceLogItem[];
}

export interface AdminBalanceLogListParams {
  page?: number;
  limit?: number;
  unilive_id?: string;
  wallet_address?: string;
  token_symbol?: string;
  trade_type?: number;
  trade_item?: number;
  start_time?: string;
  end_time?: string;
}

class AdminBalanceLogService {
  async list(params: AdminBalanceLogListParams): Promise<AdminBalanceLogListResponse> {
    const query = new URLSearchParams();
    if (params.page) query.append('page', String(params.page));
    if (params.limit) query.append('limit', String(params.limit));
    if (params.unilive_id) query.append('unilive_id', params.unilive_id);
    if (params.wallet_address) query.append('wallet_address', params.wallet_address);
    if (params.token_symbol) query.append('token_symbol', params.token_symbol);
    if (params.trade_type !== undefined) query.append('trade_type', String(params.trade_type));
    if (params.trade_item !== undefined) query.append('trade_item', String(params.trade_item));
    if (params.start_time) query.append('start_time', params.start_time);
    if (params.end_time) query.append('end_time', params.end_time);

    return adminApiClient.get<AdminBalanceLogListResponse>(`/admin/balance-logs?${query.toString()}`);
  }
}

export const adminBalanceLogService = new AdminBalanceLogService();

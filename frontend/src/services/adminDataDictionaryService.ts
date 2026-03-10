/**
 * 管理员数据字典服务
 * 处理数据字典的列表查询与值更新
 */

import { adminApiClient } from './adminApiClient';
import type {
  DataDictionaryListResponse,
  DataDictionaryItem,
  UpdateDataDictionaryRequest,
} from '../types/admin';

class AdminDataDictionaryService {
  /**
   * 获取数据字典列表（仅 show_status=1），支持名称过滤与分页
   */
  async getList(params?: { name?: string; page?: number; limit?: number }): Promise<DataDictionaryListResponse> {
    const query = new URLSearchParams();
    if (params?.name) query.append('name', params.name);
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/data-dictionary${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<DataDictionaryListResponse>(endpoint);
  }

  /**
   * 更新数据字典值（仅修改 value）
   */
  async updateValue(name: string, request: UpdateDataDictionaryRequest): Promise<DataDictionaryItem> {
    return adminApiClient.put<DataDictionaryItem>(`/admin/data-dictionary/${encodeURIComponent(name)}`, request);
  }
}

export const adminDataDictionaryService = new AdminDataDictionaryService();


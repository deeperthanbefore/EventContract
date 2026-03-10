/**
 * 管理员价格目标服务
 * 处理价格目标的 CRUD 操作
 */

import { adminApiClient } from './adminApiClient';
import type {
  PriceTarget,
  CreatePriceTargetRequest,
  UpdatePriceTargetRequest,
  PriceTargetListResponse,
  PriceTargetQueryParams,
} from '../types/admin';

/**
 * 管理员价格目标服务类
 */
class AdminPriceTargetService {
  /**
   * 获取价格目标列表
   * @param params 查询参数
   * @returns 价格目标列表响应
   */
  async getPriceTargets(params?: PriceTargetQueryParams): Promise<PriceTargetListResponse> {
    const queryParams = new URLSearchParams();
    
    if (params?.symbol) {
      queryParams.append('symbol', params.symbol);
    }
    if (params?.is_active !== undefined) {
      queryParams.append('is_active', String(params.is_active));
    }
    if (params?.page) {
      queryParams.append('page', String(params.page));
    }
    if (params?.limit) {
      queryParams.append('limit', String(params.limit));
    }

    const queryString = queryParams.toString();
    const endpoint = `/admin/price-targets${queryString ? `?${queryString}` : ''}`;
    
    return adminApiClient.get<PriceTargetListResponse>(endpoint);
  }

  /**
   * 创建价格目标
   * @param request 创建请求
   * @returns 创建的价格目标
   */
  async createPriceTarget(request: CreatePriceTargetRequest): Promise<PriceTarget> {
    return adminApiClient.post<PriceTarget>('/admin/price-targets', request);
  }

  /**
   * 更新价格目标
   * @param id 价格目标 ID
   * @param request 更新请求
   * @returns 更新后的价格目标
   */
  async updatePriceTarget(id: number, request: UpdatePriceTargetRequest): Promise<PriceTarget> {
    return adminApiClient.put<PriceTarget>(`/admin/price-targets/${id}`, request);
  }

  /**
   * 删除价格目标（软删除）
   * @param id 价格目标 ID
   * @returns 删除后的价格目标
   */
  async deletePriceTarget(id: number): Promise<PriceTarget> {
    return adminApiClient.delete<PriceTarget>(`/admin/price-targets/${id}`);
  }

  /**
   * 获取单个价格目标
   * @param id 价格目标 ID
   * @returns 价格目标详情
   */
  async getPriceTarget(id: number): Promise<PriceTarget> {
    return adminApiClient.get<PriceTarget>(`/admin/price-targets/${id}`);
  }
}

// 导出单例实例
export const adminPriceTargetService = new AdminPriceTargetService();

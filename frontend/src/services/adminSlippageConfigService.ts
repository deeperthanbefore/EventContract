/**
 * 管理员滑点配置服务
 * 处理滑点配置的 CRUD 操作
 */

import { adminApiClient } from './adminApiClient';
import type {
  SlippageConfig,
  CreateSlippageConfigRequest,
  UpdateSlippageConfigRequest,
  SlippageConfigListResponse,
  SlippageConfigQueryParams,
} from '../types/admin';

/**
 * 管理员滑点配置服务类
 */
class AdminSlippageConfigService {
  /**
   * 获取滑点配置列表
   * @param params 查询参数
   * @returns 滑点配置列表响应
   */
  async getSlippageConfigs(params?: SlippageConfigQueryParams): Promise<SlippageConfigListResponse> {
    const queryParams = new URLSearchParams();
    
    if (params?.type !== undefined) {
      queryParams.append('type', String(params.type));
    }
    if (params?.token_symbol) {
      queryParams.append('token_symbol', params.token_symbol);
    }
    if (params?.symbol_pattern) {
      queryParams.append('symbol_pattern', params.symbol_pattern);
    }
    if (params?.page) {
      queryParams.append('page', String(params.page));
    }
    if (params?.limit) {
      queryParams.append('limit', String(params.limit));
    }

    const queryString = queryParams.toString();
    const endpoint = `/admin/slippage-configs${queryString ? `?${queryString}` : ''}`;
    
    return adminApiClient.get<SlippageConfigListResponse>(endpoint);
  }

  /**
   * 创建滑点配置
   * @param request 创建请求
   * @returns 创建的滑点配置
   */
  async createSlippageConfig(request: CreateSlippageConfigRequest): Promise<SlippageConfig> {
    return adminApiClient.post<SlippageConfig>('/admin/slippage-configs', request);
  }

  /**
   * 获取单个滑点配置
   * @param id 滑点配置 ID
   * @returns 滑点配置详情
   */
  async getSlippageConfig(id: number): Promise<SlippageConfig> {
    return adminApiClient.get<SlippageConfig>(`/admin/slippage-configs/${id}`);
  }

  /**
   * 更新滑点配置
   * @param id 滑点配置 ID
   * @param request 更新请求
   * @returns 更新后的滑点配置
   */
  async updateSlippageConfig(id: number, request: UpdateSlippageConfigRequest): Promise<SlippageConfig> {
    return adminApiClient.put<SlippageConfig>(`/admin/slippage-configs/${id}`, request);
  }

  /**
   * 删除滑点配置
   * @param id 滑点配置 ID
   * @returns 删除后的滑点配置
   */
  async deleteSlippageConfig(id: number): Promise<SlippageConfig> {
    return adminApiClient.delete<SlippageConfig>(`/admin/slippage-configs/${id}`);
  }
}

// 导出单例实例
export const adminSlippageConfigService = new AdminSlippageConfigService();

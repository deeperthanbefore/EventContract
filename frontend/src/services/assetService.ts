/**
 * 资产服务
 * 提供用户资产查询功能
 */

import { apiClient } from './apiClient';
import type { UserAssets } from '../types/asset';

/**
 * 资产服务类
 */
class AssetService {
  /**
   * 获取用户资产列表
   * @returns 用户资产数据
   */
  async getUserAssets(): Promise<UserAssets> {
    try {
      const data = await apiClient.get<UserAssets>('/users/assets');
      return data;
    } catch (error) {
      console.error('获取用户资产失败:', error);
      throw error;
    }
  }
}

// 导出单例实例
export const assetService = new AssetService();

// 重新导出类型以便其他模块使用
export type { Asset, UserAssets } from '../types/asset';

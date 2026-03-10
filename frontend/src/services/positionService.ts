/**
 * 持仓 API 服务
 * 处理持仓创建、查询
 */

import { apiClient } from './apiClient';
import type {
  Position,
  CreatePositionRequest,
  CreatePositionResponse,
  GetPositionsParams,
} from '../types/position';

/**
 * 持仓服务类
 */
class PositionService {
  /**
   * 创建持仓
   * @param request 创建持仓请求参数
   * @returns 创建的持仓信息
   */
  async createPosition(request: CreatePositionRequest): Promise<CreatePositionResponse> {
    return apiClient.post<CreatePositionResponse>('/positions', request);
  }

  /**
   * 获取用户持仓列表
   * @param params 查询参数（可选状态筛选）
   * @returns 持仓列表
   */
  async getUserPositions(params?: GetPositionsParams): Promise<Position[]> {
    // 构建查询字符串
    const queryParams = new URLSearchParams();
    if (params?.status) {
      queryParams.append('status', params.status);
    }

    const queryString = queryParams.toString();
    const endpoint = queryString ? `/positions?${queryString}` : '/positions';

    // 后端返回格式：{ positions: [...], total: number }
    const response = await apiClient.get<{ positions: Position[]; total: number }>(endpoint);
    return response.positions;
  }

  /**
   * 获取指定持仓详情
   * @param positionId 持仓 ID
   * @returns 持仓详情
   */
  async getPositionById(positionId: number): Promise<Position> {
    return apiClient.get<Position>(`/positions/${positionId}`);
  }

}

// 导出单例实例
export const positionService = new PositionService();

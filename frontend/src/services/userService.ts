/**
 * 用户 API 服务
 * 处理用户相关的 API 请求，包括邀请链接和邀请列表
 */

import { apiClient } from './apiClient';

/**
 * 邀请链接响应
 */
export interface ReferralLinkResponse {
  user_id: number;
  referral_code: string;
}

/**
 * 被邀请用户信息
 */
export interface ReferralUser {
  id: number;
  wallet_address: string;
  user_level: number;
  created_at: string;
}

/**
 * 邀请列表响应
 */
export interface ReferralListResponse {
  total: number;
  page: number;
  page_size: number;
  items: ReferralUser[];
}

/**
 * 邀请列表查询参数
 */
export interface ReferralListParams {
  page?: number;
  page_size?: number;
}

/**
 * 用户服务类
 */
class UserService {
  /**
   * 获取邀请链接
   * @returns 邀请链接信息
   */
  async getReferralLink(): Promise<ReferralLinkResponse> {
    return apiClient.get<ReferralLinkResponse>('/users/referral-link');
  }

  /**
   * 获取邀请列表
   * @param params 查询参数（分页）
   * @returns 邀请列表
   */
  async getReferrals(params?: ReferralListParams): Promise<ReferralListResponse> {
    const queryParams = new URLSearchParams();
    
    if (params?.page) {
      queryParams.append('page', params.page.toString());
    }
    
    if (params?.page_size) {
      queryParams.append('page_size', params.page_size.toString());
    }

    const queryString = queryParams.toString();
    const endpoint = queryString 
      ? `/users/referrals?${queryString}` 
      : '/users/referrals';

    return apiClient.get<ReferralListResponse>(endpoint);
  }
}

// 导出单例实例
export const userService = new UserService();

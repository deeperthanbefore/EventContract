/**
 * 认证 API 服务
 * 处理用户登录、Token 刷新和用户信息获取
 */

import { apiClient } from './apiClient';

/**
 * 登录请求参数
 */
export interface LoginRequest {
  wallet_address: string;
  signature: string;
  message: string;
  referrer_code: string | null;
}

/**
 * 获取 nonce 请求参数
 */
export interface NonceRequest {
  wallet_address: string;
}

/**
 * 获取 nonce 响应
 */
export interface NonceResponse {
  nonce: string;
  message: string;
  expires_at: string;
}

/**
 * 用户信息
 */
export interface UserInfo {
  id: number;
  wallet_address: string;
  user_level: number;
  referrer_id: number | null;
  referrer_code: string;
  created_at: string;
  updated_at: string;
}

/**
 * 登录响应
 */
export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserInfo;
}

/**
 * Token 响应
 */
export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

/**
 * 认证服务类
 */
class AuthService {
  /**
   * 获取登录挑战 nonce
   * @param request 请求参数
   * @returns 登录挑战信息
   */
  async getLoginNonce(request: NonceRequest): Promise<NonceResponse> {
    return apiClient.post<NonceResponse>(
      '/auth/nonce',
      request,
      { skipAuth: true },
    );
  }

  /**
   * 用户登录
   * @param request 登录请求参数
   * @returns 登录响应，包含 Token 和用户信息
   */
  async login(request: LoginRequest): Promise<LoginResponse> {
    const response = await apiClient.post<LoginResponse>(
      '/auth/login',
      request,
      { skipAuth: true } // 登录请求不需要 Token
    );

    // 保存 Token
    apiClient.saveToken(response.access_token, response.expires_in);

    return response;
  }

  /**
   * 刷新 Token
   * @returns 新的 Token 信息
   */
  async refreshToken(): Promise<TokenResponse> {
    const response = await apiClient.post<TokenResponse>(
      '/auth/refresh',
      undefined,
      { skipRefresh: true } // 刷新请求不应触发自动刷新
    );

    // 保存新 Token
    apiClient.saveToken(response.access_token, response.expires_in);

    return response;
  }

  /**
   * 获取当前用户信息
   * @returns 当前用户信息
   */
  async getCurrentUser(): Promise<UserInfo> {
    return apiClient.get<UserInfo>('/auth/me');
  }

  /**
   * 登出
   * 清除本地存储的 Token
   */
  logout(): void {
    apiClient.clearToken();
  }

  /**
   * 检查是否已登录
   * @returns 是否存在有效 Token
   */
  isAuthenticated(): boolean {
    return apiClient.getToken() !== null;
  }
}

// 导出单例实例
export const authService = new AuthService();

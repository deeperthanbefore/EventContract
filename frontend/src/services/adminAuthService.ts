/**
 * 管理员认证服务
 * 处理管理员登录、Token 刷新和管理员信息获取
 */

import { adminApiClient } from './adminApiClient';
import type {
  AdminInfo,
  AdminNonceRequest,
  AdminNonceResponse,
  AdminLoginRequest,
  AdminLoginResponse,
  AdminTokenRefreshResponse,
} from '../types/admin';

/**
 * 管理员认证服务类
 */
class AdminAuthService {
  /**
   * 获取登录 Nonce
   * @param walletAddress 钱包地址
   * @returns Nonce 响应，包含 nonce 和需要签名的消息
   */
  async getNonce(walletAddress: string): Promise<AdminNonceResponse> {
    const request: AdminNonceRequest = {
      wallet_address: walletAddress.toLowerCase(),
    };
    
    return adminApiClient.post<AdminNonceResponse>(
      '/admin/auth/nonce',
      request,
      { skipAuth: true }
    );
  }

  /**
   * 管理员登录
   * @param request 登录请求参数
   * @returns 登录响应，包含 Token 和管理员信息
   */
  async login(request: AdminLoginRequest): Promise<AdminLoginResponse> {
    const response = await adminApiClient.post<AdminLoginResponse>(
      '/admin/auth/login',
      {
        wallet_address: request.wallet_address.toLowerCase(),
        signature: request.signature,
        message: request.message,
      },
      { skipAuth: true }
    );

    // 保存管理员 Token
    adminApiClient.saveToken(response.access_token, response.expires_in);

    return response;
  }

  /**
   * 刷新管理员 Token
   * @returns 新的 Token 信息
   */
  async refreshToken(): Promise<AdminTokenRefreshResponse> {
    const response = await adminApiClient.post<AdminTokenRefreshResponse>(
      '/admin/auth/refresh',
      undefined,
      { skipRefresh: true }
    );

    // 保存新 Token
    adminApiClient.saveToken(response.access_token, response.expires_in);

    return response;
  }

  /**
   * 获取当前管理员信息
   * @returns 当前管理员信息
   */
  async getCurrentAdmin(): Promise<AdminInfo> {
    return adminApiClient.get<AdminInfo>('/admin/auth/me');
  }

  /**
   * 管理员登出
   * 清除本地存储的管理员 Token
   */
  logout(): void {
    adminApiClient.clearToken();
  }

  /**
   * 检查管理员是否已登录
   * @returns 是否存在有效的管理员 Token
   */
  isAuthenticated(): boolean {
    return adminApiClient.getToken() !== null;
  }
}

// 导出单例实例
export const adminAuthService = new AdminAuthService();

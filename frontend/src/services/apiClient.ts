/**
 * API 客户端服务
 * 提供统一的 API 请求封装，自动处理 JWT Token 和刷新逻辑
 */

// Token 存储键
const TOKEN_KEY = 'instantContract_access_token';
const TOKEN_EXPIRY_KEY = 'instantContract_token_expiry';

// API 基础 URL
// 开发环境：直连后端服务 (http://localhost:8000/api/v1)
// 生产环境：通过 nginx 反向代理 (/api/v1)
const API_BASE_URL = import.meta.env.VITE_API_URL || '/api/v1';

// Token 刷新阈值（1小时）
const TOKEN_REFRESH_THRESHOLD = 60 * 60 * 1000;

/**
 * API 错误类型
 */
export type ApiErrorType = 
  | 'UNAUTHORIZED'
  | 'FORBIDDEN'
  | 'NOT_FOUND'
  | 'VALIDATION_ERROR'
  | 'SERVER_ERROR'
  | 'NETWORK_ERROR'
  | 'UNKNOWN';

/**
 * API 错误类
 */
export class ApiError extends Error {
  type: ApiErrorType;
  code?: string;
  details?: any;
  
  constructor(type: ApiErrorType, message: string, code?: string, details?: any) {
    super(message);
    this.type = type;
    this.code = code;
    this.details = details;
    this.name = 'ApiError';
  }
}

/**
 * API 响应格式
 */
export interface ApiResponse<T = any> {
  success: boolean;
  data?: T;
  error?: {
    code: string;
    message: string;
    details?: any;
  };
}

/**
 * 请求配置
 */
export interface RequestConfig extends RequestInit {
  skipAuth?: boolean;
  skipRefresh?: boolean;
}

/**
 * API 客户端类
 */
class ApiClient {
  private isRefreshing = false;
  private refreshPromise: Promise<string> | null = null;

  /**
   * 保存 Token 到本地存储
   */
  saveToken(token: string, expiresIn: number): void {
    try {
      localStorage.setItem(TOKEN_KEY, token);
      const expiryTime = Date.now() + expiresIn * 1000;
      localStorage.setItem(TOKEN_EXPIRY_KEY, expiryTime.toString());
    } catch (error) {
      console.error('保存 Token 失败:', error);
    }
  }

  /**
   * 获取存储的 Token
   */
  getToken(): string | null {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch (error) {
      console.error('获取 Token 失败:', error);
      return null;
    }
  }

  /**
   * 清除 Token
   */
  clearToken(): void {
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(TOKEN_EXPIRY_KEY);
    } catch (error) {
      console.error('清除 Token 失败:', error);
    }
  }

  /**
   * 检查 Token 是否需要刷新
   */
  private shouldRefreshToken(): boolean {
    try {
      const expiryStr = localStorage.getItem(TOKEN_EXPIRY_KEY);
      if (!expiryStr) return false;

      const expiryTime = parseInt(expiryStr, 10);
      const timeUntilExpiry = expiryTime - Date.now();

      // 如果剩余时间少于阈值，需要刷新
      return timeUntilExpiry > 0 && timeUntilExpiry < TOKEN_REFRESH_THRESHOLD;
    } catch (error) {
      console.error('检查 Token 过期时间失败:', error);
      return false;
    }
  }

  /**
   * 刷新 Token
   */
  private async refreshToken(): Promise<string> {
    // 如果正在刷新，返回现有的 Promise
    if (this.isRefreshing && this.refreshPromise) {
      return this.refreshPromise;
    }

    this.isRefreshing = true;
    this.refreshPromise = (async () => {
      try {
        const oldToken = this.getToken();
        if (!oldToken) {
          throw new ApiError('UNAUTHORIZED', '未找到 Token');
        }

        const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${oldToken}`,
          },
        });

        if (!response.ok) {
          throw new ApiError('UNAUTHORIZED', 'Token 刷新失败');
        }

        const result: ApiResponse<{
          access_token: string;
          expires_in: number;
        }> = await response.json();

        if (!result.success || !result.data) {
          throw new ApiError('UNAUTHORIZED', 'Token 刷新失败');
        }

        const { access_token, expires_in } = result.data;
        this.saveToken(access_token, expires_in);

        return access_token;
      } finally {
        this.isRefreshing = false;
        this.refreshPromise = null;
      }
    })();

    return this.refreshPromise;
  }

  /**
   * 发送 HTTP 请求
   */
  async request<T = any>(
    endpoint: string,
    config: RequestConfig = {}
  ): Promise<T> {
    const { skipAuth = false, skipRefresh = false, ...fetchConfig } = config;

    // 构建完整 URL
    const url = `${API_BASE_URL}${endpoint}`;

    // 准备请求头
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(fetchConfig.headers as Record<string, string>),
    };

    // 如果不跳过认证，添加 Token
    if (!skipAuth) {
      // 检查是否需要刷新 Token
      if (!skipRefresh && this.shouldRefreshToken()) {
        try {
          await this.refreshToken();
        } catch (error) {
          console.warn('Token 刷新失败，继续使用旧 Token:', error);
        }
      }

      const token = this.getToken();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }

    try {
      // 发送请求
      const response = await fetch(url, {
        ...fetchConfig,
        headers,
      });

      // 解析响应
      const result: ApiResponse<T> = await response.json();

      // 处理错误响应
      if (!response.ok || !result.success) {
        const error = result.error || {
          code: 'UNKNOWN',
          message: '请求失败',
        };

        // 根据状态码确定错误类型
        let errorType: ApiErrorType = 'UNKNOWN';
        if (response.status === 401) {
          errorType = 'UNAUTHORIZED';
          // 401 错误时清除 Token
          this.clearToken();
        } else if (response.status === 403) {
          errorType = 'FORBIDDEN';
        } else if (response.status === 404) {
          errorType = 'NOT_FOUND';
        } else if (response.status === 400) {
          errorType = 'VALIDATION_ERROR';
        } else if (response.status >= 500) {
          errorType = 'SERVER_ERROR';
        }

        throw new ApiError(
          errorType,
          error.message,
          error.code,
          error.details
        );
      }

      return result.data as T;
    } catch (error: any) {
      // 处理网络错误
      if (error instanceof TypeError && error.message.includes('fetch')) {
        throw new ApiError('NETWORK_ERROR', '网络连接失败，请检查网络');
      }

      // 如果已经是 ApiError，直接抛出
      if (error instanceof ApiError) {
        throw error;
      }

      // 其他未知错误
      throw new ApiError('UNKNOWN', error.message || '请求失败');
    }
  }

  /**
   * GET 请求
   */
  async get<T = any>(endpoint: string, config?: RequestConfig): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'GET',
    });
  }

  /**
   * POST 请求
   */
  async post<T = any>(
    endpoint: string,
    data?: any,
    config?: RequestConfig
  ): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'POST',
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  /**
   * PUT 请求
   */
  async put<T = any>(
    endpoint: string,
    data?: any,
    config?: RequestConfig
  ): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'PUT',
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  /**
   * DELETE 请求
   */
  async delete<T = any>(endpoint: string, config?: RequestConfig): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'DELETE',
    });
  }
}

// 导出单例实例
export const apiClient = new ApiClient();

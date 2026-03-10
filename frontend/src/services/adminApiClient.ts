/**
 * 管理员 API 客户端服务
 * 独立的 API 客户端，使用单独的 token 存储，与主用户认证完全隔离
 */

// 管理员 Token 存储键（与主用户 Token 分离）
const ADMIN_TOKEN_KEY = 'instantContract_admin_access_token';
const ADMIN_TOKEN_EXPIRY_KEY = 'instantContract_admin_token_expiry';

// API 基础 URL
const API_BASE_URL = import.meta.env.VITE_API_URL || '/api/v1';

// Token 刷新阈值（1小时）
const TOKEN_REFRESH_THRESHOLD = 60 * 60 * 1000;

/**
 * API 错误类型
 */
export type AdminApiErrorType = 
  | 'UNAUTHORIZED'
  | 'FORBIDDEN'
  | 'NOT_FOUND'
  | 'VALIDATION_ERROR'
  | 'SERVER_ERROR'
  | 'NETWORK_ERROR'
  | 'UNKNOWN';

/**
 * 管理员 API 错误类
 */
export class AdminApiError extends Error {
  type: AdminApiErrorType;
  code?: string;
  details?: unknown;
  
  constructor(type: AdminApiErrorType, message: string, code?: string, details?: unknown) {
    super(message);
    this.type = type;
    this.code = code;
    this.details = details;
    this.name = 'AdminApiError';
  }
}

/**
 * API 响应格式
 */
export interface AdminApiResponse<T = unknown> {
  success: boolean;
  data?: T;
  error?: {
    code: string;
    message: string;
    details?: unknown;
  };
}

/**
 * 请求配置
 */
export interface AdminRequestConfig extends RequestInit {
  skipAuth?: boolean;
  skipRefresh?: boolean;
}


/**
 * 管理员 API 客户端类
 */
class AdminApiClient {
  private isRefreshing = false;
  private refreshPromise: Promise<string> | null = null;

  /**
   * 保存管理员 Token 到本地存储
   */
  saveToken(token: string, expiresIn: number): void {
    try {
      localStorage.setItem(ADMIN_TOKEN_KEY, token);
      const expiryTime = Date.now() + expiresIn * 1000;
      localStorage.setItem(ADMIN_TOKEN_EXPIRY_KEY, expiryTime.toString());
    } catch (error) {
      console.error('保存管理员 Token 失败:', error);
    }
  }

  /**
   * 获取存储的管理员 Token
   */
  getToken(): string | null {
    try {
      return localStorage.getItem(ADMIN_TOKEN_KEY);
    } catch (error) {
      console.error('获取管理员 Token 失败:', error);
      return null;
    }
  }

  /**
   * 清除管理员 Token
   */
  clearToken(): void {
    try {
      localStorage.removeItem(ADMIN_TOKEN_KEY);
      localStorage.removeItem(ADMIN_TOKEN_EXPIRY_KEY);
    } catch (error) {
      console.error('清除管理员 Token 失败:', error);
    }
  }

  /**
   * 检查管理员 Token 是否需要刷新
   */
  private shouldRefreshToken(): boolean {
    try {
      const expiryStr = localStorage.getItem(ADMIN_TOKEN_EXPIRY_KEY);
      if (!expiryStr) return false;

      const expiryTime = parseInt(expiryStr, 10);
      const timeUntilExpiry = expiryTime - Date.now();

      return timeUntilExpiry > 0 && timeUntilExpiry < TOKEN_REFRESH_THRESHOLD;
    } catch (error) {
      console.error('检查管理员 Token 过期时间失败:', error);
      return false;
    }
  }

  /**
   * 刷新管理员 Token
   */
  private async refreshToken(): Promise<string> {
    if (this.isRefreshing && this.refreshPromise) {
      return this.refreshPromise;
    }

    this.isRefreshing = true;
    this.refreshPromise = (async () => {
      try {
        const oldToken = this.getToken();
        if (!oldToken) {
          throw new AdminApiError('UNAUTHORIZED', '未找到管理员 Token');
        }

        const response = await fetch(`${API_BASE_URL}/admin/auth/refresh`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${oldToken}`,
          },
        });

        if (!response.ok) {
          throw new AdminApiError('UNAUTHORIZED', '管理员 Token 刷新失败');
        }

        const result: AdminApiResponse<{
          access_token: string;
          expires_in: number;
        }> = await response.json();

        if (!result.success || !result.data) {
          throw new AdminApiError('UNAUTHORIZED', '管理员 Token 刷新失败');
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
  async request<T = unknown>(
    endpoint: string,
    config: AdminRequestConfig = {}
  ): Promise<T> {
    const { skipAuth = false, skipRefresh = false, ...fetchConfig } = config;

    const url = `${API_BASE_URL}${endpoint}`;

    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(fetchConfig.headers as Record<string, string>),
    };

    if (!skipAuth) {
      if (!skipRefresh && this.shouldRefreshToken()) {
        try {
          await this.refreshToken();
        } catch (error) {
          console.warn('管理员 Token 刷新失败，继续使用旧 Token:', error);
        }
      }

      const token = this.getToken();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }

    try {
      const response = await fetch(url, {
        ...fetchConfig,
        headers,
      });

      const result: AdminApiResponse<T> = await response.json();

      if (!response.ok || !result.success) {
        const error = result.error || {
          code: 'UNKNOWN',
          message: '请求失败',
        };

        let errorType: AdminApiErrorType = 'UNKNOWN';
        if (response.status === 401) {
          errorType = 'UNAUTHORIZED';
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

        throw new AdminApiError(
          errorType,
          error.message,
          error.code,
          error.details
        );
      }

      return result.data as T;
    } catch (error: unknown) {
      if (error instanceof TypeError && error.message.includes('fetch')) {
        throw new AdminApiError('NETWORK_ERROR', '网络连接失败，请检查网络');
      }

      if (error instanceof AdminApiError) {
        throw error;
      }

      throw new AdminApiError('UNKNOWN', (error as Error).message || '请求失败');
    }
  }

  /**
   * GET 请求
   */
  async get<T = unknown>(endpoint: string, config?: AdminRequestConfig): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'GET',
    });
  }

  /**
   * POST 请求
   */
  async post<T = unknown>(
    endpoint: string,
    data?: unknown,
    config?: AdminRequestConfig
  ): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'POST',
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  async postFormData<T = unknown>(
    endpoint: string,
    formData: FormData,
    config?: AdminRequestConfig
  ): Promise<T> {
    const { skipAuth = false, skipRefresh = false, ...fetchConfig } = config || {};
    const url = `${API_BASE_URL}${endpoint}`;
    const headers: Record<string, string> = {
      ...(fetchConfig.headers as Record<string, string>),
    };
    if (!skipAuth) {
      if (!skipRefresh && this.shouldRefreshToken()) {
        try {
          await this.refreshToken();
        } catch {}
      }
      const token = this.getToken();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }
    const response = await fetch(url, {
      ...fetchConfig,
      method: 'POST',
      headers,
      body: formData,
    });
    const result: AdminApiResponse<T> = await response.json();
    if (!response.ok || !result.success) {
      const error = result.error || { code: 'UNKNOWN', message: '请求失败' };
      let errorType: AdminApiErrorType = 'UNKNOWN';
      if (response.status === 401) {
        errorType = 'UNAUTHORIZED';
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
      throw new AdminApiError(errorType, error.message, error.code, error.details);
    }
    return result.data as T;
  }

  /**
   * PUT 请求
   */
  async put<T = unknown>(
    endpoint: string,
    data?: unknown,
    config?: AdminRequestConfig
  ): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'PUT',
      body: data ? JSON.stringify(data) : undefined,
    });
  }
 
  /**
   * PATCH 请求
   */
  async patch<T = unknown>(
    endpoint: string,
    data?: unknown,
    config?: AdminRequestConfig
  ): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'PATCH',
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  /**
   * DELETE 请求
   */
  async delete<T = unknown>(endpoint: string, config?: AdminRequestConfig): Promise<T> {
    return this.request<T>(endpoint, {
      ...config,
      method: 'DELETE',
    });
  }
}

// 导出单例实例
export const adminApiClient = new AdminApiClient();

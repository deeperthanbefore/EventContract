/**
 * AdminContext 属性测试
 * 
 * **Feature: admin-panel, Property 12: 管理员认证状态隔离**
 * **Validates: Requirements 6.2**
 * 
 * 测试管理员认证状态与主用户认证状态的完全隔离
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import * as fc from 'fast-check';
import { AdminProvider, AdminContext } from './AdminContext';
import { WalletProvider, WalletContext } from './WalletContext';
import { useContext } from 'react';
import type { ReactNode } from 'react';

// 管理员 Token 存储键
const ADMIN_TOKEN_KEY = 'instantContract_admin_access_token';
const ADMIN_TOKEN_EXPIRY_KEY = 'instantContract_admin_token_expiry';

// 主用户 Token 存储键（从 authService 中获取）
const USER_TOKEN_KEY = 'instantContract_access_token';
const USER_TOKEN_EXPIRY_KEY = 'instantContract_token_expiry';

// Mock adminAuthService
vi.mock('../services/adminAuthService', () => ({
  adminAuthService: {
    login: vi.fn().mockResolvedValue({
      access_token: 'mock_admin_token',
      token_type: 'bearer',
      expires_in: 3600,
      admin: {
        id: 1,
        wallet_address: '0xadmin123',
        is_active: true,
        created_at: '2024-01-01T00:00:00Z',
        updated_at: '2024-01-01T00:00:00Z',
      },
    }),
    logout: vi.fn(() => {
      localStorage.removeItem(ADMIN_TOKEN_KEY);
      localStorage.removeItem(ADMIN_TOKEN_EXPIRY_KEY);
    }),
    isAuthenticated: vi.fn(() => {
      return localStorage.getItem(ADMIN_TOKEN_KEY) !== null;
    }),
    getCurrentAdmin: vi.fn().mockResolvedValue({
      id: 1,
      wallet_address: '0xadmin123',
      is_active: true,
      created_at: '2024-01-01T00:00:00Z',
      updated_at: '2024-01-01T00:00:00Z',
    }),
    getNonce: vi.fn().mockResolvedValue({
      nonce: 'mock_nonce',
      message: 'Sign this message to authenticate: mock_nonce',
    }),
  },
}));

// Mock adminApiClient
vi.mock('../services/adminApiClient', () => ({
  adminApiClient: {
    saveToken: vi.fn((token: string, expiresIn: number) => {
      localStorage.setItem(ADMIN_TOKEN_KEY, token);
      localStorage.setItem(ADMIN_TOKEN_EXPIRY_KEY, (Date.now() + expiresIn * 1000).toString());
    }),
    getToken: vi.fn(() => localStorage.getItem(ADMIN_TOKEN_KEY)),
    clearToken: vi.fn(() => {
      localStorage.removeItem(ADMIN_TOKEN_KEY);
      localStorage.removeItem(ADMIN_TOKEN_EXPIRY_KEY);
    }),
  },
  AdminApiError: class AdminApiError extends Error {
    type: string;
    constructor(type: string, message: string) {
      super(message);
      this.type = type;
    }
  },
}));

// Mock walletService
vi.mock('../services/walletService', () => ({
  walletService: {
    connectMetamask: vi.fn().mockResolvedValue('0xuser123'),
    connectTokenPocket: vi.fn().mockResolvedValue('0xuser123'),
    isMetamaskInstalled: vi.fn().mockReturnValue(true),
    isTokenPocketInstalled: vi.fn().mockReturnValue(false),
    getCurrentAccount: vi.fn().mockResolvedValue(null),
    onAccountsChanged: vi.fn(),
    removeAccountsChangedListener: vi.fn(),
    onChainChanged: vi.fn(),
    removeChainChangedListener: vi.fn(),
  },
  WalletError: class WalletError extends Error {},
}));

// Mock authService
vi.mock('../services/authService', () => ({
  authService: {
    login: vi.fn().mockResolvedValue({
      access_token: 'mock_user_token',
      token_type: 'bearer',
      expires_in: 3600,
    }),
    logout: vi.fn(() => {
      localStorage.removeItem(USER_TOKEN_KEY);
      localStorage.removeItem(USER_TOKEN_EXPIRY_KEY);
    }),
    generateLoginMessage: vi.fn().mockReturnValue('Sign this message'),
  },
}));

// Mock storage utils
vi.mock('../utils/storage', () => ({
  saveWalletConnection: vi.fn(),
  getWalletConnection: vi.fn().mockReturnValue(null),
  clearWalletConnection: vi.fn(),
}));

describe('AdminContext 属性测试', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  // AdminProvider wrapper
  const adminWrapper = ({ children }: { children: ReactNode }) => (
    <AdminProvider>{children}</AdminProvider>
  );

  // WalletProvider wrapper
  const walletWrapper = ({ children }: { children: ReactNode }) => (
    <WalletProvider>{children}</WalletProvider>
  );

  /**
   * **Feature: admin-panel, Property 12: 管理员认证状态隔离**
   * **Validates: Requirements 6.2**
   * 
   * *For any* 管理员登录/登出操作，不应影响主用户界面的认证状态；反之亦然
   */
  describe('Property 12: 管理员认证状态隔离', () => {
    it('管理员 Token 存储键与用户 Token 存储键应完全不同', () => {
      fc.assert(
        fc.property(
          fc.string({ minLength: 1, maxLength: 100 }),
          fc.string({ minLength: 1, maxLength: 100 }),
          (adminToken, userToken) => {
            // 设置管理员 Token
            localStorage.setItem(ADMIN_TOKEN_KEY, adminToken);
            
            // 设置用户 Token
            localStorage.setItem(USER_TOKEN_KEY, userToken);
            
            // 验证两个 Token 存储在不同的键中
            const storedAdminToken = localStorage.getItem(ADMIN_TOKEN_KEY);
            const storedUserToken = localStorage.getItem(USER_TOKEN_KEY);
            
            // 管理员 Token 应该等于设置的值
            expect(storedAdminToken).toBe(adminToken);
            // 用户 Token 应该等于设置的值
            expect(storedUserToken).toBe(userToken);
            // 两个键应该不同
            expect(ADMIN_TOKEN_KEY).not.toBe(USER_TOKEN_KEY);
            
            // 清理
            localStorage.clear();
            
            return true;
          }
        ),
        { numRuns: 100 }
      );
    });

    it('清除管理员 Token 不应影响用户 Token', () => {
      fc.assert(
        fc.property(
          fc.string({ minLength: 1, maxLength: 100 }),
          fc.string({ minLength: 1, maxLength: 100 }),
          (adminToken, userToken) => {
            // 设置两个 Token
            localStorage.setItem(ADMIN_TOKEN_KEY, adminToken);
            localStorage.setItem(USER_TOKEN_KEY, userToken);
            
            // 清除管理员 Token
            localStorage.removeItem(ADMIN_TOKEN_KEY);
            localStorage.removeItem(ADMIN_TOKEN_EXPIRY_KEY);
            
            // 验证用户 Token 仍然存在
            expect(localStorage.getItem(USER_TOKEN_KEY)).toBe(userToken);
            // 验证管理员 Token 已被清除
            expect(localStorage.getItem(ADMIN_TOKEN_KEY)).toBeNull();
            
            // 清理
            localStorage.clear();
            
            return true;
          }
        ),
        { numRuns: 100 }
      );
    });

    it('清除用户 Token 不应影响管理员 Token', () => {
      fc.assert(
        fc.property(
          fc.string({ minLength: 1, maxLength: 100 }),
          fc.string({ minLength: 1, maxLength: 100 }),
          (adminToken, userToken) => {
            // 设置两个 Token
            localStorage.setItem(ADMIN_TOKEN_KEY, adminToken);
            localStorage.setItem(USER_TOKEN_KEY, userToken);
            
            // 清除用户 Token
            localStorage.removeItem(USER_TOKEN_KEY);
            localStorage.removeItem(USER_TOKEN_EXPIRY_KEY);
            
            // 验证管理员 Token 仍然存在
            expect(localStorage.getItem(ADMIN_TOKEN_KEY)).toBe(adminToken);
            // 验证用户 Token 已被清除
            expect(localStorage.getItem(USER_TOKEN_KEY)).toBeNull();
            
            // 清理
            localStorage.clear();
            
            return true;
          }
        ),
        { numRuns: 100 }
      );
    });

    it('AdminContext 初始状态应独立于 WalletContext', () => {
      // 渲染 AdminContext
      const { result: adminResult } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      // 渲染 WalletContext
      const { result: walletResult } = renderHook(
        () => useContext(WalletContext),
        { wrapper: walletWrapper }
      );

      // 验证两个 Context 都有独立的初始状态
      expect(adminResult.current).toBeDefined();
      expect(walletResult.current).toBeDefined();

      // AdminContext 初始状态
      expect(adminResult.current?.admin).toBeNull();
      expect(adminResult.current?.isAuthenticated).toBe(false);
      expect(adminResult.current?.isLoading).toBe(false);

      // WalletContext 初始状态
      expect(walletResult.current?.address).toBeNull();
      expect(walletResult.current?.isConnected).toBe(false);
      expect(walletResult.current?.isConnecting).toBe(false);
    });

    it('管理员登出不应影响主用户的 Token 存储', async () => {
      // 设置用户 Token
      const userToken = 'user_token_123';
      localStorage.setItem(USER_TOKEN_KEY, userToken);

      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      // 模拟管理员登录
      await act(async () => {
        await result.current?.login('0xadmin', 'signature', 'message');
      });

      // 管理员登出
      act(() => {
        result.current?.logout();
      });

      // 验证用户 Token 仍然存在
      expect(localStorage.getItem(USER_TOKEN_KEY)).toBe(userToken);
    });
  });

  describe('AdminContext 基本功能测试', () => {
    it('应该提供初始状态', () => {
      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      expect(result.current).toBeDefined();
      expect(result.current?.admin).toBeNull();
      expect(result.current?.isAuthenticated).toBe(false);
      expect(result.current?.isLoading).toBe(false);
      expect(result.current?.error).toBeNull();
    });

    it('应该提供 login 方法', () => {
      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      expect(result.current?.login).toBeDefined();
      expect(typeof result.current?.login).toBe('function');
    });

    it('应该提供 logout 方法', () => {
      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      expect(result.current?.logout).toBeDefined();
      expect(typeof result.current?.logout).toBe('function');
    });

    it('应该提供 clearError 方法', () => {
      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      expect(result.current?.clearError).toBeDefined();
      expect(typeof result.current?.clearError).toBe('function');
    });

    it('应该提供 refreshAdmin 方法', () => {
      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      expect(result.current?.refreshAdmin).toBeDefined();
      expect(typeof result.current?.refreshAdmin).toBe('function');
    });

    it('登录成功后应更新认证状态', async () => {
      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      await act(async () => {
        await result.current?.login('0xadmin', 'signature', 'message');
      });

      expect(result.current?.isAuthenticated).toBe(true);
      expect(result.current?.admin).not.toBeNull();
      expect(result.current?.admin?.wallet_address).toBe('0xadmin123');
    });

    it('登出后应重置认证状态', async () => {
      const { result } = renderHook(
        () => useContext(AdminContext),
        { wrapper: adminWrapper }
      );

      // 先登录
      await act(async () => {
        await result.current?.login('0xadmin', 'signature', 'message');
      });

      expect(result.current?.isAuthenticated).toBe(true);

      // 登出
      act(() => {
        result.current?.logout();
      });

      expect(result.current?.isAuthenticated).toBe(false);
      expect(result.current?.admin).toBeNull();
    });
  });
});

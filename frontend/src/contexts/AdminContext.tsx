import React, { createContext, useState, useEffect, useCallback } from 'react';
import type { ReactNode } from 'react';
import type { AdminState, AdminContextValue } from '../types/admin';
import { adminAuthService } from '../services/adminAuthService';
import { AdminApiError } from '../services/adminApiClient';
import { ethers } from 'ethers';
import type { WalletType } from '../types/wallet';

/**
 * 初始管理员状态
 */
const initialState: AdminState = {
  admin: null,
  isAuthenticated: false,
  isLoading: false,
  error: null,
};

/**
 * 创建管理员上下文
 * 与主用户上下文（WalletContext）完全隔离
 */
export const AdminContext = createContext<AdminContextValue | undefined>(undefined);

type InjectedEthereumProvider = {
  isMetaMask?: boolean;
  isTokenPocket?: boolean;
  request: (args: { method: string; params?: unknown[] }) => Promise<unknown>;
  on?: (event: string, callback: (...args: unknown[]) => void) => void;
  removeListener?: (event: string, callback: (...args: unknown[]) => void) => void;
};

type MultiInjectedEthereumProvider = InjectedEthereumProvider & {
  providers?: InjectedEthereumProvider[];
};

/**
 * AdminProvider 组件属性
 */
interface AdminProviderProps {
  children: ReactNode;
}

/**
 * AdminProvider 组件
 * 提供全局管理员认证状态管理
 * 与主用户界面的认证状态完全隔离
 */
export const AdminProvider: React.FC<AdminProviderProps> = ({ children }) => {
  const [state, setState] = useState<AdminState>(initialState);

  /**
   * 管理员登录
   * @param walletAddress - 钱包地址
   * @param signature - 签名
   * @param message - 签名消息
   */
  const login = useCallback(async (
    walletAddress: string,
    signature: string,
    message: string
  ) => {
    setState(prev => ({
      ...prev,
      isLoading: true,
      error: null,
    }));

    try {
      const response = await adminAuthService.login({
        wallet_address: walletAddress,
        signature,
        message,
      });

      setState({
        admin: response.admin,
        isAuthenticated: true,
        isLoading: false,
        error: null,
      });
    } catch (error) {
      let errorMessage = '登录失败，请重试';
      
      if (error instanceof AdminApiError) {
        if (error.type === 'UNAUTHORIZED') {
          errorMessage = '该钱包未被授权为管理员';
        } else if (error.type === 'FORBIDDEN') {
          errorMessage = '管理员账户已被禁用';
        } else {
          errorMessage = error.message;
        }
      }

      setState(prev => ({
        ...prev,
        isLoading: false,
        error: errorMessage,
      }));

      throw error;
    }
  }, []);

  /**
   * 管理员登出
   * 清除管理员会话并重置状态
   */
  const logout = useCallback(() => {
    adminAuthService.logout();
    setState(initialState);
  }, []);

  /**
   * 清除错误信息
   */
  const clearError = useCallback(() => {
    setState(prev => ({
      ...prev,
      error: null,
    }));
  }, []);

  /**
   * 刷新管理员信息
   */
  const refreshAdmin = useCallback(async () => {
    if (!adminAuthService.isAuthenticated()) {
      return;
    }

    setState(prev => ({
      ...prev,
      isLoading: true,
    }));

    try {
      const admin = await adminAuthService.getCurrentAdmin();
      setState(prev => ({
        ...prev,
        admin,
        isAuthenticated: true,
        isLoading: false,
      }));
    } catch (error) {
      // Token 无效，清除状态
      if (error instanceof AdminApiError && error.type === 'UNAUTHORIZED') {
        adminAuthService.logout();
        setState(initialState);
      } else {
        setState(prev => ({
          ...prev,
          isLoading: false,
          error: error instanceof Error ? error.message : '获取管理员信息失败',
        }));
      }
    }
  }, []);

  /**
   * 恢复管理员认证状态
   * 在组件挂载时执行
   */
  useEffect(() => {
    const restoreAuth = async () => {
      // 检查是否有存储的管理员 Token
      if (!adminAuthService.isAuthenticated()) {
        return;
      }

      setState(prev => ({
        ...prev,
        isLoading: true,
      }));

      try {
        // 尝试获取当前管理员信息
        const admin = await adminAuthService.getCurrentAdmin();
        setState({
          admin,
          isAuthenticated: true,
          isLoading: false,
          error: null,
        });
      } catch (error) {
        // Token 无效，清除状态
        adminAuthService.logout();
        setState(initialState);
      }
    };

    restoreAuth();
  }, []);

  const value: AdminContextValue = {
    ...state,
    login,
    logout,
    clearError,
    refreshAdmin,
  };

  return (
    <AdminContext.Provider value={value}>
      {children}
    </AdminContext.Provider>
  );
};

/**
 * 管理员钱包登录辅助函数
 * 用于在登录页面中处理完整的钱包签名流程
 */
function selectAdminWalletProvider(walletType: WalletType): InjectedEthereumProvider | null {
  if (!window.ethereum) {
    return null;
  }

  const injected = window.ethereum as MultiInjectedEthereumProvider;
  const providers = Array.isArray(injected.providers) ? injected.providers : [];
  const provider = providers.find(item =>
    walletType === 'metamask'
      ? item.isMetaMask === true
      : item.isTokenPocket === true
  );

  if (provider) {
    return provider;
  }

  const matchedCurrentProvider = walletType === 'metamask'
    ? injected.isMetaMask === true
    : injected.isTokenPocket === true;

  return matchedCurrentProvider ? injected : null;
}

export async function adminWalletLogin(
  loginFn: AdminContextValue['login'],
  walletType: WalletType = 'metamask'
): Promise<void> {
  console.info('[AdminLogin] 开始钱包登录流程', { walletType });

  if (!window.ethereum) {
    console.error('[AdminLogin] 登录失败：未检测到 window.ethereum');
    throw new Error('未检测到钱包');
  }

  const selectedProvider = selectAdminWalletProvider(walletType);
  if (!selectedProvider) {
    const walletName = walletType === 'metamask' ? 'MetaMask' : 'TokenPocket';
    console.warn('[AdminLogin] 登录失败：未找到目标钱包 Provider', { walletType });
    throw new Error(`未检测到 ${walletName}，请先安装并启用扩展`);
  }

  console.info('[AdminLogin] 已选择钱包 Provider，准备请求账户', { walletType });
  const provider = new ethers.BrowserProvider(selectedProvider);

  // 请求连接钱包
  const accounts = await provider.send('eth_requestAccounts', []) as string[];
  if (!accounts || accounts.length === 0) {
    console.error('[AdminLogin] 登录失败：未获取到账户地址', { walletType });
    throw new Error('未获取到钱包地址');
  }

  const walletAddress = accounts[0];
  console.info('[AdminLogin] 已获取钱包地址', { walletType, walletAddress });

  // 获取 nonce
  console.info('[AdminLogin] 开始获取登录 nonce', { walletType, walletAddress });
  const nonceResponse = await adminAuthService.getNonce(walletAddress);
  console.info('[AdminLogin] 获取 nonce 成功，准备发起签名', { walletType });

  // 请求用户签名
  const signer = await provider.getSigner();
  const signature = await signer.signMessage(nonceResponse.message);
  console.info('[AdminLogin] 签名成功，准备提交后端登录', {
    walletType,
    walletAddress,
  });

  // 调用登录
  await loginFn(walletAddress, signature, nonceResponse.message);
  console.info('[AdminLogin] 登录完成', { walletType, walletAddress });
}

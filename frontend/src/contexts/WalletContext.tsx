import React, { createContext, useState, useEffect, useCallback } from 'react';
import type { ReactNode } from 'react';
import type { WalletType, WalletState, WalletContextValue } from '../types/wallet';
import { walletService, WalletError } from '../services/walletService';
import { saveWalletConnection, getWalletConnection, clearWalletConnection } from '../utils/storage';
import { authService } from '../services/authService';
import { ethers } from 'ethers';

/**
 * 初始钱包状态
 */
const initialState: WalletState = {
  address: null,
  walletType: null,
  isConnected: false,
  isConnecting: false,
  error: null,
  chainId: null,
  balance: null,
};

/**
 * 创建钱包上下文
 */
export const WalletContext = createContext<WalletContextValue | undefined>(undefined);

/**
 * WalletProvider 组件属性
 */
interface WalletProviderProps {
  children: ReactNode;
}

/**
 * WalletProvider 组件
 * 提供全局钱包状态管理
 */
export const WalletProvider: React.FC<WalletProviderProps> = ({ children }) => {
  const [state, setState] = useState<WalletState>(initialState);

  /**
   * 连接钱包
   * @param walletType - 要连接的钱包类型
   */
  const connect = useCallback(async (walletType: WalletType) => {
    // 设置连接中状态
    setState(prev => ({
      ...prev,
      isConnecting: true,
      error: null,
    }));

    try {
      let address: string;

      // 根据钱包类型调用相应的连接方法
      if (walletType === 'metamask') {
        address = await walletService.connectMetamask();
      } else if (walletType === 'tokenpocket') {
        address = await walletService.connectTokenPocket();
      } else {
        throw new Error('不支持的钱包类型');
      }

      // 获取当前链 ID
      if (!window.ethereum) {
        throw new Error('未检测到钱包');
      }

      const provider = new ethers.BrowserProvider(window.ethereum);
      const network = await provider.getNetwork();
      const chainId = '0x' + network.chainId.toString(16);

      // ========== 后端 challenge 登录流程 ==========
      const nonceResponse = await authService.getLoginNonce({
        wallet_address: address,
      });
      const message = nonceResponse.message;

      // 请求用户签名
      const signer = await provider.getSigner();
      const signature = await signer.signMessage(message);

      // 从 URL 提取邀请人 ID（如果存在）
      const urlParams = new URLSearchParams(window.location.search);
      const referrerCode = urlParams.get('ref');
      console.log('referrerCode:', referrerCode);

      // 调用后端登录接口
      await authService.login({
        wallet_address: address,
        signature,
        message,
        referrer_code: referrerCode,
      });
      // ==========================================

      // 保存连接信息到本地存储
      saveWalletConnection(address, walletType);

      // 更新状态
      setState({
        address,
        walletType,
        isConnected: true,
        isConnecting: false,
        error: null,
        chainId,
        balance: null,
      });

      // 获取余额
      const balance = await provider.getBalance(address);
      const formatted = ethers.formatEther(balance);
      let symbol = 'ETH';
      
      if (chainId === '0x38' || chainId === '0x61') symbol = 'BNB';
      else if (chainId === '0x89') symbol = 'MATIC';

      setState(prev => ({
        ...prev,
        balance: {
          native: balance.toString(),
          formatted: parseFloat(formatted).toFixed(4),
          symbol,
        },
      }));
    } catch (error) {
      // 处理错误
      const errorMessage = error instanceof WalletError 
        ? error.message 
        : '连接失败，请重试';

      setState(prev => ({
        ...prev,
        isConnecting: false,
        error: errorMessage,
      }));
    }
  }, []);

  /**
   * 断开钱包连接
   */
  const disconnect = useCallback(() => {
    // 清除本地存储
    clearWalletConnection();

    // 清除后端 Token
    authService.logout();

    // 重置状态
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
   * 获取钱包余额
   */
  const refreshBalance = useCallback(async () => {
    if (!state.address || !state.chainId || !window.ethereum) return;

    try {
      const provider = new ethers.BrowserProvider(window.ethereum);
      const balance = await provider.getBalance(state.address);
      const formatted = ethers.formatEther(balance);
      
      // 获取当前链的原生代币符号
      const chainId = await provider.getNetwork().then(n => '0x' + n.chainId.toString(16));
      let symbol = 'ETH';
      
      if (chainId === '0x38' || chainId === '0x61') symbol = 'BNB';
      else if (chainId === '0x89') symbol = 'MATIC';

      setState(prev => ({
        ...prev,
        balance: {
          native: balance.toString(),
          formatted: parseFloat(formatted).toFixed(4),
          symbol,
        },
      }));
    } catch (error) {
      console.error('Failed to fetch balance:', error);
    }
  }, [state.address, state.chainId]);

  /**
   * 切换区块链网络
   */
  const switchChain = useCallback(async (chainId: string) => {
    if (!window.ethereum) {
      throw new Error('未检测到钱包');
    }
    
    try {
      await window.ethereum.request({
        method: 'wallet_switchEthereumChain',
        params: [{ chainId }],
      });
    } catch (error: any) {
      // 如果链不存在，尝试添加
      if (error.code === 4902) {
        throw new Error('该网络尚未添加到您的钱包');
      }
      throw error;
    }
  }, []);

  /**
   * 恢复钱包连接状态
   * 在组件挂载时执行
   */
  useEffect(() => {
    const restoreConnection = async () => {
      // 从本地存储获取连接信息
      const stored = getWalletConnection();

      if (!stored) {
        return;
      }

      // 检查对应钱包是否仍然安装
      const isInstalled = stored.walletType === 'metamask'
        ? walletService.isMetamaskInstalled()
        : walletService.isTokenPocketInstalled();

      if (!isInstalled) {
        clearWalletConnection();
        return;
      }

      // 尝试获取当前账户
      const currentAccount = await walletService.getCurrentAccount();

      if (currentAccount && currentAccount.toLowerCase() === stored.address.toLowerCase()) {
        // 获取链信息和余额
        if (!window.ethereum) {
          clearWalletConnection();
          return;
        }

        const provider = new ethers.BrowserProvider(window.ethereum);
        const network = await provider.getNetwork();
        const chainId = '0x' + network.chainId.toString(16);
        const balance = await provider.getBalance(currentAccount);
        const formatted = ethers.formatEther(balance);
        
        let symbol = 'ETH';
        if (chainId === '0x38' || chainId === '0x61') symbol = 'BNB';
        else if (chainId === '0x89') symbol = 'MATIC';

        // 恢复连接状态
        setState({
          address: currentAccount,
          walletType: stored.walletType,
          isConnected: true,
          isConnecting: false,
          error: null,
          chainId,
          balance: {
            native: balance.toString(),
            formatted: parseFloat(formatted).toFixed(4),
            symbol,
          },
        });
      } else {
        // 账户不匹配，清除存储
        clearWalletConnection();
      }
    };

    restoreConnection();
  }, []);

  /**
   * 监听账户变化
   */
  useEffect(() => {
    const handleAccountsChanged = (accounts: string[]) => {
      if (accounts.length === 0) {
        // 用户断开了所有账户
        disconnect();
      } else if (state.isConnected && accounts[0].toLowerCase() !== state.address?.toLowerCase()) {
        // 账户切换了
        setState(prev => ({
          ...prev,
          address: accounts[0],
        }));
        
        // 更新本地存储
        if (state.walletType) {
          saveWalletConnection(accounts[0], state.walletType);
        }
      }
    };

    walletService.onAccountsChanged(handleAccountsChanged);

    return () => {
      walletService.removeAccountsChangedListener(handleAccountsChanged);
    };
  }, [state.isConnected, state.address, state.walletType, disconnect]);

  /**
   * 监听链变化
   */
  useEffect(() => {
    const handleChainChanged = async (chainId: string) => {
      // 更新链 ID
      setState(prev => ({
        ...prev,
        chainId,
      }));
      
      // 刷新余额
      if (state.address) {
        await refreshBalance();
      }
    };

    walletService.onChainChanged(handleChainChanged);

    return () => {
      walletService.removeChainChangedListener(handleChainChanged);
    };
  }, [state.address, refreshBalance]);

  const value: WalletContextValue = {
    ...state,
    connect,
    disconnect,
    clearError,
    switchChain,
    refreshBalance,
  };

  return (
    <WalletContext.Provider value={value}>
      {children}
    </WalletContext.Provider>
  );
};

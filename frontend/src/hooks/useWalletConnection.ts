import { useContext } from 'react';
import { WalletContext } from '../contexts/WalletContext';
import type { WalletType } from '../types/wallet';

/**
 * useWalletConnection Hook 返回值接口
 */
export interface UseWalletConnectionReturn {
  connect: (walletType: WalletType) => Promise<void>;
  disconnect: () => void;
  isConnecting: boolean;
  error: string | null;
  clearError: () => void;
}

/**
 * useWalletConnection Hook
 * 提供钱包连接相关的功能
 * 
 * @returns {UseWalletConnectionReturn} 钱包连接方法和状态
 * @throws {Error} 如果在 WalletProvider 外部使用会抛出错误
 */
export function useWalletConnection(): UseWalletConnectionReturn {
  const context = useContext(WalletContext);

  if (!context) {
    throw new Error('useWalletConnection 必须在 WalletProvider 内部使用');
  }

  return {
    connect: context.connect,
    disconnect: context.disconnect,
    isConnecting: context.isConnecting,
    error: context.error,
    clearError: context.clearError,
  };
}

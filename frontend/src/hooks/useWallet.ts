import { useContext } from 'react';
import { WalletContext } from '../contexts/WalletContext';
import type { WalletContextValue } from '../types/wallet';

/**
 * useWallet Hook
 * 提供访问 WalletContext 的便捷方式
 * 
 * @returns {WalletContextValue} 完整的钱包上下文值
 * @throws {Error} 如果在 WalletProvider 外部使用会抛出错误
 */
export function useWallet(): WalletContextValue {
  const context = useContext(WalletContext);

  if (!context) {
    throw new Error('useWallet 必须在 WalletProvider 内部使用');
  }

  return context;
}

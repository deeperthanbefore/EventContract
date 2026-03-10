/**
 * 本地存储工具
 * 用于保存和恢复钱包连接状态
 */

import type { WalletType } from '../types/wallet';

const STORAGE_KEY = 'instantContract_wallet_connection';
const CONNECTION_EXPIRY = 24 * 60 * 60 * 1000; // 24小时

export interface StoredWalletData {
  address: string;
  walletType: WalletType;
  timestamp: number;
}

/**
 * 保存钱包连接信息到本地存储
 * @param address - 钱包地址
 * @param walletType - 钱包类型
 */
export function saveWalletConnection(
  address: string,
  walletType: WalletType
): void {
  const data: StoredWalletData = {
    address,
    walletType,
    timestamp: Date.now(),
  };
  
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  } catch (error) {
    console.error('Failed to save wallet connection:', error);
  }
}

/**
 * 从本地存储获取钱包连接信息
 * @returns 存储的钱包数据，如果不存在或已过期则返回 null
 */
export function getWalletConnection(): StoredWalletData | null {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    
    if (!stored) {
      return null;
    }
    
    const data: StoredWalletData = JSON.parse(stored);
    
    // 检查连接是否过期（24小时）
    const isExpired = Date.now() - data.timestamp > CONNECTION_EXPIRY;
    
    if (isExpired) {
      clearWalletConnection();
      return null;
    }
    
    return data;
  } catch (error) {
    console.error('Failed to get wallet connection:', error);
    clearWalletConnection();
    return null;
  }
}

/**
 * 清除本地存储中的钱包连接信息
 */
export function clearWalletConnection(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch (error) {
    console.error('Failed to clear wallet connection:', error);
  }
}

import type { WalletType, WalletErrorType } from '../types/wallet';

/**
 * 钱包配置信息
 */
export const WALLET_CONFIG: Record<WalletType, {
  name: string;
  icon: string;
  downloadUrl: string;
}> = {
  'metamask': {
    name: 'MetaMask',
    icon: '/assets/images/metamask-logo.svg',
    downloadUrl: 'https://metamask.io/download/'
  },
  'tokenpocket': {
    name: 'TokenPocket',
    icon: '/assets/images/tokenpocket-logo.svg',
    downloadUrl: 'https://www.tokenpocket.pro/en/download/app'
  }
};

/**
 * 错误消息映射
 */
export const ERROR_MESSAGES: Record<WalletErrorType, string> = {
  'USER_REJECTED': '连接已取消',
  'TIMEOUT': '连接超时，请重试',
  'NETWORK_ERROR': '网络错误，请检查连接',
  'NOT_INSTALLED': '未检测到钱包，请先安装',
  'UNKNOWN': '连接失败，请重试'
};

/**
 * 连接超时时间（毫秒）
 */
export const CONNECTION_TIMEOUT = 30000; // 30秒

/**
 * 连接过期时间（毫秒）
 */
export const CONNECTION_EXPIRY = 86400000; // 24小时

/**
 * 本地存储键名
 */
export const STORAGE_KEY = 'instantContract_wallet_connection';

/**
 * 错误提示自动隐藏时间（毫秒）
 */
export const ERROR_AUTO_HIDE_DELAY = 5000; // 5秒

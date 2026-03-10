/**
 * 钱包类型
 */
export type WalletType = 'metamask' | 'tokenpocket';

/**
 * 钱包错误类型
 */
export type WalletErrorType = 
  | 'USER_REJECTED'
  | 'TIMEOUT'
  | 'NETWORK_ERROR'
  | 'NOT_INSTALLED'
  | 'UNKNOWN';

/**
 * 支持的区块链网络
 */
export interface ChainInfo {
  chainId: string;
  chainName: string;
  nativeCurrency: {
    name: string;
    symbol: string;
    decimals: number;
  };
  rpcUrls: string[];
  blockExplorerUrls: string[];
  iconUrl?: string;
}

/**
 * 钱包余额信息
 */
export interface WalletBalance {
  native: string; // 原生代币余额（如 ETH）
  formatted: string; // 格式化后的余额
  symbol: string; // 代币符号
}

/**
 * 交易记录
 */
export interface Transaction {
  hash: string;
  from: string;
  to: string;
  value: string;
  timestamp: number;
  status: 'pending' | 'success' | 'failed';
  gasUsed?: string;
  blockNumber?: number;
}

/**
 * 钱包状态接口
 */
export interface WalletState {
  address: string | null;
  walletType: WalletType | null;
  isConnected: boolean;
  isConnecting: boolean;
  error: string | null;
  chainId: string | null;
  balance: WalletBalance | null;
}

/**
 * 钱包连接信息接口
 */
export interface WalletConnection {
  address: string;
  walletType: WalletType;
  connectedAt: number;
}

/**
 * 钱包错误接口
 */
export interface WalletError {
  type: WalletErrorType;
  message: string;
}

/**
 * 钱包上下文值接口
 */
export interface WalletContextValue extends WalletState {
  connect: (walletType: WalletType) => Promise<void>;
  disconnect: () => void;
  clearError: () => void;
  switchChain: (chainId: string) => Promise<void>;
  refreshBalance: () => Promise<void>;
}

/**
 * 本地存储的钱包数据接口
 */
export interface StoredWalletData {
  address: string;
  walletType: WalletType;
  timestamp: number;
}

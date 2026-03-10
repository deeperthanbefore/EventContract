// 扩展 Window 接口以包含 ethereum 对象
declare global {
  interface Window {
    ethereum?: {
      isMetaMask?: boolean;
      isTokenPocket?: boolean;
      request: (args: { method: string; params?: any[] }) => Promise<any>;
      on: (event: string, callback: (...args: any[]) => void) => void;
      removeListener: (event: string, callback: (...args: any[]) => void) => void;
    };
  }
}

// 错误类型定义
export type WalletErrorType = 
  | 'USER_REJECTED'
  | 'TIMEOUT'
  | 'NETWORK_ERROR'
  | 'NOT_INSTALLED'
  | 'UNKNOWN';

export class WalletError extends Error {
  type: WalletErrorType;
  
  constructor(type: WalletErrorType, message: string) {
    super(message);
    this.type = type;
    this.name = 'WalletError';
  }
}

// 连接超时时间（30秒）
const CONNECTION_TIMEOUT = 30000;

/**
 * 钱包服务类
 * 封装所有与 Web3 钱包交互的逻辑
 */
class WalletService {
  /**
   * 检测 Metamask 是否已安装
   * @returns {boolean} 如果检测到 Metamask 返回 true，否则返回 false
   */
  isMetamaskInstalled(): boolean {
    return typeof window.ethereum !== 'undefined' && 
           window.ethereum.isMetaMask === true;
  }

  /**
   * 检测 TokenPocket 是否已安装
   * @returns {boolean} 如果检测到 TokenPocket 返回 true，否则返回 false
   */
  isTokenPocketInstalled(): boolean {
    return typeof window.ethereum !== 'undefined' && 
           window.ethereum.isTokenPocket === true;
  }

  /**
   * 连接 Metamask 钱包
   * @returns {Promise<string>} 返回用户的钱包地址
   * @throws {WalletError} 连接失败时抛出错误
   */
  async connectMetamask(): Promise<string> {
    // 检查是否安装 Metamask
    if (!this.isMetamaskInstalled()) {
      throw new WalletError('NOT_INSTALLED', '未检测到 Metamask，请先安装');
    }

    try {
      // 创建超时 Promise
      const timeoutPromise = new Promise<never>((_, reject) => {
        setTimeout(() => {
          reject(new WalletError('TIMEOUT', '连接超时，请重试'));
        }, CONNECTION_TIMEOUT);
      });

      // 请求连接钱包
      const connectPromise = window.ethereum!.request({
        method: 'eth_requestAccounts'
      });

      // 使用 Promise.race 实现超时控制
      const accounts = await Promise.race([connectPromise, timeoutPromise]) as string[];

      if (!accounts || accounts.length === 0) {
        throw new WalletError('UNKNOWN', '未能获取账户信息');
      }

      return accounts[0];
    } catch (error: any) {
      // 处理用户拒绝连接
      if (error.code === 4001 || error.message?.includes('User rejected')) {
        throw new WalletError('USER_REJECTED', '连接已取消');
      }

      // 处理超时错误
      if (error instanceof WalletError && error.type === 'TIMEOUT') {
        throw error;
      }

      // 处理网络错误
      if (error.message?.includes('network') || error.message?.includes('Network')) {
        throw new WalletError('NETWORK_ERROR', '网络错误，请检查连接');
      }

      // 其他未知错误
      throw new WalletError('UNKNOWN', error.message || '连接失败，请重试');
    }
  }

  /**
   * 连接 TokenPocket 钱包
   * @returns {Promise<string>} 返回用户的钱包地址
   * @throws {WalletError} 连接失败时抛出错误
   */
  async connectTokenPocket(): Promise<string> {
    // 检查是否安装 TokenPocket
    if (!this.isTokenPocketInstalled()) {
      throw new WalletError('NOT_INSTALLED', '未检测到 TokenPocket，请先安装');
    }

    try {
      // 创建超时 Promise
      const timeoutPromise = new Promise<never>((_, reject) => {
        setTimeout(() => {
          reject(new WalletError('TIMEOUT', '连接超时，请重试'));
        }, CONNECTION_TIMEOUT);
      });

      // 请求连接钱包
      const connectPromise = window.ethereum!.request({
        method: 'eth_requestAccounts'
      });

      // 使用 Promise.race 实现超时控制
      const accounts = await Promise.race([connectPromise, timeoutPromise]) as string[];

      if (!accounts || accounts.length === 0) {
        throw new WalletError('UNKNOWN', '未能获取账户信息');
      }

      return accounts[0];
    } catch (error: any) {
      // 处理用户拒绝连接
      if (error.code === 4001 || error.message?.includes('User rejected')) {
        throw new WalletError('USER_REJECTED', '连接已取消');
      }

      // 处理超时错误
      if (error instanceof WalletError && error.type === 'TIMEOUT') {
        throw error;
      }

      // 处理网络错误
      if (error.message?.includes('network') || error.message?.includes('Network')) {
        throw new WalletError('NETWORK_ERROR', '网络错误，请检查连接');
      }

      // 其他未知错误
      throw new WalletError('UNKNOWN', error.message || '连接失败，请重试');
    }
  }

  /**
   * 获取当前连接的账户
   * @returns {Promise<string | null>} 返回当前账户地址，如果没有连接则返回 null
   */
  async getCurrentAccount(): Promise<string | null> {
    if (!window.ethereum) {
      return null;
    }

    try {
      const accounts = await window.ethereum.request({
        method: 'eth_accounts'
      }) as string[];

      return accounts && accounts.length > 0 ? accounts[0] : null;
    } catch (error) {
      console.error('获取当前账户失败:', error);
      return null;
    }
  }

  /**
   * 监听账户变化
   * @param {Function} callback 账户变化时的回调函数
   */
  onAccountsChanged(callback: (accounts: string[]) => void): void {
    if (!window.ethereum) {
      return;
    }

    window.ethereum.on('accountsChanged', callback);
  }

  /**
   * 监听链变化
   * @param {Function} callback 链变化时的回调函数
   */
  onChainChanged(callback: (chainId: string) => void): void {
    if (!window.ethereum) {
      return;
    }

    window.ethereum.on('chainChanged', callback);
  }

  /**
   * 移除账户变化监听器
   * @param {Function} callback 要移除的回调函数
   */
  removeAccountsChangedListener(callback: (accounts: string[]) => void): void {
    if (!window.ethereum) {
      return;
    }

    window.ethereum.removeListener('accountsChanged', callback);
  }

  /**
   * 移除链变化监听器
   * @param {Function} callback 要移除的回调函数
   */
  removeChainChangedListener(callback: (chainId: string) => void): void {
    if (!window.ethereum) {
      return;
    }

    window.ethereum.removeListener('chainChanged', callback);
  }
}

// 导出单例实例
export const walletService = new WalletService();

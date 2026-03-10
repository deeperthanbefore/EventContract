import type { ChainInfo } from '../types/wallet';

/**
 * 支持的区块链网络配置
 */
export const SUPPORTED_CHAINS: Record<string, ChainInfo> = {
  '0x1': {
    chainId: '0x1',
    chainName: 'Ethereum Mainnet',
    nativeCurrency: {
      name: 'Ether',
      symbol: 'ETH',
      decimals: 18,
    },
    rpcUrls: ['https://mainnet.infura.io/v3/'],
    blockExplorerUrls: ['https://etherscan.io'],
    iconUrl: 'https://s2.coinmarketcap.com/static/img/coins/64x64/1027.png',
  },
  '0x38': {
    chainId: '0x38',
    chainName: 'BNB Smart Chain',
    nativeCurrency: {
      name: 'BNB',
      symbol: 'BNB',
      decimals: 18,
    },
    rpcUrls: ['https://bsc-dataseed.binance.org/'],
    blockExplorerUrls: ['https://bscscan.com'],
    iconUrl: 'https://s2.coinmarketcap.com/static/img/coins/64x64/1839.png',
  },
  '0x61': {
    chainId: '0x61',
    chainName: 'BNB Smart Chain Testnet',
    nativeCurrency: {
      name: 'BNB',
      symbol: 'tBNB',
      decimals: 18,
    },
    rpcUrls: ['https://data-seed-prebsc-1-s1.binance.org:8545/'],
    blockExplorerUrls: ['https://testnet.bscscan.com'],
    iconUrl: 'https://s2.coinmarketcap.com/static/img/coins/64x64/1839.png',
  },
  '0x89': {
    chainId: '0x89',
    chainName: 'Polygon Mainnet',
    nativeCurrency: {
      name: 'MATIC',
      symbol: 'MATIC',
      decimals: 18,
    },
    rpcUrls: ['https://polygon-rpc.com/'],
    blockExplorerUrls: ['https://polygonscan.com'],
    iconUrl: 'https://s2.coinmarketcap.com/static/img/coins/64x64/3890.png',
  },
  '0xa4b1': {
    chainId: '0xa4b1',
    chainName: 'Arbitrum One',
    nativeCurrency: {
      name: 'Ether',
      symbol: 'ETH',
      decimals: 18,
    },
    rpcUrls: ['https://arb1.arbitrum.io/rpc'],
    blockExplorerUrls: ['https://arbiscan.io'],
    iconUrl: 'https://s2.coinmarketcap.com/static/img/coins/64x64/11841.png',
  },
  '0xaa36a7': {
    chainId: '0xaa36a7',
    chainName: 'Sepolia Testnet',
    nativeCurrency: {
      name: 'Sepolia Ether',
      symbol: 'ETH',
      decimals: 18,
    },
    rpcUrls: ['https://sepolia.infura.io/v3/'],
    blockExplorerUrls: ['https://sepolia.etherscan.io'],
    iconUrl: 'https://s2.coinmarketcap.com/static/img/coins/64x64/1027.png',
  },
};

/**
 * 默认链 ID
 */
export const DEFAULT_CHAIN_ID = '0x1';

/**
 * 获取链信息
 */
export function getChainInfo(chainId: string): ChainInfo | undefined {
  return SUPPORTED_CHAINS[chainId];
}

/**
 * 获取链名称
 */
export function getChainName(chainId: string): string {
  return SUPPORTED_CHAINS[chainId]?.chainName || 'Unknown Network';
}

/**
 * 检查是否为支持的链
 */
export function isSupportedChain(chainId: string): boolean {
  return chainId in SUPPORTED_CHAINS;
}

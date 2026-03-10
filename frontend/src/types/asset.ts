/**
 * 资产相关类型定义
 */

/**
 * 单个资产接口，匹配后端 AssetResponse
 */
export interface Asset {
  chain_id: number;
  token_symbol: string;
  token_address: string | null;
  balance: string;
  frozen_balance: string;
  available_balance: string;
  balance_usdt: string;
  icon: string;
  current_price: number;
  price_change_24h: number;
}

/**
 * 用户资产列表接口，匹配后端 UserAssetsResponse
 */
export interface UserAssets {
  total_balance_usdt: string;
  assets: Asset[];
}

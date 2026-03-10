/**
 * 持仓相关类型定义
 */

/**
 * 交易方向
 */
export type PositionDirection = 'LONG' | 'SHORT';

/**
 * 持仓状态
 */
export type PositionStatus = 'ACTIVE' | 'PENDING_SETTLEMENT' | 'SETTLED';

/**
 * 时间周期
 */
export type TimeFrame = '1m' | '15m' | '1h' | '4h' | '1d' | '1w';

/**
 * 结算触发方式
 */
export type SettlementTrigger = 'CELERY_TASK' | 'SCAN_TASK';

/**
 * 持仓接口
 */
export interface Position {
  id: number;
  symbol: string;
  direction: PositionDirection;
  open_price: string;
  close_price: string | null;
  amount: string;
  token_symbol: string;
  timeframe: TimeFrame;
  status: PositionStatus;
  created_at: string;  // ISO 8601 UTC
  settlement_time: string;  // ISO 8601 UTC
  settled_at: string | null;  // ISO 8601 UTC
  profit_loss: string | null;
  settlement_trigger: SettlementTrigger | null;
}

/**
 * 创建持仓请求参数
 */
export interface CreatePositionRequest {
  symbol: string;
  direction: PositionDirection;
  amount: string;
  token_symbol: string;
  timeframe: TimeFrame;
}

/**
 * 创建持仓响应
 */
export interface CreatePositionResponse {
  id: number;
  symbol: string;
  direction: PositionDirection;
  open_price: string;
  amount: string;
  token_symbol: string;
  timeframe: TimeFrame;
  status: PositionStatus;
  created_at: string;
  settlement_time: string;
}

/**
 * 持仓列表查询参数
 */
export interface GetPositionsParams {
  status?: PositionStatus;
}



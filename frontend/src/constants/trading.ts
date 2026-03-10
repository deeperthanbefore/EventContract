/**
 * 交易相关常量配置
 */

/**
 * 支持的 K 线时间间隔
 */
export const VALID_INTERVALS = ['1m', '15m', '1h', '4h', '1d', '1w'] as const;

/**
 * K 线时间间隔类型
 */
export type KlineInterval = typeof VALID_INTERVALS[number];

/**
 * 时间间隔显示名称映射
 */
export const INTERVAL_DISPLAY_NAMES: Record<string, string> = {
  '1m': '1分钟',
  '15m': '15分钟',
  '1h': '1小时',
  '4h': '4小时',
  '1d': '1天',
  '1w': '1周',
};

/**
 * 图表颜色配置
 */
export const CHART_COLORS = {
  // 蜡烛图颜色
  upColor: '#10b981',      // 上涨绿色
  downColor: '#ef4444',    // 下跌红色
  
  // 移动平均线颜色
  ma5Color: '#a855f7',     // MA5 紫色
  ma10Color: '#eab308',    // MA10 黄色
  ma20Color: '#06b6d4',    // MA20 青色
  
  // 成交量颜色
  volumeUpColor: '#10b98180',   // 上涨成交量（半透明）
  volumeDownColor: '#ef444480', // 下跌成交量（半透明）
  
  // 背景和网格颜色
  backgroundColor: '#0f172a',
  textColor: '#94a3b8',
  gridColor: '#1e293b',
  borderColor: '#1e293b',
  crosshairColor: '#475569',
} as const;

/**
 * WebSocket 重连配置
 */
export const WEBSOCKET_CONFIG = {
  maxReconnectAttempts: 5,  // 最大重连次数
  baseDelay: 1000,          // 基础延迟（毫秒）
  throttleInterval: 100,    // 节流间隔（毫秒）
} as const;

/**
 * API 请求配置
 */
export const API_CONFIG = {
  timeout: 10000,           // 请求超时时间（毫秒）
  top20MarketsLimit: 20,    // 热门市场数量
} as const;

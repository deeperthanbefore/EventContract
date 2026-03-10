/**
 * 数据验证工具
 * 验证 API 返回数据的完整性和有效性
 */

import { handleValidationError } from './errorHandler';

/**
 * 验证对象是否存在且不为 null
 */
export function validateExists<T>(
  value: T | null | undefined,
  fieldName: string
): T {
  if (value === null || value === undefined) {
    handleValidationError(fieldName, '数据为空');
  }
  return value;
}

/**
 * 验证数组数据
 */
export function validateArray<T>(
  value: unknown,
  fieldName: string,
  minLength = 0
): T[] {
  if (!Array.isArray(value)) {
    handleValidationError(fieldName, '数据不是数组格式');
  }
  
  if (value.length < minLength) {
    handleValidationError(
      fieldName,
      `数组长度不足，期望至少 ${minLength} 个元素，实际 ${value.length} 个`
    );
  }
  
  return value as T[];
}

/**
 * 验证字符串
 */
export function validateString(
  value: unknown,
  fieldName: string,
  allowEmpty = false
): string {
  if (typeof value !== 'string') {
    handleValidationError(fieldName, '数据不是字符串类型');
  }
  
  if (!allowEmpty && value.trim() === '') {
    handleValidationError(fieldName, '字符串为空');
  }
  
  return value;
}

/**
 * 验证数字
 */
export function validateNumber(
  value: unknown,
  fieldName: string,
  options?: {
    min?: number;
    max?: number;
    allowNaN?: boolean;
  }
): number {
  const num = typeof value === 'string' ? parseFloat(value) : value;
  
  if (typeof num !== 'number') {
    handleValidationError(fieldName, '数据不是数字类型');
  }
  
  if (!options?.allowNaN && isNaN(num)) {
    handleValidationError(fieldName, '数字值为 NaN');
  }
  
  if (options?.min !== undefined && num < options.min) {
    handleValidationError(fieldName, `数字值 ${num} 小于最小值 ${options.min}`);
  }
  
  if (options?.max !== undefined && num > options.max) {
    handleValidationError(fieldName, `数字值 ${num} 大于最大值 ${options.max}`);
  }
  
  return num;
}

/**
 * 安全地解析数字，失败时返回默认值
 */
export function safeParseNumber(
  value: unknown,
  defaultValue = 0
): number {
  if (typeof value === 'number') {
    return isNaN(value) ? defaultValue : value;
  }
  
  if (typeof value === 'string') {
    const parsed = parseFloat(value);
    return isNaN(parsed) ? defaultValue : parsed;
  }
  
  return defaultValue;
}

/**
 * 安全地解析整数，失败时返回默认值
 */
export function safeParseInt(
  value: unknown,
  defaultValue = 0
): number {
  if (typeof value === 'number') {
    return isNaN(value) ? defaultValue : Math.floor(value);
  }
  
  if (typeof value === 'string') {
    const parsed = parseInt(value, 10);
    return isNaN(parsed) ? defaultValue : parsed;
  }
  
  return defaultValue;
}

/**
 * 验证对象包含必需的字段
 */
export function validateRequiredFields<T extends Record<string, any>>(
  obj: T,
  requiredFields: (keyof T)[],
  objectName = '对象'
): T {
  for (const field of requiredFields) {
    if (!(field in obj) || obj[field] === null || obj[field] === undefined) {
      handleValidationError(
        `${objectName}.${String(field)}`,
        '必需字段缺失或为空'
      );
    }
  }
  return obj;
}

/**
 * 验证币安 Ticker24h 数据
 */
export interface Ticker24hRaw {
  symbol?: string;
  lastPrice?: string;
  priceChangePercent?: string;
  highPrice?: string;
  lowPrice?: string;
  volume?: string;
  quoteVolume?: string;
}

export function validateTicker24h(data: unknown): Ticker24hRaw {
  if (typeof data !== 'object' || data === null) {
    handleValidationError('Ticker24h', '数据不是对象类型');
  }
  
  const ticker = data as Ticker24hRaw;
  
  validateRequiredFields(ticker, [
    'symbol',
    'lastPrice',
    'priceChangePercent',
    'quoteVolume',
  ], 'Ticker24h');
  
  return ticker;
}

/**
 * 验证币安 K 线数据数组
 */
export function validateKlineArray(data: unknown): any[] {
  if (!Array.isArray(data)) {
    handleValidationError('Kline', '数据不是数组格式');
  }
  
  if (data.length < 6) {
    handleValidationError(
      'Kline',
      `K线数据项不完整，期望至少 6 个元素，实际 ${data.length} 个`
    );
  }
  
  return data;
}

/**
 * 验证 WebSocket Ticker 消息
 */
export interface TickerMessageRaw {
  e?: string;
  s?: string;
  c?: string;
  P?: string;
  h?: string;
  l?: string;
  v?: string;
  q?: string;
}

export function validateTickerMessage(data: unknown): TickerMessageRaw {
  if (typeof data !== 'object' || data === null) {
    console.warn('Ticker 消息格式错误:', data);
    return {};
  }
  
  const msg = data as TickerMessageRaw;
  
  if (msg.e !== '24hrTicker') {
    console.warn('Ticker 消息类型不匹配:', msg.e);
    return {};
  }
  
  if (!msg.s || !msg.c) {
    console.warn('Ticker 消息缺少必需字段:', msg);
    return {};
  }
  
  return msg;
}

/**
 * 验证 WebSocket Kline 消息
 */
export interface KlineMessageRaw {
  e?: string;
  s?: string;
  k?: {
    t?: number;
    o?: string;
    h?: string;
    l?: string;
    c?: string;
    v?: string;
    x?: boolean;
  };
}

export function validateKlineMessage(data: unknown): KlineMessageRaw {
  if (typeof data !== 'object' || data === null) {
    console.warn('Kline 消息格式错误:', data);
    return {};
  }
  
  const msg = data as KlineMessageRaw;
  
  if (msg.e !== 'kline') {
    console.warn('Kline 消息类型不匹配:', msg.e);
    return {};
  }
  
  if (!msg.k || typeof msg.k !== 'object') {
    console.warn('Kline 消息缺少 k 字段:', msg);
    return {};
  }
  
  const k = msg.k;
  if (!k.t || !k.o || !k.h || !k.l || !k.c) {
    console.warn('Kline 数据不完整:', k);
    return {};
  }
  
  return msg;
}

/**
 * 记录数据验证警告到控制台
 */
export function logValidationWarning(
  fieldName: string,
  value: unknown,
  reason: string
): void {
  console.warn(`[数据验证警告] ${fieldName}:`, {
    reason,
    value,
    timestamp: new Date().toISOString(),
  });
}

/**
 * 记录数据验证错误到控制台
 */
export function logValidationError(
  fieldName: string,
  value: unknown,
  reason: string
): void {
  console.error(`[数据验证错误] ${fieldName}:`, {
    reason,
    value,
    timestamp: new Date().toISOString(),
  });
}

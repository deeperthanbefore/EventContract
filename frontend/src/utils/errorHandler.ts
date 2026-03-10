/**
 * 统一错误处理工具
 * 提供友好的错误提示和日志记录
 */

/**
 * 币安 API 错误类型
 */
export const BinanceErrorType = {
  RATE_LIMIT: 'RATE_LIMIT',           // 429 限流错误
  SERVER_ERROR: 'SERVER_ERROR',       // 5xx 服务器错误
  NETWORK_ERROR: 'NETWORK_ERROR',     // 网络连接错误
  TIMEOUT_ERROR: 'TIMEOUT_ERROR',     // 请求超时
  PARSE_ERROR: 'PARSE_ERROR',         // 数据解析错误
  VALIDATION_ERROR: 'VALIDATION_ERROR', // 数据验证错误
  WEBSOCKET_ERROR: 'WEBSOCKET_ERROR', // WebSocket 错误
  UNKNOWN_ERROR: 'UNKNOWN_ERROR',     // 未知错误
} as const;

export type BinanceErrorType = typeof BinanceErrorType[keyof typeof BinanceErrorType];

/**
 * 错误信息映射
 */
const ERROR_MESSAGES: Record<BinanceErrorType, string> = {
  [BinanceErrorType.RATE_LIMIT]: '请求过于频繁，请稍后再试',
  [BinanceErrorType.SERVER_ERROR]: '服务暂时不可用，请稍后再试',
  [BinanceErrorType.NETWORK_ERROR]: '网络连接失败，请检查网络设置',
  [BinanceErrorType.TIMEOUT_ERROR]: '请求超时，请检查网络连接',
  [BinanceErrorType.PARSE_ERROR]: '数据格式错误，请稍后再试',
  [BinanceErrorType.VALIDATION_ERROR]: '数据验证失败',
  [BinanceErrorType.WEBSOCKET_ERROR]: 'WebSocket 连接错误',
  [BinanceErrorType.UNKNOWN_ERROR]: '发生未知错误，请稍后再试',
};

/**
 * 自定义错误类
 */
export class BinanceError extends Error {
  type: BinanceErrorType;
  statusCode?: number;
  originalError?: unknown;
  timestamp: number;

  constructor(
    type: BinanceErrorType,
    message?: string,
    statusCode?: number,
    originalError?: unknown
  ) {
    super(message || ERROR_MESSAGES[type]);
    this.name = 'BinanceError';
    this.type = type;
    this.statusCode = statusCode;
    this.originalError = originalError;
    this.timestamp = Date.now();
  }

  /**
   * 获取用户友好的错误消息
   */
  getUserMessage(): string {
    return this.message;
  }

  /**
   * 记录错误到控制台
   */
  logError(): void {
    console.error(`[BinanceError] ${this.type}:`, {
      message: this.message,
      statusCode: this.statusCode,
      timestamp: new Date(this.timestamp).toISOString(),
      originalError: this.originalError,
    });
  }
}

/**
 * 处理 HTTP 响应错误
 */
export function handleHTTPError(response: Response, context: string): never {
  const statusCode = response.status;
  let errorType: BinanceErrorType;
  let message: string;

  if (statusCode === 429) {
    errorType = BinanceErrorType.RATE_LIMIT;
    message = ERROR_MESSAGES[BinanceErrorType.RATE_LIMIT];
  } else if (statusCode >= 500) {
    errorType = BinanceErrorType.SERVER_ERROR;
    message = ERROR_MESSAGES[BinanceErrorType.SERVER_ERROR];
  } else {
    errorType = BinanceErrorType.UNKNOWN_ERROR;
    message = `${context}失败: HTTP ${statusCode}`;
  }

  const error = new BinanceError(errorType, message, statusCode, response);
  error.logError();
  throw error;
}

/**
 * 处理网络错误
 */
export function handleNetworkError(error: unknown, context: string): never {
  let errorType: BinanceErrorType;
  let message: string;

  if (error instanceof Error) {
    if (error.name === 'AbortError') {
      errorType = BinanceErrorType.TIMEOUT_ERROR;
      message = ERROR_MESSAGES[BinanceErrorType.TIMEOUT_ERROR];
    } else if (error.message.includes('fetch') || error.message.includes('network')) {
      errorType = BinanceErrorType.NETWORK_ERROR;
      message = ERROR_MESSAGES[BinanceErrorType.NETWORK_ERROR];
    } else {
      errorType = BinanceErrorType.UNKNOWN_ERROR;
      message = `${context}失败: ${error.message}`;
    }
  } else {
    errorType = BinanceErrorType.UNKNOWN_ERROR;
    message = `${context}失败: 未知错误`;
  }

  const binanceError = new BinanceError(errorType, message, undefined, error);
  binanceError.logError();
  throw binanceError;
}

/**
 * 处理数据解析错误
 */
export function handleParseError(error: unknown, context: string): never {
  const message = `${context}: 数据解析失败`;
  const binanceError = new BinanceError(
    BinanceErrorType.PARSE_ERROR,
    message,
    undefined,
    error
  );
  binanceError.logError();
  throw binanceError;
}

/**
 * 处理数据验证错误
 */
export function handleValidationError(fieldName: string, reason?: string): never {
  const message = reason 
    ? `数据验证失败: ${fieldName} - ${reason}`
    : `数据验证失败: ${fieldName} 为空或无效`;
  
  const error = new BinanceError(
    BinanceErrorType.VALIDATION_ERROR,
    message
  );
  error.logError();
  throw error;
}

/**
 * 处理 WebSocket 错误
 */
export function handleWebSocketError(error: unknown, context: string): BinanceError {
  const message = error instanceof Error 
    ? `${context}: ${error.message}`
    : `${context}: WebSocket 连接错误`;
  
  const binanceError = new BinanceError(
    BinanceErrorType.WEBSOCKET_ERROR,
    message,
    undefined,
    error
  );
  binanceError.logError();
  return binanceError;
}

/**
 * 安全地执行异步操作，捕获并处理错误
 */
export async function safeAsync<T>(
  operation: () => Promise<T>,
  context: string
): Promise<T | undefined> {
  try {
    return await operation();
  } catch (error) {
    if (error instanceof BinanceError) {
      // 已经是 BinanceError，直接重新抛出
      throw error;
    }
    
    // 转换为 BinanceError
    handleNetworkError(error, context);
  }
}

/**
 * 判断错误是否可以重试
 */
export function isRetryableError(error: unknown): boolean {
  if (!(error instanceof BinanceError)) {
    return false;
  }

  const retryableTypes = [
    BinanceErrorType.NETWORK_ERROR,
    BinanceErrorType.TIMEOUT_ERROR,
    BinanceErrorType.SERVER_ERROR,
  ];
  
  return retryableTypes.includes(error.type as any);
}

/**
 * 获取重试延迟时间（指数退避）
 */
export function getRetryDelay(attemptNumber: number, baseDelay = 1000): number {
  return Math.min(baseDelay * Math.pow(2, attemptNumber), 16000);
}

/**
 * 格式化错误消息用于显示
 */
export function formatErrorForDisplay(error: unknown): string {
  if (error instanceof BinanceError) {
    return error.getUserMessage();
  }
  
  if (error instanceof Error) {
    return error.message;
  }
  
  return '发生未知错误，请稍后再试';
}

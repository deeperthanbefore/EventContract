/**
 * 市场数据服务
 * 
 * 提供市场价格 SSE 流和 K 线数据获取功能
 * 所有市场数据统一由后端提供，使用平台市场符号（如 BTC/AMA）
 * 
 * 需求：19.1-19.6, 20.1-20.5
 */

import { apiClient } from './apiClient';

// ==================== 类型定义 ====================

/**
 * 市场价格更新数据
 */
export interface MarketPriceUpdate {
  symbol: string;           // 平台市场符号（如 BTC/AMA）
  price: string;            // 混合价格
  real_price?: string;      // 真实价格（可选）
  timestamp: string;        // ISO 8601 时间戳
  is_mixed?: boolean;       // 是否为混合价格
}

/**
 * SSE 连接事件
 */
export interface SSEConnectedEvent {
  symbol: string;
  timestamp: string;
}

/**
 * SSE 事件类型
 */
export type SSEEventType = 'connected' | 'price_update' | 'heartbeat' | 'error';

/**
 * SSE 事件回调
 */
export interface SSEEventCallbacks {
  onConnected?: (data: SSEConnectedEvent) => void;
  onPriceUpdate?: (data: MarketPriceUpdate) => void;
  onHeartbeat?: () => void;
  onError?: (error: Error) => void;
  onClose?: () => void;
}

/**
 * SSE 连接配置
 */
export interface SSEConnectionConfig {
  /** 自动重连（默认 true） */
  autoReconnect?: boolean;
  /** 最大重连次数（默认 5） */
  maxReconnectAttempts?: number;
  /** 基础重连延迟（毫秒，默认 1000） */
  baseReconnectDelay?: number;
  /** 最大重连延迟（毫秒，默认 30000） */
  maxReconnectDelay?: number;
}

/**
 * K 线时间间隔
 */
export type KlineInterval = '1m' | '5m' | '15m' | '1h' | '4h' | '1d';

/**
 * K 线数据
 */
export interface KlineData {
  open_time: number;              // 开盘时间（毫秒时间戳）
  open: string;                   // 开盘价
  high: string;                   // 最高价
  low: string;                    // 最低价
  close: string;                  // 收盘价
  volume: string;                 // 成交量
  close_time: number;             // 收盘时间（毫秒时间戳）
  quote_volume: string;           // 成交额
  trades: number;                 // 成交笔数
  taker_buy_volume: string;       // 主动买入成交量
  taker_buy_quote_volume: string; // 主动买入成交额
}

/**
 * K 线响应（后端返回的完整响应结构）
 * 
 * 注意：由于后端 KlineResponse 包含 success 和 data 字段，
 * apiClient 会将其视为标准 ApiResponse 并返回 data 字段（即 KlineData[]）
 * 因此在调用 apiClient.get 时，实际返回的是 KlineData[] 而不是 KlineResponse
 */
export interface KlineResponse {
  success: boolean;
  data: KlineData[];
  symbol: string;
  interval: string;
  count: number;
}

/**
 * 图表 K 线数据（转换后的格式）
 */
export interface ChartKline {
  time: number;    // 秒级时间戳
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

/**
 * 市场服务错误
 */
export class MarketServiceError extends Error {
  code: string;
  details?: unknown;

  constructor(code: string, message: string, details?: unknown) {
    super(message);
    this.name = 'MarketServiceError';
    this.code = code;
    this.details = details;
  }
}

// ==================== SSE 连接管理 ====================

/**
 * 市场价格 SSE 连接类
 * 
 * 管理与后端市场价格 SSE 端点的连接，支持自动重连
 */
export class MarketPriceSSE {
  private symbol: string;
  private abortController: AbortController | null = null;
  private callbacks: SSEEventCallbacks;
  private config: Required<SSEConnectionConfig>;
  private reconnectAttempts = 0;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private isManualClose = false;

  constructor(
    symbol: string,
    callbacks: SSEEventCallbacks,
    config?: SSEConnectionConfig
  ) {
    this.symbol = symbol;
    this.callbacks = callbacks;
    this.config = {
      autoReconnect: config?.autoReconnect ?? true,
      maxReconnectAttempts: config?.maxReconnectAttempts ?? 5,
      baseReconnectDelay: config?.baseReconnectDelay ?? 1000,
      maxReconnectDelay: config?.maxReconnectDelay ?? 30000,
    };
  }

  /**
   * 建立 SSE 连接
   */
  connect(): void {
    if (this.abortController) {
      console.warn(`[MarketSSE] Already connected to ${this.symbol}`);
      return;
    }

    this.isManualClose = false;
    this.createConnection();
  }

  /**
   * 创建 SSE 连接
   */
  private createConnection(): void {
    // 获取 JWT Token
    const token = apiClient.getToken();
    if (!token) {
      const error = new MarketServiceError(
        'UNAUTHORIZED',
        '未登录，无法建立市场数据连接'
      );
      this.callbacks.onError?.(error);
      return;
    }

    // 构建 SSE URL（通过 Authorization Header 传递 Token）
    const baseUrl = import.meta.env.VITE_API_URL || '/api/v1';
    const encodedSymbol = encodeURIComponent(this.symbol);
    const url = `${baseUrl}/market/stream/${encodedSymbol}`;

    console.log(`[MarketSSE] Connecting to ${this.symbol}...`);

    this.abortController = new AbortController();
    const signal = this.abortController.signal;

    void this.consumeSSEStream(url, token, signal);
  }

  private async consumeSSEStream(
    url: string,
    token: string,
    signal: AbortSignal
  ): Promise<void> {
    try {
      const response = await fetch(url, {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Accept': 'text/event-stream',
        },
        signal,
      });

      if (!response.ok || !response.body) {
        throw new MarketServiceError(
          'CONNECTION_FAILED',
          `无法建立市场数据连接: ${this.symbol} (status=${response.status})`
        );
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let currentEvent = 'message';
      let currentDataLines: string[] = [];

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const rawLine of lines) {
          const line = rawLine.replace(/\r$/, '');

          if (line.startsWith(':')) {
            this.callbacks.onHeartbeat?.();
            continue;
          }

          if (!line) {
            if (currentDataLines.length > 0) {
              const payload = currentDataLines.join('\n');
              this.handleSSEEvent(currentEvent, payload);
            }
            currentEvent = 'message';
            currentDataLines = [];
            continue;
          }

          if (line.startsWith('event:')) {
            currentEvent = line.slice('event:'.length).trim();
            continue;
          }

          if (line.startsWith('data:')) {
            currentDataLines.push(line.slice('data:'.length).trim());
          }
        }
      }

      // 非手动关闭时，按连接错误处理并触发重连
      if (!this.isManualClose) {
        throw new MarketServiceError(
          'SSE_ERROR',
          `市场数据连接已关闭: ${this.symbol}`
        );
      }
    } catch (error) {
      if (signal.aborted || this.isManualClose) {
        return;
      }

      console.error(`[MarketSSE] Error for ${this.symbol}:`, error);
      this.closeConnection();

      if (this.config.autoReconnect) {
        this.scheduleReconnect();
      } else {
        const marketError = error instanceof Error
          ? error
          : new MarketServiceError('SSE_ERROR', `市场数据连接错误: ${this.symbol}`, error);
        this.callbacks.onError?.(marketError);
        this.callbacks.onClose?.();
      }
    }
  }

  private handleSSEEvent(eventType: string, eventData: string): void {
    if (eventType === 'connected') {
      this.reconnectAttempts = 0;
      console.log(`[MarketSSE] Connected to ${this.symbol}`);
      try {
        const data: SSEConnectedEvent = JSON.parse(eventData);
        this.callbacks.onConnected?.(data);
      } catch (e) {
        console.warn('[MarketSSE] Failed to parse connected event:', e);
      }
      return;
    }

    if (eventType === 'price_update') {
      try {
        const data: MarketPriceUpdate = JSON.parse(eventData);
        this.callbacks.onPriceUpdate?.(data);
      } catch (e) {
        console.warn('[MarketSSE] Failed to parse price_update event:', e);
      }
      return;
    }

    if (eventType === 'error') {
      try {
        const payload = JSON.parse(eventData);
        const message = payload?.error?.message || `市场数据连接错误: ${this.symbol}`;
        this.callbacks.onError?.(new MarketServiceError('SSE_ERROR', message, payload));
      } catch (e) {
        this.callbacks.onError?.(
          new MarketServiceError('SSE_ERROR', `市场数据连接错误: ${this.symbol}`, eventData)
        );
      }
      return;
    }

    console.debug('[MarketSSE] Message:', eventData);
  }

  /**
   * 安排重连
   */
  private scheduleReconnect(): void {
    if (this.reconnectAttempts >= this.config.maxReconnectAttempts) {
      console.error(`[MarketSSE] Max reconnect attempts reached for ${this.symbol}`);
      const error = new MarketServiceError(
        'MAX_RECONNECT_ATTEMPTS',
        `市场数据连接失败，已达到最大重试次数: ${this.symbol}`
      );
      this.callbacks.onError?.(error);
      this.callbacks.onClose?.();
      return;
    }

    // 计算重连延迟（指数退避）
    const delay = Math.min(
      this.config.baseReconnectDelay * Math.pow(2, this.reconnectAttempts),
      this.config.maxReconnectDelay
    );

    this.reconnectAttempts++;
    console.log(
      `[MarketSSE] Scheduling reconnect for ${this.symbol} in ${delay}ms ` +
      `(attempt ${this.reconnectAttempts}/${this.config.maxReconnectAttempts})`
    );

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.createConnection();
    }, delay);
  }

  /**
   * 关闭内部连接
   */
  private closeConnection(): void {
    if (this.abortController) {
      this.abortController.abort();
      this.abortController = null;
    }
  }

  /**
   * 断开 SSE 连接
   */
  disconnect(): void {
    console.log(`[MarketSSE] Disconnecting from ${this.symbol}`);
    
    this.isManualClose = true;

    // 清除重连定时器
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }

    // 关闭连接
    this.closeConnection();
    
    this.callbacks.onClose?.();
  }

  /**
   * 获取连接状态
   */
  get isConnected(): boolean {
    return this.abortController !== null;
  }

  /**
   * 获取当前符号
   */
  get currentSymbol(): string {
    return this.symbol;
  }
}

// ==================== 市场服务类 ====================

/**
 * 市场数据服务类
 * 
 * 提供市场价格 SSE 连接和 K 线数据获取功能
 */
class MarketService {
  /**
   * 创建市场价格 SSE 连接
   * 
   * @param symbol 平台市场符号（如 BTC/AMA）
   * @param callbacks SSE 事件回调
   * @param config 连接配置
   * @returns MarketPriceSSE 实例
   * 
   * @example
   * ```typescript
   * const sse = marketService.createPriceStream('BTC/AMA', {
   *   onConnected: (data) => console.log('Connected:', data),
   *   onPriceUpdate: (data) => console.log('Price:', data.price),
   *   onError: (error) => console.error('Error:', error),
   * });
   * 
   * sse.connect();
   * 
   * // 断开连接
   * sse.disconnect();
   * ```
   */
  createPriceStream(
    symbol: string,
    callbacks: SSEEventCallbacks,
    config?: SSEConnectionConfig
  ): MarketPriceSSE {
    return new MarketPriceSSE(symbol, callbacks, config);
  }

  /**
   * 获取 K 线数据
   * 
   * @param symbol 平台市场符号（如 BTC/AMA）
   * @param interval K 线时间间隔
   * @param limit 返回的 K 线数量（默认 500，最大 1000）
   * @returns K 线数据数组
   * 
   * @example
   * ```typescript
   * const klines = await marketService.getKlines('BTC/AMA', '1h', 100);
   * console.log('K线数据:', klines);
   * ```
   */
  async getKlines(
    symbol: string,
    interval: KlineInterval = '1h',
    limit: number = 500
  ): Promise<KlineData[]> {
    const encodedSymbol = encodeURIComponent(symbol);
    // 后端 KlineResponse 包含 { success, data, symbol, interval, count }
    // apiClient.get 返回的是 ApiResponse.data
    // 由于 KlineResponse 本身有 success 和 data 字段，apiClient 会把它当作 ApiResponse
    // 所以 apiClient.get 返回的是 KlineResponse.data（即 K 线数组）
    const klines = await apiClient.get<KlineData[]>(
      `/market/klines/${encodedSymbol}?interval=${interval}&limit=${limit}`
    );
    
    // klines 已经是 K 线数组
    // 添加空值检查，防止 undefined.map 错误
    return klines || [];
  }

  /**
   * 获取 K 线数据（转换为图表格式）
   * 
   * @param symbol 平台市场符号（如 BTC/AMA）
   * @param interval K 线时间间隔
   * @param limit 返回的 K 线数量
   * @returns 图表 K 线数据数组
   * 
   * @example
   * ```typescript
   * const chartKlines = await marketService.getChartKlines('BTC/AMA', '1h', 100);
   * // 可直接用于 TradingView 等图表库
   * ```
   */
  async getChartKlines(
    symbol: string,
    interval: KlineInterval = '1h',
    limit: number = 500
  ): Promise<ChartKline[]> {
    const klines = await this.getKlines(symbol, interval, limit);
    
    // 添加空值检查，防止 undefined.map 错误
    if (!klines || !Array.isArray(klines)) {
      console.warn('[MarketService] getChartKlines: klines is not an array', klines);
      return [];
    }
    
    return klines.map((kline) => ({
      time: Math.floor(kline.open_time / 1000), // 毫秒转秒
      open: parseFloat(kline.open),
      high: parseFloat(kline.high),
      low: parseFloat(kline.low),
      close: parseFloat(kline.close),
      volume: parseFloat(kline.volume),
    }));
  }

  /**
   * 验证平台市场符号格式
   * 
   * @param symbol 市场符号
   * @returns 是否有效
   * 
   * @example
   * ```typescript
   * marketService.isValidSymbol('BTC/AMA'); // true
   * marketService.isValidSymbol('BTCUSDT'); // false
   * ```
   */
  isValidSymbol(symbol: string): boolean {
    if (!symbol || typeof symbol !== 'string') {
      return false;
    }
    
    if (!symbol.includes('/')) {
      return false;
    }
    
    const parts = symbol.split('/');
    if (parts.length !== 2) {
      return false;
    }
    
    const [base, quote] = parts;
    
    // 报价货币必须是 AMA
    if (quote !== 'AXI') {
      return false;
    }
    
    // 基础货币长度检查
    if (!base || base.length < 2 || base.length > 10) {
      return false;
    }
    
    return true;
  }

  /**
   * 将币安符号转换为平台符号
   * 
   * @param binanceSymbol 币安符号（如 BTCUSDT）
   * @returns 平台符号（如 BTC/AXI）
   * 
   * @example
   * ```typescript
   * marketService.toPlatformSymbol('BTCUSDT'); // 'BTC/AXI'
   * marketService.toPlatformSymbol('ETHUSDT'); // 'ETH/AXI'
   * ```
   */
  toPlatformSymbol(binanceSymbol: string): string {
    if (!binanceSymbol || !binanceSymbol.endsWith('USDT')) {
      return binanceSymbol;
    }
    
    const base = binanceSymbol.replace('USDT', '');
    return `${base}/AXI`;
  }

  /**
   * 将平台符号转换为币安符号
   * 
   * @param platformSymbol 平台符号（如 BTC/AXI）
   * @returns 币安符号（如 BTCUSDT）
   * 
   * @example
   * ```typescript
   * marketService.toBinanceSymbol('BTC/AXI'); // 'BTCUSDT'
   * marketService.toBinanceSymbol('ETH/AXI'); // 'ETHUSDT'
   * ```
   */
  toBinanceSymbol(platformSymbol: string): string {
    if (!platformSymbol || !platformSymbol.includes('/')) {
      return platformSymbol;
    }
    
    const [base, quote] = platformSymbol.split('/');
    
    // AXI 等值于 USDT
    if (quote === 'AXI') {
      return `${base}USDT`;
    }
    
    return `${base}${quote}`;
  }
}

// 导出单例实例
export const marketService = new MarketService();
export default marketService;

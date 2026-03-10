import { useState, useEffect, useCallback, useRef } from 'react';
import { 
  marketService, 
  MarketPriceSSE, 
  MarketServiceError 
} from '../services/marketService';
import type { 
  MarketPriceUpdate, 
  SSEConnectionConfig 
} from '../services/marketService';
import { formatErrorForDisplay } from '../utils/errorHandler';

/**
 * 市场价格状态
 */
export interface MarketPriceState {
  /** 当前价格 */
  price: string | null;
  /** 真实价格（可选） */
  realPrice: string | null;
  /** 是否为混合价格 */
  isMixed: boolean;
  /** 最后更新时间 */
  lastUpdated: Date | null;
}

/**
 * useMarketPrice Hook 返回值接口
 */
export interface UseMarketPriceReturn {
  /** 当前市场符号 */
  symbol: string;
  /** 价格状态 */
  priceState: MarketPriceState;
  /** 连接状态 */
  isConnected: boolean;
  /** 连接中状态 */
  isConnecting: boolean;
  /** 错误信息 */
  error: string | null;
  /** 手动连接 */
  connect: () => void;
  /** 手动断开 */
  disconnect: () => void;
  /** 重试连接 */
  retry: () => void;
}

/**
 * useMarketPrice Hook 配置
 */
export interface UseMarketPriceConfig extends SSEConnectionConfig {
  /** 是否自动连接（默认 true） */
  autoConnect?: boolean;
  /** 价格更新回调 */
  onPriceUpdate?: (data: MarketPriceUpdate) => void;
  /** 连接成功回调 */
  onConnected?: () => void;
  /** 连接断开回调 */
  onDisconnected?: () => void;
  /** 错误回调 */
  onError?: (error: Error) => void;
}

/**
 * 市场价格 Hook
 * 
 * 管理市场价格 SSE 连接，提供实时价格更新和自动重连功能。
 * 使用平台市场符号（如 BTC/AMA）。
 * 
 * @param symbol 平台市场符号（如 BTC/AMA）
 * @param config 配置选项
 * @returns 市场价格状态和控制方法
 * 
 * 需求：19.1-19.6
 */
export function useMarketPrice(
  symbol: string,
  config?: UseMarketPriceConfig
): UseMarketPriceReturn {
  const { autoConnect = true } = config || {};

  // 状态管理
  const [priceState, setPriceState] = useState<MarketPriceState>({
    price: null,
    realPrice: null,
    isMixed: false,
    lastUpdated: null,
  });
  const [isConnected, setIsConnected] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Refs
  const sseRef = useRef<MarketPriceSSE | null>(null);
  const isManualDisconnectRef = useRef(false);
  const configRef = useRef(config);
  
  // 保持 config 最新
  configRef.current = config;

  /**
   * 创建 SSE 连接（内部使用，不暴露给依赖数组）
   */
  const doConnect = useCallback((targetSymbol: string) => {
    // 验证符号格式
    if (!marketService.isValidSymbol(targetSymbol)) {
      const errorMsg = `无效的市场符号: ${targetSymbol}`;
      setError(errorMsg);
      configRef.current?.onError?.(new MarketServiceError('INVALID_SYMBOL', errorMsg));
      return;
    }

    // 如果已有连接，先断开
    if (sseRef.current) {
      sseRef.current.disconnect();
      sseRef.current = null;
    }

    setIsConnecting(true);
    setError(null);
    isManualDisconnectRef.current = false;

    console.log(`[useMarketPrice] 创建 SSE 连接: ${targetSymbol}`);

    const { onPriceUpdate, onConnected, onDisconnected, onError, ...sseConfig } = configRef.current || {};

    // 创建新的 SSE 连接
    const sse = marketService.createPriceStream(
      targetSymbol,
      {
        onConnected: (data) => {
          console.log(`[useMarketPrice] 连接成功: ${data.symbol}`);
          setIsConnected(true);
          setIsConnecting(false);
          setError(null);
          onConnected?.();
        },
        onPriceUpdate: (data) => {
          setPriceState({
            price: data.price,
            realPrice: data.real_price || null,
            isMixed: data.is_mixed || false,
            lastUpdated: new Date(data.timestamp),
          });
          onPriceUpdate?.(data);
        },
        onHeartbeat: () => {
          console.debug(`[useMarketPrice] 收到心跳: ${targetSymbol}`);
        },
        onError: (err) => {
          console.error(`[useMarketPrice] 连接错误: ${targetSymbol}`, err);
          const errorMsg = formatErrorForDisplay(err);
          setError(errorMsg);
          setIsConnecting(false);
          onError?.(err);
        },
        onClose: () => {
          console.log(`[useMarketPrice] 连接关闭: ${targetSymbol}`);
          setIsConnected(false);
          setIsConnecting(false);
          
          if (!isManualDisconnectRef.current) {
            onDisconnected?.();
          }
        },
      },
      sseConfig
    );

    sseRef.current = sse;
    sse.connect();
  }, []); // 无依赖，使用 ref 获取最新 config

  /**
   * 手动连接
   */
  const connect = useCallback(() => {
    console.log(`[useMarketPrice] 手动连接: ${symbol}`);
    isManualDisconnectRef.current = false;
    doConnect(symbol);
  }, [symbol, doConnect]);

  /**
   * 手动断开
   */
  const disconnect = useCallback(() => {
    console.log(`[useMarketPrice] 手动断开: ${symbol}`);
    isManualDisconnectRef.current = true;
    
    if (sseRef.current) {
      sseRef.current.disconnect();
      sseRef.current = null;
    }
    
    setIsConnected(false);
    setIsConnecting(false);
  }, [symbol]);

  /**
   * 重试连接
   */
  const retry = useCallback(() => {
    console.log(`[useMarketPrice] 重试连接: ${symbol}`);
    setError(null);
    doConnect(symbol);
  }, [symbol, doConnect]);

  // 主 effect：处理连接生命周期
  useEffect(() => {
    // 重置价格状态
    setPriceState({
      price: null,
      realPrice: null,
      isMixed: false,
      lastUpdated: null,
    });

    // 如果不需要自动连接或已手动断开，不创建连接
    if (!autoConnect || isManualDisconnectRef.current) {
      return;
    }

    // 使用标志位处理 React Strict Mode 的双重挂载
    let isMounted = true;
    
    // 延迟连接，避免 Strict Mode 快速卸载/重新挂载导致的问题
    const connectTimeout = setTimeout(() => {
      if (isMounted) {
        console.log(`[useMarketPrice] Effect 触发，连接: ${symbol}`);
        doConnect(symbol);
      }
    }, 50);

    // 清理函数
    return () => {
      isMounted = false;
      clearTimeout(connectTimeout);
      console.log(`[useMarketPrice] Effect 清理，断开: ${symbol}`);
      if (sseRef.current) {
        sseRef.current.disconnect();
        sseRef.current = null;
      }
    };
  }, [symbol, autoConnect, doConnect]);

  return {
    symbol,
    priceState,
    isConnected,
    isConnecting,
    error,
    connect,
    disconnect,
    retry,
  };
}

export default useMarketPrice;

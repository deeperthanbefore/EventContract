import React, { createContext, useState, useEffect, useCallback, useMemo, useRef } from 'react';
import type { ReactNode } from 'react';
import type { Position, CreatePositionRequest } from '../types/position';
import { positionService } from '../services/positionService';
import { useWallet } from '../hooks/useWallet';

/**
 * 持仓上下文值接口
 */
export interface PositionContextValue {
  positions: Position[];
  activePositions: Position[];
  historyPositions: Position[];
  isLoading: boolean;
  error: string | null;
  createPosition: (params: CreatePositionRequest) => Promise<Position>;
  refreshPositions: () => Promise<void>;
  clearError: () => void;
  pollPositionSettlement: (positionId: number) => Promise<void>;
}

/**
 * 创建持仓上下文
 */
export const PositionContext = createContext<PositionContextValue | undefined>(undefined);

/**
 * PositionProvider 组件属性
 */
interface PositionProviderProps {
  children: ReactNode;
}

/**
 * PositionProvider 组件
 * 提供全局持仓状态管理和 SSE 实时通知
 */
export const PositionProvider: React.FC<PositionProviderProps> = ({ children }) => {
  const [positions, setPositions] = useState<Position[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const { isConnected } = useWallet();

  /**
   * 计算活跃持仓列表（状态为 ACTIVE 或 PENDING_SETTLEMENT）
   */
  const activePositions = useMemo(() => {
    return positions.filter(
      (position) => position.status === 'ACTIVE' || position.status === 'PENDING_SETTLEMENT'
    );
  }, [positions]);

  /**
   * 计算历史持仓列表（状态为 SETTLED）
   */
  const historyPositions = useMemo(() => {
    return positions.filter((position) => position.status === 'SETTLED');
  }, [positions]);

  /**
   * 创建持仓
   * @param params 创建持仓请求参数
   * @returns 创建的持仓信息
   */
  const createPosition = useCallback(async (params: CreatePositionRequest): Promise<Position> => {
    setIsLoading(true);
    setError(null);

    try {
      const response = await positionService.createPosition(params);
      
      // 将创建的持仓添加到列表中
      const newPosition: Position = {
        id: response.id,
        symbol: response.symbol,
        direction: response.direction,
        open_price: response.open_price,
        close_price: null,
        amount: response.amount,
        token_symbol: response.token_symbol,
        timeframe: response.timeframe,
        status: response.status,
        created_at: response.created_at,
        settlement_time: response.settlement_time,
        settled_at: null,
        profit_loss: null,
        settlement_trigger: null,
      };

      setPositions((prev) => [newPosition, ...prev]);
      
      return newPosition;
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : '创建持仓失败';
      setError(errorMessage);
      throw err;
    } finally {
      setIsLoading(false);
    }
  }, []);

  /**
   * 刷新持仓列表
   */
  const refreshPositions = useCallback(async () => {
    if (!isConnected) {
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const fetchedPositions = await positionService.getUserPositions();
      
      // 按创建时间倒序排列
      const sortedPositions = fetchedPositions.sort((a, b) => {
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });

      setPositions(sortedPositions);
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : '获取持仓列表失败';
      setError(errorMessage);
      console.error('Failed to fetch positions:', err);
    } finally {
      setIsLoading(false);
    }
  }, [isConnected]);

  /**
   * 清除错误信息
   */
  const clearError = useCallback(() => {
    setError(null);
  }, []);

  // 存储正在轮询的持仓 ID
  const pollingPositionsRef = useRef<Set<number>>(new Set());

  /**
   * 轮询检查持仓结算状态
   * 倒计时归零后调用，最多轮询 10 次，每次间隔 2 秒
   */
  const pollPositionSettlement = useCallback(async (positionId: number) => {
    // 避免重复轮询同一持仓
    if (pollingPositionsRef.current.has(positionId)) {
      console.log(`持仓 ${positionId} 已在轮询中，跳过`);
      return;
    }

    pollingPositionsRef.current.add(positionId);
    console.log(`开始轮询持仓 ${positionId} 结算状态`);

    const maxAttempts = 10;
    const interval = 2000; // 2 秒

    for (let attempt = 1; attempt <= maxAttempts; attempt++) {
      try {
        // 等待间隔
        await new Promise((resolve) => setTimeout(resolve, interval));

        console.log(`轮询持仓 ${positionId} 第 ${attempt}/${maxAttempts} 次`);

        // 获取最新持仓状态
        const position = await positionService.getPositionById(positionId);

        if (position.status === 'SETTLED') {
          console.log(`持仓 ${positionId} 已结算，更新状态`);
          
          // 更新本地状态
          setPositions((prev) =>
            prev.map((p) => (p.id === positionId ? position : p))
          );

          // 刷新完整列表
          await refreshPositions();
          break;
        }
      } catch (err) {
        console.error(`轮询持仓 ${positionId} 失败:`, err);
      }
    }

    pollingPositionsRef.current.delete(positionId);
    console.log(`持仓 ${positionId} 轮询结束`);
  }, [refreshPositions]);

  /**
   * 初始化：清空持仓列表（不自动加载）
   * 持仓列表将在需要时（如进入交易页面）手动加载
   */
  useEffect(() => {
    if (!isConnected) {
      // 用户未连接时清空持仓列表
      setPositions([]);
    }
    // 注意：不在这里自动加载持仓列表，避免不必要的 API 请求
  }, [isConnected]);



  const value: PositionContextValue = {
    positions,
    activePositions,
    historyPositions,
    isLoading,
    error,
    createPosition,
    refreshPositions,
    clearError,
    pollPositionSettlement,
  };

  return (
    <PositionContext.Provider value={value}>
      {children}
    </PositionContext.Provider>
  );
};

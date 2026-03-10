import { useContext } from 'react';
import { PositionContext } from '../contexts/PositionContext';
import type { PositionContextValue } from '../contexts/PositionContext';

/**
 * 使用持仓上下文的自定义 Hook
 * @returns 持仓上下文值
 * @throws 如果在 PositionProvider 外部使用则抛出错误
 */
export const usePosition = (): PositionContextValue => {
  const context = useContext(PositionContext);

  if (context === undefined) {
    throw new Error('usePosition must be used within a PositionProvider');
  }

  return context;
};

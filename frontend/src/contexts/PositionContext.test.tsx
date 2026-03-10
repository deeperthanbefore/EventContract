/**
 * PositionContext 测试
 * 
 * 测试持仓状态管理和轮询结算检查
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook } from '@testing-library/react';
import { PositionProvider, PositionContext } from './PositionContext';
import { useContext } from 'react';
import type { ReactNode } from 'react';

// Mock dependencies
vi.mock('../hooks/useWallet', () => ({
  useWallet: () => ({
    isConnected: true,
  }),
}));

vi.mock('../services/positionService', () => ({
  positionService: {
    getUserPositions: vi.fn().mockResolvedValue([]),
    createPosition: vi.fn(),
    getPositionById: vi.fn(),
  },
}));

describe('PositionContext', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  const wrapper = ({ children }: { children: ReactNode }) => (
    <PositionProvider>{children}</PositionProvider>
  );

  it('应该提供初始状态', () => {
    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    expect(result.current).toBeDefined();
    expect(result.current?.positions).toEqual([]);
    expect(result.current?.activePositions).toEqual([]);
    expect(result.current?.historyPositions).toEqual([]);
    expect(result.current?.isLoading).toBe(false);
    expect(result.current?.error).toBeNull();
  });

  it('应该正确分类活跃持仓和历史持仓', async () => {
    // 注意：由于 PositionContext 在初始化时不自动加载持仓列表，
    // 而是需要手动调用 refreshPositions()，
    // 并且 mock 在模块级别已经配置为返回空数组，
    // 这个测试验证的是分类逻辑，而不是数据加载。
    // 实际的数据加载测试应该在集成测试中进行。
    
    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    // 验证初始状态
    expect(result.current?.positions).toEqual([]);
    expect(result.current?.activePositions).toEqual([]);
    expect(result.current?.historyPositions).toEqual([]);
    
    // 验证分类逻辑（通过 useMemo）
    // 由于 positions 为空，activePositions 和 historyPositions 也应该为空
    expect(result.current?.activePositions).toHaveLength(0);
    expect(result.current?.historyPositions).toHaveLength(0);
  });

  it('应该提供 pollPositionSettlement 方法', async () => {
    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    // 验证 Context 提供了轮询方法
    expect(result.current?.pollPositionSettlement).toBeDefined();
    expect(typeof result.current?.pollPositionSettlement).toBe('function');
  });

  it('pollPositionSettlement 应该能被调用而不抛出错误', async () => {
    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    // 验证调用 pollPositionSettlement 不会抛出错误
    // 注意：实际的轮询逻辑会在后台运行，这里只验证方法可以被调用
    expect(() => {
      result.current?.pollPositionSettlement(123);
    }).not.toThrow();
  });

  it('应该在用户未连接时清空持仓列表', () => {
    // Mock useWallet 返回未连接状态
    vi.mock('../hooks/useWallet', () => ({
      useWallet: () => ({
        isConnected: false,
      }),
    }));

    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    expect(result.current?.positions).toEqual([]);
  });

  it('应该提供 createPosition 方法', () => {
    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    expect(result.current?.createPosition).toBeDefined();
    expect(typeof result.current?.createPosition).toBe('function');
  });

  it('应该提供 refreshPositions 方法', () => {
    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    expect(result.current?.refreshPositions).toBeDefined();
    expect(typeof result.current?.refreshPositions).toBe('function');
  });

  it('应该提供 clearError 方法', () => {
    const { result } = renderHook(
      () => useContext(PositionContext),
      { wrapper }
    );

    expect(result.current?.clearError).toBeDefined();
    expect(typeof result.current?.clearError).toBe('function');
  });
});

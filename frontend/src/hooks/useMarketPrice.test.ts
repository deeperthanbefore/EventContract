/**
 * useMarketPrice Hook 单元测试
 * 
 * 测试 SSE 连接管理、价格状态更新和清理逻辑
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';

// Mock marketService
vi.mock('../services/marketService', () => ({
  marketService: {
    isValidSymbol: vi.fn((symbol: string) => {
      if (!symbol || !symbol.includes('/')) return false;
      const [base, quote] = symbol.split('/');
      return quote === 'AMA' && base.length >= 2 && base.length <= 10;
    }),
    createPriceStream: vi.fn(),
  },
  MarketServiceError: class MarketServiceError extends Error {
    code: string;
    constructor(code: string, message: string) {
      super(message);
      this.code = code;
      this.name = 'MarketServiceError';
    }
  },
}));

import { useMarketPrice } from './useMarketPrice';
import { marketService } from '../services/marketService';

describe('useMarketPrice', () => {
  let mockSSE: {
    connect: ReturnType<typeof vi.fn>;
    disconnect: ReturnType<typeof vi.fn>;
  };
  let capturedCallbacks: {
    onConnected?: (data: { symbol: string }) => void;
    onPriceUpdate?: (data: { price: string; timestamp: string }) => void;
    onClose?: () => void;
    onError?: (error: Error) => void;
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    
    mockSSE = {
      connect: vi.fn(),
      disconnect: vi.fn(),
    };
    
    capturedCallbacks = {};
    
    (marketService.createPriceStream as ReturnType<typeof vi.fn>).mockImplementation(
      (_symbol: string, callbacks: typeof capturedCallbacks) => {
        capturedCallbacks = callbacks;
        return mockSSE;
      }
    );
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  describe('初始化', () => {
    it('应该使用正确的初始状态', () => {
      const { result } = renderHook(() => useMarketPrice('BTC/AMA', { autoConnect: false }));

      expect(result.current.symbol).toBe('BTC/AMA');
      expect(result.current.priceState.price).toBeNull();
      expect(result.current.isConnected).toBe(false);
      expect(result.current.isConnecting).toBe(false);
      expect(result.current.error).toBeNull();
    });

    it('应该验证无效的符号', () => {
      const { result } = renderHook(() => useMarketPrice('INVALID', { autoConnect: false }));

      act(() => {
        result.current.connect();
      });

      expect(result.current.error).toContain('无效的市场符号');
    });
  });

  describe('自动连接', () => {
    it('应该在 autoConnect=true 时自动连接（带延迟）', async () => {
      renderHook(() => useMarketPrice('BTC/AMA', { autoConnect: true }));

      // 初始时不应该立即连接
      expect(marketService.createPriceStream).not.toHaveBeenCalled();

      // 快进 50ms（延迟时间）
      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      expect(marketService.createPriceStream).toHaveBeenCalledWith(
        'BTC/AMA',
        expect.any(Object),
        expect.any(Object)
      );
      expect(mockSSE.connect).toHaveBeenCalled();
    });

    it('应该在 autoConnect=false 时不自动连接', async () => {
      renderHook(() => useMarketPrice('BTC/AMA', { autoConnect: false }));

      await act(async () => {
        vi.advanceTimersByTime(100);
      });

      expect(marketService.createPriceStream).not.toHaveBeenCalled();
    });
  });

  describe('连接状态管理', () => {
    it('应该在连接成功时更新状态', async () => {
      const { result } = renderHook(() => useMarketPrice('BTC/AMA'));

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      // 模拟连接成功
      act(() => {
        capturedCallbacks.onConnected?.({ symbol: 'BTC/AMA' });
      });

      expect(result.current.isConnected).toBe(true);
      expect(result.current.isConnecting).toBe(false);
      expect(result.current.error).toBeNull();
    });

    it('应该在连接关闭时更新状态', async () => {
      const { result } = renderHook(() => useMarketPrice('BTC/AMA'));

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      act(() => {
        capturedCallbacks.onConnected?.({ symbol: 'BTC/AMA' });
      });

      expect(result.current.isConnected).toBe(true);

      act(() => {
        capturedCallbacks.onClose?.();
      });

      expect(result.current.isConnected).toBe(false);
    });

    it('应该在连接错误时更新状态', async () => {
      const { result } = renderHook(() => useMarketPrice('BTC/AMA'));

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      act(() => {
        capturedCallbacks.onError?.(new Error('Connection failed'));
      });

      expect(result.current.isConnected).toBe(false);
      expect(result.current.error).toBeTruthy();
    });
  });

  describe('价格更新', () => {
    it('应该在收到价格更新时更新状态', async () => {
      const { result } = renderHook(() => useMarketPrice('BTC/AMA'));

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      act(() => {
        capturedCallbacks.onConnected?.({ symbol: 'BTC/AMA' });
      });

      act(() => {
        capturedCallbacks.onPriceUpdate?.({
          price: '50000.00',
          timestamp: '2024-01-01T00:00:00Z',
        });
      });

      expect(result.current.priceState.price).toBe('50000.00');
      expect(result.current.priceState.lastUpdated).toBeInstanceOf(Date);
    });
  });

  describe('手动控制', () => {
    it('应该支持手动断开连接', async () => {
      const { result } = renderHook(() => useMarketPrice('BTC/AMA'));

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      act(() => {
        capturedCallbacks.onConnected?.({ symbol: 'BTC/AMA' });
      });

      expect(result.current.isConnected).toBe(true);

      act(() => {
        result.current.disconnect();
      });

      expect(mockSSE.disconnect).toHaveBeenCalled();
      expect(result.current.isConnected).toBe(false);
    });

    it('应该支持手动重试连接', async () => {
      const { result } = renderHook(() => useMarketPrice('BTC/AMA', { autoConnect: false }));

      act(() => {
        result.current.retry();
      });

      expect(marketService.createPriceStream).toHaveBeenCalled();
    });
  });

  describe('清理逻辑', () => {
    it('应该在组件卸载时断开连接', async () => {
      const { unmount } = renderHook(() => useMarketPrice('BTC/AMA'));

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      unmount();

      expect(mockSSE.disconnect).toHaveBeenCalled();
    });

    it('应该在符号变化时重新连接', async () => {
      const { result, rerender } = renderHook(
        ({ symbol }) => useMarketPrice(symbol),
        { initialProps: { symbol: 'BTC/AMA' } }
      );

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      expect(marketService.createPriceStream).toHaveBeenCalledTimes(1);

      // 重置价格状态
      rerender({ symbol: 'ETH/AMA' });

      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      // 应该为新符号创建新连接
      expect(marketService.createPriceStream).toHaveBeenCalledTimes(2);
      expect(result.current.symbol).toBe('ETH/AMA');
    });

    it('应该在快速卸载/重新挂载时正确处理（React Strict Mode）', async () => {
      const { unmount } = renderHook(() => useMarketPrice('BTC/AMA'));

      // 在延迟时间内卸载
      await act(async () => {
        vi.advanceTimersByTime(25); // 只等待一半时间
      });

      unmount();

      // 由于在延迟期间卸载，不应该创建连接
      expect(mockSSE.connect).not.toHaveBeenCalled();
    });
  });

  describe('延迟连接（防止 Strict Mode 问题）', () => {
    it('应该延迟 50ms 后才创建连接', async () => {
      renderHook(() => useMarketPrice('BTC/AMA'));

      // 0ms - 不应该连接
      expect(marketService.createPriceStream).not.toHaveBeenCalled();

      // 25ms - 仍然不应该连接
      await act(async () => {
        vi.advanceTimersByTime(25);
      });
      expect(marketService.createPriceStream).not.toHaveBeenCalled();

      // 50ms - 应该连接
      await act(async () => {
        vi.advanceTimersByTime(25);
      });
      expect(marketService.createPriceStream).toHaveBeenCalled();
    });

    it('应该在延迟期间取消连接如果组件卸载', async () => {
      const { unmount } = renderHook(() => useMarketPrice('BTC/AMA'));

      // 在延迟期间卸载
      await act(async () => {
        vi.advanceTimersByTime(30);
      });

      unmount();

      // 继续等待
      await act(async () => {
        vi.advanceTimersByTime(50);
      });

      // 不应该创建连接
      expect(marketService.createPriceStream).not.toHaveBeenCalled();
    });
  });
});

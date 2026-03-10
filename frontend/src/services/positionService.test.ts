/**
 * PositionService API 集成测试
 * 
 * 测试需求：
 * - 9.2: 无效交易对错误处理
 * - 9.3: 无效时间周期错误处理
 * - Property 18: 无效交易对错误处理
 * - Property 19: 无效时间周期错误处理
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { positionService } from './positionService';
import { apiClient } from './apiClient';
import type { CreatePositionRequest } from '../types/position';

// Mock apiClient
vi.mock('./apiClient', () => ({
  apiClient: {
    post: vi.fn(),
    get: vi.fn(),
    getToken: vi.fn(() => 'mock-token'),
  },
}));

describe('PositionService API Tests', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  describe('创建持仓 - 无效交易对测试 (需求 9.2, Property 18)', () => {
    it('应该正确处理无效交易对 BTC/AMA 的错误', async () => {
      // 模拟后端返回的错误响应
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_003',
            message: '无效的交易对符号',
            details: {
              error: 'Failed to fetch price for BTC/AMA: Binance API returned status 400',
            },
          },
        },
      };

      vi.mocked(apiClient.post).mockRejectedValue(mockErrorResponse);

      const request: CreatePositionRequest = {
        symbol: 'BTC/AMA',
        direction: 'SHORT',
        amount: '10',
        token_symbol: 'AMA',
        timeframe: '1m',
      };

      // 验证抛出错误
      await expect(positionService.createPosition(request)).rejects.toEqual(mockErrorResponse);

      // 验证 API 调用参数
      expect(apiClient.post).toHaveBeenCalledWith('/positions', request);
      expect(apiClient.post).toHaveBeenCalledTimes(1);
    });

    it('应该正确处理无效交易对 ETH/AMA 的错误', async () => {
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_003',
            message: '无效的交易对符号',
            details: {
              error: 'Failed to fetch price for ETH/AMA: Binance API returned status 400',
            },
          },
        },
      };

      vi.mocked(apiClient.post).mockRejectedValue(mockErrorResponse);

      const request: CreatePositionRequest = {
        symbol: 'ETH/AMA',
        direction: 'LONG',
        amount: '50',
        token_symbol: 'AMA',
        timeframe: '15m',
      };

      await expect(positionService.createPosition(request)).rejects.toEqual(mockErrorResponse);
    });

    it('应该正确处理不存在的交易对错误', async () => {
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_003',
            message: '无效的交易对符号',
            details: {
              error: 'Failed to fetch price for INVALID/AMA: Binance API returned status 400',
            },
          },
        },
      };

      vi.mocked(apiClient.post).mockRejectedValue(mockErrorResponse);

      const request: CreatePositionRequest = {
        symbol: 'INVALID/AMA',
        direction: 'LONG',
        amount: '100',
        token_symbol: 'AMA',
        timeframe: '1h',
      };

      await expect(positionService.createPosition(request)).rejects.toEqual(mockErrorResponse);
    });
  });

  describe('创建持仓 - 无效时间周期测试 (需求 9.3, Property 19)', () => {
    it('应该正确处理无效时间周期的错误', async () => {
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_002',
            message: '无效的时间周期',
            details: {
              valid_timeframes: ['1m', '15m', '1h', '4h', '1d', '1w'],
              provided: '5m',
            },
          },
        },
      };

      vi.mocked(apiClient.post).mockRejectedValue(mockErrorResponse);

      const request: CreatePositionRequest = {
        symbol: 'BTC/AMA',
        direction: 'LONG',
        amount: '100',
        token_symbol: 'AMA',
        timeframe: '5m' as any, // 无效的时间周期
      };

      await expect(positionService.createPosition(request)).rejects.toEqual(mockErrorResponse);
    });

    it('应该返回支持的时间周期列表', async () => {
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_002',
            message: '无效的时间周期',
            details: {
              valid_timeframes: ['1m', '15m', '1h', '4h', '1d', '1w'],
              provided: '30m',
            },
          },
        },
      };

      vi.mocked(apiClient.post).mockRejectedValue(mockErrorResponse);

      const request: CreatePositionRequest = {
        symbol: 'BTC/AMA',
        direction: 'SHORT',
        amount: '50',
        token_symbol: 'AMA',
        timeframe: '30m' as any,
      };

      try {
        await positionService.createPosition(request);
        expect.fail('应该抛出错误');
      } catch (error: any) {
        expect(error.detail.error.code).toBe('POSITION_002');
        expect(error.detail.error.details.valid_timeframes).toEqual([
          '1m',
          '15m',
          '1h',
          '4h',
          '1d',
          '1w',
        ]);
      }
    });
  });

  describe('创建持仓 - 成功场景', () => {
    it('应该成功创建有效的持仓', async () => {
      const mockSuccessResponse = {
        id: 123,
        symbol: 'BTC/AMA',
        direction: 'LONG',
        open_price: '45000.50',
        close_price: null,
        amount: '100.00',
        token_symbol: 'AMA',
        timeframe: '15m',
        status: 'ACTIVE',
        created_at: '2025-01-15T10:30:00Z',
        settlement_time: '2025-01-15T10:45:00Z',
        settled_at: null,
        profit_loss: null,
        settlement_trigger: null,
      };

      vi.mocked(apiClient.post).mockResolvedValue(mockSuccessResponse);

      const request: CreatePositionRequest = {
        symbol: 'BTC/AMA',
        direction: 'LONG',
        amount: '100.00',
        token_symbol: 'AMA',
        timeframe: '15m',
      };

      const result = await positionService.createPosition(request);

      expect(result).toEqual(mockSuccessResponse);
      expect(apiClient.post).toHaveBeenCalledWith('/positions', request);
    });
  });

  describe('创建持仓 - 其他错误场景', () => {
    it('应该正确处理余额不足错误', async () => {
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_001',
            message: '可用余额不足',
            details: {
              available: '50.00',
              required: '100.00',
            },
          },
        },
      };

      vi.mocked(apiClient.post).mockRejectedValue(mockErrorResponse);

      const request: CreatePositionRequest = {
        symbol: 'BTC/AMA',
        direction: 'LONG',
        amount: '100',
        token_symbol: 'AMA',
        timeframe: '1m',
      };

      await expect(positionService.createPosition(request)).rejects.toEqual(mockErrorResponse);
    });

    it('应该正确处理无效金额错误', async () => {
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_004',
            message: '无效的持仓金额',
            details: {
              error: '金额必须大于 0',
            },
          },
        },
      };

      vi.mocked(apiClient.post).mockRejectedValue(mockErrorResponse);

      const request: CreatePositionRequest = {
        symbol: 'BTC/AMA',
        direction: 'LONG',
        amount: '0',
        token_symbol: 'AXI',
        timeframe: '1m',
      };

      await expect(positionService.createPosition(request)).rejects.toEqual(mockErrorResponse);
    });

    it('应该正确处理网络错误', async () => {
      const networkError = new Error('Network Error');
      vi.mocked(apiClient.post).mockRejectedValue(networkError);

      const request: CreatePositionRequest = {
        symbol: 'BTC/AXI',
        direction: 'LONG',
        amount: '100',
        token_symbol: 'AXI',
        timeframe: '1m',
      };

      await expect(positionService.createPosition(request)).rejects.toThrow('Network Error');
    });
  });

  describe('获取持仓列表', () => {
    it('应该成功获取所有持仓', async () => {
      const mockPositions = [
        {
          id: 1,
          symbol: 'BTC/AXI',
          direction: 'LONG',
          open_price: '45000.00',
          close_price: null,
          amount: '100.00',
          token_symbol: 'AXI',
          timeframe: '15m',
          status: 'ACTIVE',
          created_at: '2025-01-15T10:30:00Z',
          settlement_time: '2025-01-15T10:45:00Z',
          settled_at: null,
          profit_loss: null,
          settlement_trigger: null,
        },
      ];

      // 后端返回格式：{ positions: [...], total: number }
      vi.mocked(apiClient.get).mockResolvedValue({
        positions: mockPositions,
        total: mockPositions.length
      });

      const result = await positionService.getUserPositions();

      expect(result).toEqual(mockPositions);
      expect(apiClient.get).toHaveBeenCalledWith('/positions');
    });

    it('应该支持按状态筛选持仓', async () => {
      const mockPositions = [
        {
          id: 1,
          symbol: 'BTC/AXI',
          direction: 'LONG',
          status: 'ACTIVE',
        },
      ];

      // 后端返回格式：{ positions: [...], total: number }
      vi.mocked(apiClient.get).mockResolvedValue({
        positions: mockPositions,
        total: mockPositions.length
      });

      await positionService.getUserPositions({ status: 'ACTIVE' });

      expect(apiClient.get).toHaveBeenCalledWith('/positions?status=ACTIVE');
    });
  });

  describe('获取持仓详情', () => {
    it('应该成功获取指定持仓详情', async () => {
      const mockPosition = {
        id: 123,
        symbol: 'BTC/AXI',
        direction: 'LONG',
        open_price: '45000.00',
        close_price: '45500.00',
        amount: '100.00',
        token_symbol: 'AXI',
        timeframe: '15m',
        status: 'SETTLED',
        created_at: '2025-01-15T10:30:00Z',
        settlement_time: '2025-01-15T10:45:00Z',
        settled_at: '2025-01-15T10:45:05Z',
        profit_loss: '80.00',
        settlement_trigger: 'CELERY_TASK',
      };

      vi.mocked(apiClient.get).mockResolvedValue(mockPosition);

      const result = await positionService.getPositionById(123);

      expect(result).toEqual(mockPosition);
      expect(apiClient.get).toHaveBeenCalledWith('/positions/123');
    });

    it('应该正确处理持仓不存在错误', async () => {
      const mockErrorResponse = {
        detail: {
          success: false,
          error: {
            code: 'POSITION_005',
            message: '持仓不存在',
            details: null,
          },
        },
      };

      vi.mocked(apiClient.get).mockRejectedValue(mockErrorResponse);

      await expect(positionService.getPositionById(999)).rejects.toEqual(mockErrorResponse);
    });
  });
});

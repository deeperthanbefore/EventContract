/**
 * 汇率服务单元测试
 * 
 * 测试 exchangeRateService 的核心功能
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

// Mock apiClient 模块
vi.mock('./apiClient', () => ({
  apiClient: {
    get: vi.fn(),
  },
}));

import { getUsdtCnyRate } from './exchangeRateService';
import { apiClient } from './apiClient';

describe('exchangeRateService', () => {
  const mockGet = apiClient.get as ReturnType<typeof vi.fn>;

  beforeEach(() => {
    // 清除所有 mock
    vi.clearAllMocks();
    mockGet.mockReset();
    // 清除 console 输出的 mock
    vi.spyOn(console, 'log').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('getUsdtCnyRate', () => {
    it('应该成功获取汇率并返回数值', async () => {
      // 准备测试数据 - apiClient.get 返回的是解包后的 ExchangeRateResponse
      const mockData = {
        rate: '7.25',
        updated_at: '2024-01-15T10:30:00Z',
      };

      // Mock API 调用
      mockGet.mockResolvedValue(mockData);

      // 执行测试
      const rate = await getUsdtCnyRate();

      // 验证结果
      expect(rate).toBe(7.25);
      expect(mockGet).toHaveBeenCalledWith('/exchange-rate/usdt-cny');
      expect(mockGet).toHaveBeenCalledTimes(1);
      expect(console.log).toHaveBeenCalledWith('获取 USDT/CNY 汇率成功: 7.25');
    });

    it('应该在 API 返回失败时使用默认汇率 7.2', async () => {
      // 准备测试数据 - API 返回 null
      mockGet.mockResolvedValue(null);

      // 执行测试
      const rate = await getUsdtCnyRate();

      // 验证结果
      expect(rate).toBe(7.2);
      expect(mockGet).toHaveBeenCalledWith('/exchange-rate/usdt-cny');
      expect(console.warn).toHaveBeenCalledWith('汇率 API 返回数据格式错误，使用默认汇率 7.2');
    });

    it('应该在 API 返回空数据时使用默认汇率 7.2', async () => {
      // 准备测试数据 - 返回对象但没有 rate 字段
      const mockResponse = {
        updated_at: '2024-01-15T10:30:00Z',
      };

      // Mock API 调用
      mockGet.mockResolvedValue(mockResponse);

      // 执行测试
      const rate = await getUsdtCnyRate();

      // 验证结果
      expect(rate).toBe(7.2);
      expect(console.warn).toHaveBeenCalledWith('汇率 API 返回数据格式错误，使用默认汇率 7.2');
    });

    it('应该在网络错误时使用默认汇率 7.2', async () => {
      // Mock API 调用抛出错误
      mockGet.mockRejectedValue(new Error('Network error'));

      // 执行测试
      const rate = await getUsdtCnyRate();

      // 验证结果
      expect(rate).toBe(7.2);
      expect(mockGet).toHaveBeenCalledWith('/exchange-rate/usdt-cny');
      expect(console.error).toHaveBeenCalledWith(
        '获取 USDT/CNY 汇率失败:',
        expect.any(Error)
      );
    });

    it('应该调用正确的 API 端点', async () => {
      // 准备测试数据
      const mockResponse = {
        rate: '7.30',
        updated_at: '2024-01-15T10:30:00Z',
      };

      // Mock API 调用
      mockGet.mockResolvedValue(mockResponse);

      // 执行测试
      await getUsdtCnyRate();

      // 验证 API 端点
      expect(mockGet).toHaveBeenCalledWith('/exchange-rate/usdt-cny');
    });

    it('应该正确解析不同格式的汇率值', async () => {
      // 测试整数格式
      mockGet.mockResolvedValue({
        rate: '7',
        updated_at: '2024-01-15T10:30:00Z',
      });

      let rate = await getUsdtCnyRate();
      expect(rate).toBe(7);

      // 测试小数格式
      mockGet.mockResolvedValue({
        rate: '7.123456',
        updated_at: '2024-01-15T10:30:00Z',
      });

      rate = await getUsdtCnyRate();
      expect(rate).toBeCloseTo(7.123456);
    });

    it('应该在汇率值无效时使用默认汇率', async () => {
      // 准备测试数据 - rate 为空字符串
      const mockResponse = {
        rate: '',
        updated_at: '2024-01-15T10:30:00Z',
      };

      // Mock API 调用
      mockGet.mockResolvedValue(mockResponse);

      // 执行测试
      const rate = await getUsdtCnyRate();

      // 验证结果 - rate 为空字符串时应该使用默认值 7.2
      expect(rate).toBe(7.2);
      expect(console.warn).toHaveBeenCalledWith('汇率 API 返回数据格式错误，使用默认汇率 7.2');
    });
  });
});

/**
 * 市场服务单元测试
 * 
 * 测试 marketService 的核心功能
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

// Mock apiClient 模块
vi.mock('./apiClient', () => ({
  apiClient: {
    get: vi.fn(),
    getToken: vi.fn(),
  },
}));

import { marketService, MarketServiceError } from './marketService';
import type { KlineData } from './marketService';
import { apiClient } from './apiClient';

describe('marketService', () => {
  const mockGet = apiClient.get as ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    mockGet.mockReset();
    vi.spyOn(console, 'log').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('getKlines', () => {
    const mockKlineData: KlineData[] = [
      {
        open_time: 1700000000000,
        open: '50000.00',
        high: '51000.00',
        low: '49000.00',
        close: '50500.00',
        volume: '1000.00',
        close_time: 1700003600000,
        quote_volume: '50000000.00',
        trades: 10000,
        taker_buy_volume: '500.00',
        taker_buy_quote_volume: '25000000.00',
      },
      {
        open_time: 1700003600000,
        open: '50500.00',
        high: '52000.00',
        low: '50000.00',
        close: '51500.00',
        volume: '1200.00',
        close_time: 1700007200000,
        quote_volume: '60000000.00',
        trades: 12000,
        taker_buy_volume: '600.00',
        taker_buy_quote_volume: '30000000.00',
      },
    ];

    it('应该成功获取 K 线数据', async () => {
      // apiClient.get 返回的是 KlineData[]（因为后端 KlineResponse 被 apiClient 解包）
      mockGet.mockResolvedValue(mockKlineData);

      const result = await marketService.getKlines('BTC/AXI', '1h', 100);

      expect(result).toEqual(mockKlineData);
      expect(mockGet).toHaveBeenCalledWith(
        '/market/klines/BTC%2FAXI?interval=1h&limit=100'
      );
    });

    it('应该使用默认参数', async () => {
      mockGet.mockResolvedValue(mockKlineData);

      await marketService.getKlines('ETH/AXI');

      expect(mockGet).toHaveBeenCalledWith(
        '/market/klines/ETH%2FAXI?interval=1h&limit=500'
      );
    });

    it('应该在 API 返回 null 时返回空数组', async () => {
      mockGet.mockResolvedValue(null);

      const result = await marketService.getKlines('BTC/AXI');

      expect(result).toEqual([]);
    });

    it('应该在 API 返回 undefined 时返回空数组', async () => {
      mockGet.mockResolvedValue(undefined);

      const result = await marketService.getKlines('BTC/AXI');

      expect(result).toEqual([]);
    });

    it('应该正确编码包含特殊字符的符号', async () => {
      mockGet.mockResolvedValue([]);

      await marketService.getKlines('BTC/AXI');

      // BTC/AXI 中的 / 应该被编码为 %2F
      expect(mockGet).toHaveBeenCalledWith(
        expect.stringContaining('BTC%2FAXI')
      );
    });
  });

  describe('getChartKlines', () => {
    const mockKlineData: KlineData[] = [
      {
        open_time: 1700000000000,
        open: '50000.00',
        high: '51000.00',
        low: '49000.00',
        close: '50500.00',
        volume: '1000.00',
        close_time: 1700003600000,
        quote_volume: '50000000.00',
        trades: 10000,
        taker_buy_volume: '500.00',
        taker_buy_quote_volume: '25000000.00',
      },
    ];

    it('应该成功获取并转换 K 线数据为图表格式', async () => {
      mockGet.mockResolvedValue(mockKlineData);

      const result = await marketService.getChartKlines('BTC/AXI', '1h', 100);

      expect(result).toHaveLength(1);
      expect(result[0]).toEqual({
        time: 1700000000, // 毫秒转秒
        open: 50000,
        high: 51000,
        low: 49000,
        close: 50500,
        volume: 1000,
      });
    });

    it('应该在 API 返回 null 时返回空数组', async () => {
      // 当 getKlines 返回 null 时，它会被转换为空数组 []
      // 所以 getChartKlines 会收到空数组，不会触发警告
      mockGet.mockResolvedValue(null);

      const result = await marketService.getChartKlines('BTC/AXI');

      expect(result).toEqual([]);
      // 空数组是有效的，不会触发警告
    });

    it('应该在 API 返回 undefined 时返回空数组', async () => {
      mockGet.mockResolvedValue(undefined);

      const result = await marketService.getChartKlines('BTC/AXI');

      expect(result).toEqual([]);
    });

    it('应该在 API 返回非数组时返回空数组', async () => {
      mockGet.mockResolvedValue({ invalid: 'data' });

      const result = await marketService.getChartKlines('BTC/AXI');

      expect(result).toEqual([]);
      expect(console.warn).toHaveBeenCalled();
    });

    it('应该正确转换多条 K 线数据', async () => {
      const multipleKlines: KlineData[] = [
        {
          open_time: 1700000000000,
          open: '50000.00',
          high: '51000.00',
          low: '49000.00',
          close: '50500.00',
          volume: '1000.00',
          close_time: 1700003600000,
          quote_volume: '50000000.00',
          trades: 10000,
          taker_buy_volume: '500.00',
          taker_buy_quote_volume: '25000000.00',
        },
        {
          open_time: 1700003600000,
          open: '50500.00',
          high: '52000.00',
          low: '50000.00',
          close: '51500.00',
          volume: '1200.00',
          close_time: 1700007200000,
          quote_volume: '60000000.00',
          trades: 12000,
          taker_buy_volume: '600.00',
          taker_buy_quote_volume: '30000000.00',
        },
      ];

      mockGet.mockResolvedValue(multipleKlines);

      const result = await marketService.getChartKlines('BTC/AXI');

      expect(result).toHaveLength(2);
      expect(result[0].time).toBe(1700000000);
      expect(result[1].time).toBe(1700003600);
    });
  });

  describe('isValidSymbol', () => {
    it('应该验证有效的平台符号', () => {
      expect(marketService.isValidSymbol('BTC/AXI')).toBe(true);
      expect(marketService.isValidSymbol('ETH/AXI')).toBe(true);
      expect(marketService.isValidSymbol('DOGE/AXI')).toBe(true);
    });

    it('应该拒绝无效的符号格式', () => {
      expect(marketService.isValidSymbol('BTCUSDT')).toBe(false);
      expect(marketService.isValidSymbol('BTC-AXI')).toBe(false);
      expect(marketService.isValidSymbol('BTC/USDT')).toBe(false);
      expect(marketService.isValidSymbol('')).toBe(false);
      expect(marketService.isValidSymbol('BTC')).toBe(false);
    });

    it('应该拒绝非 AXI 报价货币', () => {
      expect(marketService.isValidSymbol('BTC/USDT')).toBe(false);
      expect(marketService.isValidSymbol('BTC/USD')).toBe(false);
    });

    it('应该拒绝基础货币长度不符合要求的符号', () => {
      expect(marketService.isValidSymbol('B/AXI')).toBe(false); // 太短
      expect(marketService.isValidSymbol('VERYLONGCOIN/AXI')).toBe(false); // 太长
    });

    it('应该处理 null 和 undefined', () => {
      expect(marketService.isValidSymbol(null as unknown as string)).toBe(false);
      expect(marketService.isValidSymbol(undefined as unknown as string)).toBe(false);
    });
  });

  describe('toPlatformSymbol', () => {
    it('应该将币安符号转换为平台符号', () => {
      expect(marketService.toPlatformSymbol('BTCUSDT')).toBe('BTC/AXI');
      expect(marketService.toPlatformSymbol('ETHUSDT')).toBe('ETH/AXI');
      expect(marketService.toPlatformSymbol('DOGEUSDT')).toBe('DOGE/AXI');
    });

    it('应该返回非 USDT 结尾的符号原样', () => {
      expect(marketService.toPlatformSymbol('BTCETH')).toBe('BTCETH');
      expect(marketService.toPlatformSymbol('BTC/AXI')).toBe('BTC/AXI');
    });

    it('应该处理空值', () => {
      expect(marketService.toPlatformSymbol('')).toBe('');
      expect(marketService.toPlatformSymbol(null as unknown as string)).toBe(null);
    });
  });

  describe('toBinanceSymbol', () => {
    it('应该将平台符号转换为币安符号', () => {
      expect(marketService.toBinanceSymbol('BTC/AXI')).toBe('BTCUSDT');
      expect(marketService.toBinanceSymbol('ETH/AXI')).toBe('ETHUSDT');
      expect(marketService.toBinanceSymbol('DOGE/AXI')).toBe('DOGEUSDT');
    });

    it('应该返回不包含 / 的符号原样', () => {
      expect(marketService.toBinanceSymbol('BTCUSDT')).toBe('BTCUSDT');
    });

    it('应该处理非 AXI 报价货币', () => {
      expect(marketService.toBinanceSymbol('BTC/USDT')).toBe('BTCUSDT');
    });

    it('应该处理空值', () => {
      expect(marketService.toBinanceSymbol('')).toBe('');
      expect(marketService.toBinanceSymbol(null as unknown as string)).toBe(null);
    });
  });

  describe('MarketServiceError', () => {
    it('应该正确创建错误实例', () => {
      const error = new MarketServiceError('TEST_CODE', 'Test message', { detail: 'test' });

      expect(error.name).toBe('MarketServiceError');
      expect(error.code).toBe('TEST_CODE');
      expect(error.message).toBe('Test message');
      expect(error.details).toEqual({ detail: 'test' });
    });

    it('应该继承 Error 类', () => {
      const error = new MarketServiceError('CODE', 'Message');

      expect(error instanceof Error).toBe(true);
      expect(error instanceof MarketServiceError).toBe(true);
    });
  });
});

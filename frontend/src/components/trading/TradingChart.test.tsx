/**
 * TradingChart 组件单元测试
 * 
 * 测试需求：
 * - 8.1: K 线图表组件的周期选择器仅显示 1m 选项
 * - 8.2: 移除其他周期选项（如 5m、15m、1h 等）
 * - 8.3: 默认使用 1m 周期加载数据
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import TradingChart from './TradingChart';

// Mock lightweight-charts
vi.mock('lightweight-charts', () => ({
  createChart: vi.fn(() => ({
    addCandlestickSeries: vi.fn(() => ({
      setData: vi.fn(),
      update: vi.fn(),
      applyOptions: vi.fn(),
    })),
    addHistogramSeries: vi.fn(() => ({
      setData: vi.fn(),
      update: vi.fn(),
    })),
    addLineSeries: vi.fn(() => ({
      setData: vi.fn(),
    })),
    priceScale: vi.fn(() => ({
      applyOptions: vi.fn(),
    })),
    timeScale: vi.fn(() => ({
      fitContent: vi.fn(),
      scrollToRealTime: vi.fn(),
    })),
    applyOptions: vi.fn(),
    remove: vi.fn(),
  })),
}));

// Mock marketService
vi.mock('../../services/marketService', () => ({
  marketService: {
    getChartKlines: vi.fn().mockResolvedValue([
      {
        time: 1700000000,
        open: 50000,
        high: 51000,
        low: 49000,
        close: 50500,
        volume: 1000,
      },
    ]),
  },
}));

// Mock lodash debounce
vi.mock('lodash', () => ({
  debounce: (fn: Function) => {
    const debouncedFn = fn;
    (debouncedFn as any).cancel = vi.fn();
    return debouncedFn;
  },
}));

// Mock errorHandler
vi.mock('../../utils/errorHandler', () => ({
  formatErrorForDisplay: vi.fn((err) => err?.message || 'Unknown error'),
}));

// Mock chartHelpers
vi.mock('../../utils/chartHelpers', () => ({
  calculateSMA: vi.fn(() => []),
  getKlineLimitByInterval: vi.fn(() => 500),
  calculatePricePrecision: vi.fn(() => 2),
}));

// Mock trading constants
vi.mock('../../constants/trading', () => ({
  CHART_COLORS: {
    backgroundColor: '#0f172a',
    textColor: '#94a3b8',
    gridColor: '#1e293b',
    crosshairColor: '#475569',
    borderColor: '#334155',
    upColor: '#22c55e',
    downColor: '#ef4444',
    volumeUpColor: '#22c55e40',
    volumeDownColor: '#ef444440',
    ma5Color: '#a855f7',
    ma10Color: '#eab308',
    ma20Color: '#06b6d4',
  },
}));

describe('TradingChart', () => {
  const defaultProps = {
    symbol: 'BTC/AXI',
    interval: '1m',
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe('周期选择器 (Requirements 8.1, 8.2)', () => {
    it('应该仅显示 1m 周期选项', () => {
      render(<TradingChart {...defaultProps} />);
      
      // 应该存在 1m 按钮
      const oneMinuteButton = screen.getByRole('button', { name: '1m' });
      expect(oneMinuteButton).toBeInTheDocument();
    });

    it('不应该显示其他周期选项（5m, 15m, 1h, 4h, 1d, 1w）', () => {
      render(<TradingChart {...defaultProps} />);
      
      // 不应该存在其他周期按钮
      expect(screen.queryByRole('button', { name: '5m' })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: '15m' })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: '1h' })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: '4h' })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: '1d' })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: '1w' })).not.toBeInTheDocument();
    });

    it('周期选择器应该只有一个按钮', () => {
      render(<TradingChart {...defaultProps} />);
      
      // 获取周期选择器容器内的所有按钮
      const buttons = screen.getAllByRole('button');
      // 过滤出周期选择器的按钮（排除重试按钮等）
      const intervalButtons = buttons.filter(btn => 
        btn.textContent === '1m' || 
        btn.textContent === '5m' || 
        btn.textContent === '15m' || 
        btn.textContent === '1h' || 
        btn.textContent === '4h' || 
        btn.textContent === '1d' || 
        btn.textContent === '1w'
      );
      
      expect(intervalButtons).toHaveLength(1);
      expect(intervalButtons[0].textContent).toBe('1m');
    });
  });

  describe('默认周期 (Requirement 8.3)', () => {
    it('当 interval 为 1m 时，1m 按钮应该显示为选中状态', () => {
      render(<TradingChart {...defaultProps} interval="1m" />);
      
      const oneMinuteButton = screen.getByRole('button', { name: '1m' });
      // 选中状态的按钮应该有 bg-slate-700 类
      expect(oneMinuteButton).toHaveClass('bg-slate-700');
    });

    it('组件应该使用传入的 interval 属性', () => {
      const onIntervalChange = vi.fn();
      render(
        <TradingChart 
          {...defaultProps} 
          interval="1m" 
          onIntervalChange={onIntervalChange} 
        />
      );
      
      // 1m 按钮应该存在且为选中状态
      const oneMinuteButton = screen.getByRole('button', { name: '1m' });
      expect(oneMinuteButton).toBeInTheDocument();
      expect(oneMinuteButton).toHaveClass('bg-slate-700');
    });
  });

  describe('组件渲染', () => {
    it('应该正确渲染图表容器', () => {
      const { container } = render(<TradingChart {...defaultProps} />);
      
      // 应该有图表容器
      const chartContainer = container.querySelector('.h-80');
      expect(chartContainer).toBeInTheDocument();
    });

    it('应该显示加载状态', () => {
      render(<TradingChart {...defaultProps} />);
      
      // 初始应该显示加载状态
      expect(screen.getByText('加载图表数据...')).toBeInTheDocument();
    });
  });
});

/**
 * PositionModal 集成测试
 * 
 * 测试前端组件与后端 API 的集成，确保数据格式正确
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PositionModal from './PositionModal';
import { PositionContext } from '../../contexts/PositionContext';
import type { PositionContextValue } from '../../contexts/PositionContext';

// Mock assetService
vi.mock('../../services/assetService', () => ({
  assetService: {
    getUserAssets: vi.fn().mockResolvedValue({
      total_balance_usdt: '1000.00',
      assets: [
        {
          chain_id: 0,
          token_symbol: 'AXI',
          token_address: null,
          available_balance: '1000.00',
          balance: '1000.00',
          frozen_balance: '0.00',
          balance_usdt: '1000.00',
          icon: '',
          current_price: 1.0,
          price_change_24h: 0,
        },
      ],
    }),
  },
}));

describe('PositionModal Integration Tests', () => {
  const mockOnClose = vi.fn();
  const mockOnSuccess = vi.fn();
  const mockCreatePosition = vi.fn();

  const mockContextValue: PositionContextValue = {
    positions: [],
    activePositions: [],
    historyPositions: [],
    isLoading: false,
    error: null,
    createPosition: mockCreatePosition,
    refreshPositions: vi.fn(),
    clearError: vi.fn(),
    pollPositionSettlement: vi.fn(),
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('应该使用平台符号格式调用后端 API', async () => {
    mockCreatePosition.mockResolvedValue({
      id: 1,
      symbol: 'BTC/AXI',
      direction: 'LONG',
      amount: '100.00',
    });

    render(
      <PositionContext.Provider value={mockContextValue}>
        <PositionModal
          isOpen={true}
          onClose={mockOnClose}
          direction="LONG"
          symbol="BTCAXI"  // 平台格式（无斜杠）
          displaySymbol="BTC/AXI"  // 显示格式（用于 API 和 UI）
          currentTimeframe="15m"
          onSuccess={mockOnSuccess}
        />
      </PositionContext.Provider>
    );

    // 等待余额加载
    await waitFor(() => {
      expect(screen.getByText(/1000.00 AXI/)).toBeInTheDocument();
    });

    // 输入持仓金额
    const amountInput = screen.getByPlaceholderText('请输入持仓金额');
    await userEvent.type(amountInput, '100');

    // 点击确认按钮
    const submitButton = screen.getByText('确认创建');
    await userEvent.click(submitButton);

    // 验证调用了正确的 API（使用 displaySymbol 作为后端符号，默认 1m 时间周期）
    await waitFor(() => {
      expect(mockCreatePosition).toHaveBeenCalledWith({
        symbol: 'BTC/AXI',  // 使用平台符号格式
        direction: 'LONG',
        amount: '100',
        token_symbol: 'AXI',
        timeframe: '1m',  // 默认使用 1m 时间周期
      });
    });
  });

  it('应该在 UI 中显示正确的交易对名称', async () => {
    render(
      <PositionContext.Provider value={mockContextValue}>
        <PositionModal
          isOpen={true}
          onClose={mockOnClose}
          direction="LONG"
          symbol="BTCAXI"  // 平台格式（无斜杠）
          displaySymbol="BTC/AXI"  // 显示格式（用于 UI 和 API）
          currentTimeframe="15m"
          onSuccess={mockOnSuccess}
        />
      </PositionContext.Provider>
    );

    // 验证标题显示的是 displaySymbol
    expect(screen.getByText(/看涨 - BTC\/AXI/)).toBeInTheDocument();
  });

  it('应该正确处理多个交易对', async () => {
    const testCases = [
      { symbol: 'BTCAXI', displaySymbol: 'BTC/AXI', expected: 'BTC/AXI' },
      { symbol: 'ETHAXI', displaySymbol: 'ETH/AXI', expected: 'ETH/AXI' },
      { symbol: 'BNBAXI', displaySymbol: 'BNB/AXI', expected: 'BNB/AXI' },
    ];

    for (const testCase of testCases) {
      mockCreatePosition.mockResolvedValue({
        id: 1,
        symbol: testCase.expected,
      });

      const { unmount } = render(
        <PositionContext.Provider value={mockContextValue}>
          <PositionModal
            isOpen={true}
            onClose={mockOnClose}
            direction="LONG"
            symbol={testCase.symbol}
            displaySymbol={testCase.displaySymbol}
            currentTimeframe="15m"
            onSuccess={mockOnSuccess}
          />
        </PositionContext.Provider>
      );

      // 等待余额加载
      await waitFor(() => {
        expect(screen.getByText(/1000.00 AXI/)).toBeInTheDocument();
      });

      // 输入金额并提交
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '10');
      
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);

      // 验证调用了正确的格式（使用 displaySymbol 作为后端符号）
      await waitFor(() => {
        expect(mockCreatePosition).toHaveBeenCalledWith(
          expect.objectContaining({
            symbol: testCase.expected,
          })
        );
      });

      unmount();
      vi.clearAllMocks();
    }
  });
});

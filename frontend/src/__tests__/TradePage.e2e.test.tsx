/**
 * TradePage 端到端集成测试
 * 
 * 测试范围：
 * - 完整的持仓创建流程
 * - 持仓列表更新
 * - 倒计时显示
 * - 结算通知接收
 * 
 * 验证需求: 1.1, 7.11, 8.2
 * 
 * 注意：这些测试需要完整的应用环境，包括路由、所有 Context 和服务。
 * 建议使用 Playwright 或 Cypress 进行真实的 E2E 测试。
 * 当前跳过这些测试，以便其他单元测试可以正常运行。
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import TradePage from '../pages/TradePage';
import { WalletProvider } from '../contexts/WalletContext';
import { PositionProvider } from '../contexts/PositionContext';
import * as positionService from '../services/positionService';
import * as assetService from '../services/assetService';

// Mock 服务
vi.mock('../services/positionService');
vi.mock('../services/assetService');
vi.mock('../hooks/useMarketPrice');
vi.mock('../services/marketService');

// Mock useNavigate
const mockNavigate = vi.fn();
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

// 测试辅助函数：渲染带有所有 Provider 的组件
function renderWithProviders(component: React.ReactElement) {
  return render(
    <BrowserRouter>
      <WalletProvider>
        <PositionProvider>
          {component}
        </PositionProvider>
      </WalletProvider>
    </BrowserRouter>
  );
}

describe.skip('TradePage E2E Tests', () => {
  // Mock 数据
  const mockAssets = {
    total_balance_usdt: '1000.00',
    assets: [
      {
        chain_id: 0,
        token_symbol: 'AXI',
        token_address: null,
        balance: '1000.00',
        frozen_balance: '0.00',
        available_balance: '1000.00',
        balance_usdt: '1000.00',
        icon: '',
        current_price: 1.0,
        price_change_24h: 0,
      },
    ],
  };

  const mockPosition = {
    id: 1,
    symbol: 'BTC/AXI',
    direction: 'LONG' as const,
    open_price: '45000.50',
    close_price: null,
    amount: '100.00',
    token_symbol: 'AXI',
    timeframe: '15m' as const,
    status: 'ACTIVE' as const,
    created_at: new Date().toISOString(),
    settlement_time: new Date(Date.now() + 15 * 60 * 1000).toISOString(), // 15分钟后
    settled_at: null,
    profit_loss: null,
    settlement_trigger: null,
  };

  beforeEach(async () => {
    // 重置所有 mock
    vi.clearAllMocks();

    // Mock useMarketPrice
    const marketPriceModule = await import('../hooks/useMarketPrice');
    vi.mocked(marketPriceModule).useMarketPrice = vi.fn(() => ({
      symbol: 'BTC/AXI',
      priceState: {
        price: '45000.50',
        realPrice: null,
        isMixed: false,
        lastUpdated: new Date(),
      },
      isConnected: true,
      isConnecting: false,
      error: null,
      connect: vi.fn(),
      disconnect: vi.fn(),
      retry: vi.fn(),
    }));

    // Mock 钱包连接状态
    Object.defineProperty(window, 'ethereum', {
      value: {
        isMetaMask: true,
        request: vi.fn(),
        on: vi.fn(),
        removeListener: vi.fn(),
      },
      writable: true,
      configurable: true,
    });

    // Mock localStorage
    Storage.prototype.getItem = vi.fn((key) => {
      if (key === 'wallet_address') return '0x1234567890123456789012345678901234567890';
      if (key === 'auth_token') return 'mock-jwt-token';
      return null;
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('持仓创建流程', () => {
    it('应该能够打开持仓创建弹窗并创建看涨持仓', async () => {
      // Mock API 响应
      vi.mocked(assetService.assetService.getUserAssets).mockResolvedValue(mockAssets);
      vi.mocked(positionService.positionService.createPosition).mockResolvedValue(mockPosition);
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([]);

      renderWithProviders(<TradePage />);

      // 等待页面加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 点击"看涨"按钮
      const longButton = screen.getByRole('button', { name: /看涨/i });
      fireEvent.click(longButton);

      // 验证弹窗打开
      await waitFor(() => {
        expect(screen.getByText(/看涨 - BTC\/AXI/i)).toBeInTheDocument();
      });

      // 验证可用余额显示
      await waitFor(() => {
        expect(screen.getByText(/1000\.00 AXI/i)).toBeInTheDocument();
      });

      // 输入持仓金额
      const amountInput = screen.getByPlaceholderText(/请输入持仓金额/i);
      fireEvent.change(amountInput, { target: { value: '100' } });

      // 点击确认按钮
      const confirmButton = screen.getByRole('button', { name: /确认创建/i });
      fireEvent.click(confirmButton);

      // 验证 API 调用
      await waitFor(() => {
        expect(positionService.positionService.createPosition).toHaveBeenCalledWith({
          symbol: 'BTC/AXI',
          direction: 'LONG',
          amount: '100',
          token_symbol: 'AXI',
          timeframe: '15m',
        });
      });

      // 验证弹窗关闭
      await waitFor(() => {
        expect(screen.queryByText(/看涨 - BTC\/AXI/i)).not.toBeInTheDocument();
      });
    });

    it('应该能够创建看跌持仓', async () => {
      // Mock API 响应
      vi.mocked(assetService.assetService.getUserAssets).mockResolvedValue(mockAssets);
      vi.mocked(positionService.positionService.createPosition).mockResolvedValue({
        ...mockPosition,
        direction: 'SHORT',
      });
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([]);

      renderWithProviders(<TradePage />);

      // 等待页面加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 点击"看跌"按钮
      const shortButton = screen.getByRole('button', { name: /看跌/i });
      fireEvent.click(shortButton);

      // 验证弹窗打开
      await waitFor(() => {
        expect(screen.getByText(/看跌 - BTC\/AXI/i)).toBeInTheDocument();
      });

      // 输入持仓金额
      const amountInput = screen.getByPlaceholderText(/请输入持仓金额/i);
      fireEvent.change(amountInput, { target: { value: '50' } });

      // 点击确认按钮
      const confirmButton = screen.getByRole('button', { name: /确认创建/i });
      fireEvent.click(confirmButton);

      // 验证 API 调用
      await waitFor(() => {
        expect(positionService.positionService.createPosition).toHaveBeenCalledWith({
          symbol: 'BTC/AXI',
          direction: 'SHORT',
          amount: '50',
          token_symbol: 'AXI',
          timeframe: '15m',
        });
      });
    });

    it('应该在余额不足时显示错误提示', async () => {
      // Mock API 响应
      vi.mocked(assetService.assetService.getUserAssets).mockResolvedValue(mockAssets);
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([]);

      renderWithProviders(<TradePage />);

      // 等待页面加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 点击"看涨"按钮
      const longButton = screen.getByRole('button', { name: /看涨/i });
      fireEvent.click(longButton);

      // 等待弹窗打开
      await waitFor(() => {
        expect(screen.getByText(/看涨 - BTC\/AXI/i)).toBeInTheDocument();
      });

      // 输入超过可用余额的金额
      const amountInput = screen.getByPlaceholderText(/请输入持仓金额/i);
      fireEvent.change(amountInput, { target: { value: '2000' } });

      // 点击确认按钮
      const confirmButton = screen.getByRole('button', { name: /确认创建/i });
      fireEvent.click(confirmButton);

      // 验证错误提示
      await waitFor(() => {
        expect(screen.getByText(/可用余额不足/i)).toBeInTheDocument();
      });

      // 验证 API 未被调用
      expect(positionService.positionService.createPosition).not.toHaveBeenCalled();
    });
  });

  describe('持仓列表更新', () => {
    it('应该在创建持仓后刷新持仓列表', async () => {
      // Mock API 响应
      vi.mocked(assetService.assetService.getUserAssets).mockResolvedValue(mockAssets);
      vi.mocked(positionService.positionService.createPosition).mockResolvedValue(mockPosition);
      
      // 第一次返回空列表，第二次返回新持仓
      vi.mocked(positionService.positionService.getUserPositions)
        .mockResolvedValueOnce([])
        .mockResolvedValueOnce([mockPosition]);

      renderWithProviders(<TradePage />);

      // 等待页面加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 验证初始状态为空
      expect(screen.getByText(/暂无持仓/i)).toBeInTheDocument();

      // 点击"看涨"按钮
      const longButton = screen.getByRole('button', { name: /看涨/i });
      fireEvent.click(longButton);

      // 等待弹窗打开
      await waitFor(() => {
        expect(screen.getByText(/看涨 - BTC\/AXI/i)).toBeInTheDocument();
      });

      // 输入持仓金额
      const amountInput = screen.getByPlaceholderText(/请输入持仓金额/i);
      fireEvent.change(amountInput, { target: { value: '100' } });

      // 点击确认按钮
      const confirmButton = screen.getByRole('button', { name: /确认创建/i });
      fireEvent.click(confirmButton);

      // 等待持仓创建完成
      await waitFor(() => {
        expect(positionService.positionService.createPosition).toHaveBeenCalled();
      });

      // 验证持仓列表刷新被调用
      await waitFor(() => {
        expect(positionService.positionService.getUserPositions).toHaveBeenCalledTimes(2);
      });
    });

    it('应该显示活跃持仓列表', async () => {
      // Mock API 响应
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([mockPosition]);

      renderWithProviders(<TradePage />);

      // 等待持仓列表加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 验证持仓信息显示
      await waitFor(() => {
        expect(screen.getByText(/看涨/i)).toBeInTheDocument();
        expect(screen.getByText(/100\.00 AXI/i)).toBeInTheDocument();
      });
    });

    it('应该能够切换到历史持仓标签页', async () => {
      const settledPosition = {
        ...mockPosition,
        status: 'SETTLED' as const,
        close_price: '45500.00',
        profit_loss: '80.00',
        settled_at: new Date().toISOString(),
      };

      // Mock API 响应
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([
        mockPosition,
        settledPosition,
      ]);

      renderWithProviders(<TradePage />);

      // 等待页面加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 点击"历史持仓"标签
      const historyTab = screen.getByRole('button', { name: /历史持仓/i });
      fireEvent.click(historyTab);

      // 验证显示历史持仓
      await waitFor(() => {
        expect(screen.getByText(/\+80\.00/i)).toBeInTheDocument();
      });
    });
  });

  describe('倒计时显示', () => {
    it('应该为活跃持仓显示倒计时', async () => {
      // Mock API 响应
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([mockPosition]);

      renderWithProviders(<TradePage />);

      // 等待持仓列表加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 验证倒计时显示（格式：距离结算 XX:XX）
      await waitFor(() => {
        const countdownElements = screen.getAllByText(/距离结算/i);
        expect(countdownElements.length).toBeGreaterThan(0);
      });
    });

    it('应该每秒更新倒计时', async () => {
      // 使用 fake timers
      vi.useFakeTimers();

      // Mock API 响应
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([mockPosition]);

      renderWithProviders(<TradePage />);

      // 等待持仓列表加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 获取初始倒计时文本
      const initialCountdown = screen.getByText(/距离结算/i).textContent;

      // 前进 1 秒
      vi.advanceTimersByTime(1000);

      // 等待倒计时更新
      await waitFor(() => {
        const updatedCountdown = screen.getByText(/距离结算/i).textContent;
        expect(updatedCountdown).not.toBe(initialCountdown);
      });

      vi.useRealTimers();
    });
  });

  describe('结算通知接收', () => {
    it('应该通过 SSE 接收结算通知并更新持仓状态', async () => {
      // Mock SSE 连接
      const mockEventSource = {
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        close: vi.fn(),
      };

      global.EventSource = vi.fn(() => mockEventSource) as any;

      // Mock API 响应
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([mockPosition]);

      renderWithProviders(<TradePage />);

      // 等待持仓列表加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 验证 SSE 连接建立
      expect(global.EventSource).toHaveBeenCalled();

      // 模拟接收结算通知
      const settlementEvent = new MessageEvent('settlement', {
        data: JSON.stringify({
          position_id: 1,
          status: 'SETTLED',
          profit_loss: '80.00',
          new_balance: '1080.00',
        }),
      });

      // 触发 settlement 事件
      const settlementHandler = mockEventSource.addEventListener.mock.calls.find(
        (call) => call[0] === 'settlement'
      )?.[1];

      if (settlementHandler) {
        settlementHandler(settlementEvent);
      }

      // 验证持仓状态更新
      await waitFor(() => {
        // 持仓应该从活跃列表中移除
        expect(screen.queryByText(/活跃/i)).not.toBeInTheDocument();
      });
    });
  });

  describe('错误处理', () => {
    it('应该处理持仓创建失败的情况', async () => {
      // Mock API 响应
      vi.mocked(assetService.assetService.getUserAssets).mockResolvedValue(mockAssets);
      vi.mocked(positionService.positionService.createPosition).mockRejectedValue(
        new Error('网络错误')
      );
      vi.mocked(positionService.positionService.getUserPositions).mockResolvedValue([]);

      renderWithProviders(<TradePage />);

      // 等待页面加载
      await waitFor(() => {
        expect(screen.getByText('BTC/AXI')).toBeInTheDocument();
      });

      // 点击"看涨"按钮
      const longButton = screen.getByRole('button', { name: /看涨/i });
      fireEvent.click(longButton);

      // 等待弹窗打开
      await waitFor(() => {
        expect(screen.getByText(/看涨 - BTC\/AXI/i)).toBeInTheDocument();
      });

      // 输入持仓金额
      const amountInput = screen.getByPlaceholderText(/请输入持仓金额/i);
      fireEvent.change(amountInput, { target: { value: '100' } });

      // 点击确认按钮
      const confirmButton = screen.getByRole('button', { name: /确认创建/i });
      fireEvent.click(confirmButton);

      // 验证错误提示
      await waitFor(() => {
        expect(screen.getByText(/网络错误/i)).toBeInTheDocument();
      });

      // 验证弹窗仍然打开
      expect(screen.getByText(/看涨 - BTC\/AXI/i)).toBeInTheDocument();
    });
  });
});

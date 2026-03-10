/**
 * PositionModal 组件单元测试
 * 
 * 测试需求：
 * - 7.8: 余额不足提示
 * - 7.9: 输入验证和创建持仓流程
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PositionModal from './PositionModal';
import { PositionContext } from '../../contexts/PositionContext';
import type { PositionContextValue } from '../../contexts/PositionContext';
import { assetService } from '../../services/assetService';
import type { UserAssets } from '../../types/asset';

// Mock assetService
vi.mock('../../services/assetService', () => ({
  assetService: {
    getUserAssets: vi.fn(),
  },
}));

// Mock 数据
const mockAxiBalance: UserAssets = {
  total_balance_usdt: '1000.00',
  assets: [
    {
      chain_id: 0,
      token_symbol: 'AXI',
      token_address: null,
      balance: '1000.00',
      frozen_balance: '200.00',
      available_balance: '800.00',
      balance_usdt: '1000.00',
      icon: '',
      current_price: 1.0,
      price_change_24h: 0,
    },
  ],
};

// Mock PositionContext
const mockCreatePosition = vi.fn();
const mockPositionContextValue: PositionContextValue = {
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

// 测试辅助函数：渲染带有 Context 的组件
const renderWithContext = (ui: React.ReactElement, contextValue = mockPositionContextValue) => {
  return render(
    <PositionContext.Provider value={contextValue}>
      {ui}
    </PositionContext.Provider>
  );
};

describe('PositionModal', () => {
  const defaultProps = {
    isOpen: true,
    onClose: vi.fn(),
    direction: 'LONG' as const,
    symbol: 'BTCAXI',  // 平台格式（无斜杠）
    displaySymbol: 'BTC/AXI',  // 显示格式
    currentTimeframe: '15m' as const,
    onSuccess: vi.fn(),
  };

  beforeEach(() => {
    vi.clearAllMocks();
    // 默认返回正常余额
    vi.mocked(assetService.getUserAssets).mockResolvedValue(mockAxiBalance);
  });

  describe('弹窗显示和隐藏', () => {
    it('当 isOpen 为 true 时应该显示弹窗', () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      expect(screen.getByText(/看涨 - BTC\/AXI/)).toBeInTheDocument();
    });

    it('当 isOpen 为 false 时不应该显示弹窗', () => {
      renderWithContext(<PositionModal {...defaultProps} isOpen={false} />);
      
      expect(screen.queryByText(/看涨 - BTC\/AXI/)).not.toBeInTheDocument();
    });

    it('点击关闭按钮应该调用 onClose', async () => {
      const onClose = vi.fn();
      renderWithContext(<PositionModal {...defaultProps} onClose={onClose} />);
      
      const closeButton = screen.getByLabelText('关闭');
      await userEvent.click(closeButton);
      
      expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('点击背景遮罩应该调用 onClose', async () => {
      const onClose = vi.fn();
      const { container } = renderWithContext(<PositionModal {...defaultProps} onClose={onClose} />);
      
      // 找到背景遮罩（第一个 fixed 元素）
      const backdrop = container.querySelector('.fixed.inset-0.bg-black\\/50');
      expect(backdrop).toBeInTheDocument();
      
      if (backdrop) {
        await userEvent.click(backdrop);
        expect(onClose).toHaveBeenCalledTimes(1);
      }
    });

    it('按 ESC 键应该调用 onClose', async () => {
      const onClose = vi.fn();
      renderWithContext(<PositionModal {...defaultProps} onClose={onClose} />);
      
      fireEvent.keyDown(document, { key: 'Escape' });
      
      expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('提交中时按钮应该显示加载状态', async () => {
      mockCreatePosition.mockImplementation(() => new Promise(() => {})); // 永不 resolve
      
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      // 输入金额并提交
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '100');
      
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      // 等待提交状态
      await waitFor(() => {
        expect(screen.getByText('创建中...')).toBeInTheDocument();
      });
      
      // 验证按钮被禁用
      expect(submitButton).toBeDisabled();
    });
  });

  describe('余额显示', () => {
    it('应该显示可用余额', async () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
    });

    it('余额加载中应该显示加载状态', () => {
      vi.mocked(assetService.getUserAssets).mockImplementation(
        () => new Promise(() => {}) // 永不 resolve
      );
      
      renderWithContext(<PositionModal {...defaultProps} />);
      
      // 查找加载动画元素
      const loadingElement = document.querySelector('.animate-pulse');
      expect(loadingElement).toBeInTheDocument();
    });

    it('余额获取失败应该显示错误信息', async () => {
      vi.mocked(assetService.getUserAssets).mockRejectedValue(new Error('网络错误'));
      
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('获取余额失败，请重试')).toBeInTheDocument();
      });
    });
  });

  describe('输入验证', () => {
    it('空金额应该显示错误提示', async () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      expect(screen.getByText('请输入持仓金额')).toBeInTheDocument();
    });

    it('非法字符应该被过滤', async () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const amountInput = screen.getByPlaceholderText('请输入持仓金额') as HTMLInputElement;
      
      // 尝试输入负号和其他非法字符
      await userEvent.type(amountInput, '-100abc');
      
      // 负号和字母应该被过滤，只保留数字
      expect(amountInput.value).toBe('100');
    });

    it('零金额应该显示错误提示', async () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '0');
      
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      expect(screen.getByText('持仓金额必须大于 0')).toBeInTheDocument();
    });

    it('只允许输入数字和小数点', async () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const amountInput = screen.getByPlaceholderText('请输入持仓金额') as HTMLInputElement;
      
      // 尝试输入字母
      await userEvent.type(amountInput, 'abc');
      expect(amountInput.value).toBe('');
      
      // 输入有效数字
      await userEvent.type(amountInput, '123.45');
      expect(amountInput.value).toBe('123.45');
    });
  });

  describe('余额不足提示 (需求 7.8)', () => {
    it('金额超过可用余额应该显示余额不足提示', async () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '1000');
      
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      expect(screen.getByText(/可用余额不足/)).toBeInTheDocument();
      expect(screen.getByText(/可用: 800.00 AXI/)).toBeInTheDocument();
    });

    it('点击"最大"按钮应该填充可用余额', async () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const maxButton = screen.getByText('最大');
      await userEvent.click(maxButton);
      
      const amountInput = screen.getByPlaceholderText('请输入持仓金额') as HTMLInputElement;
      expect(amountInput.value).toBe('800.00');
    });
  });

  describe('时间周期选择', () => {
    it('应该默认选中 1m 时间周期', () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      const minuteButton = screen.getByText('1m');
      expect(minuteButton).toHaveClass('bg-indigo-600');
    });

    it('应该只显示 1m 时间周期选项', () => {
      renderWithContext(<PositionModal {...defaultProps} />);
      
      expect(screen.getByText('1m')).toBeInTheDocument();
      expect(screen.queryByText('15m')).not.toBeInTheDocument();
      expect(screen.queryByText('1h')).not.toBeInTheDocument();
      expect(screen.queryByText('4h')).not.toBeInTheDocument();
      expect(screen.queryByText('1d')).not.toBeInTheDocument();
      expect(screen.queryByText('1w')).not.toBeInTheDocument();
    });
  });

  describe('创建持仓流程 (需求 7.9)', () => {
    it('无效交易对应该显示错误信息 (需求 9.2)', async () => {
      // 模拟后端返回无效交易对错误
      // 注意：PositionContext 会将错误转换为 Error 对象
      const errorMessage = '无效的交易对符号: Failed to fetch price for BTC/AXI';
      mockCreatePosition.mockRejectedValue(new Error(errorMessage));
      
      renderWithContext(
        <PositionModal {...defaultProps} symbol="BTC/AXI" />
      );
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      // 输入金额
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '10');
      
      // 提交表单
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      // 验证调用参数（默认使用 1m 时间周期）
      await waitFor(() => {
        expect(mockCreatePosition).toHaveBeenCalledWith({
          symbol: 'BTC/AXI',
          direction: 'LONG',
          amount: '10',
          token_symbol: 'AXI',
          timeframe: '1m',
        });
      });
      
      // 验证显示错误信息
      await waitFor(() => {
        expect(screen.getByText(errorMessage)).toBeInTheDocument();
      });
    });

    it('成功创建持仓应该关闭弹窗并调用 onSuccess', async () => {
      const onClose = vi.fn();
      const onSuccess = vi.fn();
      
      mockCreatePosition.mockResolvedValue({
        id: 1,
        symbol: 'BTC/AXI',
        direction: 'LONG',
        open_price: '45000.00',
        close_price: null,
        amount: '100.00',
        token_symbol: 'AXI',
        timeframe: '1m',
        status: 'ACTIVE',
        created_at: '2025-01-15T10:30:00Z',
        settlement_time: '2025-01-15T10:45:00Z',
        settled_at: null,
        profit_loss: null,
        settlement_trigger: null,
      });
      
      renderWithContext(
        <PositionModal {...defaultProps} onClose={onClose} onSuccess={onSuccess} />
      );
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      // 输入金额
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '100');
      
      // 提交表单
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      // 验证调用参数（默认使用 1m 时间周期）
      await waitFor(() => {
        expect(mockCreatePosition).toHaveBeenCalledWith({
          symbol: 'BTC/AXI',
          direction: 'LONG',
          amount: '100',
          token_symbol: 'AXI',
          timeframe: '1m',
        });
      });
      
      // 验证回调
      await waitFor(() => {
        expect(onClose).toHaveBeenCalledTimes(1);
        expect(onSuccess).toHaveBeenCalledTimes(1);
      });
    });

    it('创建持仓失败应该显示错误信息', async () => {
      mockCreatePosition.mockRejectedValue(new Error('余额不足'));
      
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '100');
      
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText('余额不足')).toBeInTheDocument();
      });
    });

    it('提交中应该禁用所有交互元素', async () => {
      mockCreatePosition.mockImplementation(() => new Promise(() => {})); // 永不 resolve
      
      renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      const amountInput = screen.getByPlaceholderText('请输入持仓金额');
      await userEvent.type(amountInput, '100');
      
      const submitButton = screen.getByText('确认创建');
      await userEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText('创建中...')).toBeInTheDocument();
      });
      
      // 验证元素被禁用
      expect(amountInput).toBeDisabled();
      expect(screen.getByText('取消')).toBeDisabled();
      expect(screen.getByText('最大')).toBeDisabled();
      
      // 时间周期按钮也应该被禁用
      const timeframeButtons = screen.getAllByRole('button').filter(
        (btn) => btn.textContent?.includes('分钟') || btn.textContent?.includes('小时') || btn.textContent?.includes('天') || btn.textContent?.includes('周')
      );
      timeframeButtons.forEach((btn) => {
        expect(btn).toBeDisabled();
      });
    });

    it('看跌方向应该显示正确的样式', () => {
      renderWithContext(<PositionModal {...defaultProps} direction="SHORT" />);
      
      expect(screen.getByText(/看跌 - BTC\/AXI/)).toBeInTheDocument();
      
      // 验证按钮样式（看跌应该是红色）
      const submitButton = screen.getByText('确认创建');
      expect(submitButton).toHaveClass('from-red-600');
    });

    it('看涨方向应该显示正确的样式', () => {
      renderWithContext(<PositionModal {...defaultProps} direction="LONG" />);
      
      expect(screen.getByText(/看涨 - BTC\/AXI/)).toBeInTheDocument();
      
      // 验证按钮样式（看涨应该是绿色）
      const submitButton = screen.getByText('确认创建');
      expect(submitButton).toHaveClass('from-green-600');
    });
  });

  describe('表单重置', () => {
    it('重新打开弹窗应该重置表单状态', async () => {
      const { rerender } = renderWithContext(<PositionModal {...defaultProps} />);
      
      await waitFor(() => {
        expect(screen.getByText('800.00 AXI')).toBeInTheDocument();
      });
      
      // 输入金额
      const amountInput = screen.getByPlaceholderText('请输入持仓金额') as HTMLInputElement;
      await userEvent.type(amountInput, '100');
      expect(amountInput.value).toBe('100');
      
      // 关闭弹窗
      rerender(
        <PositionContext.Provider value={mockPositionContextValue}>
          <PositionModal {...defaultProps} isOpen={false} />
        </PositionContext.Provider>
      );
      
      // 重新打开弹窗
      rerender(
        <PositionContext.Provider value={mockPositionContextValue}>
          <PositionModal {...defaultProps} isOpen={true} />
        </PositionContext.Provider>
      );
      
      // 验证表单已重置
      await waitFor(() => {
        const newAmountInput = screen.getByPlaceholderText('请输入持仓金额') as HTMLInputElement;
        expect(newAmountInput.value).toBe('');
      });
    });
  });
});

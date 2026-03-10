/**
 * SlippageConfigManagementPage 组件单元测试
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import SlippageConfigManagementPage from './SlippageConfigManagementPage';
import { AdminProvider } from '../../contexts/AdminContext';
import { adminSlippageConfigService } from '../../services/adminSlippageConfigService';
import type { SlippageConfig, SlippageConfigListResponse } from '../../types/admin';

// Mock adminSlippageConfigService
vi.mock('../../services/adminSlippageConfigService', () => ({
  adminSlippageConfigService: {
    getSlippageConfigs: vi.fn(),
    createSlippageConfig: vi.fn(),
    updateSlippageConfig: vi.fn(),
    deleteSlippageConfig: vi.fn(),
    getSlippageConfig: vi.fn(),
  },
}));

// Mock 数据
const mockSlippageConfigs: SlippageConfig[] = [
  {
    id: 1,
    type: 0,
    level: 1,
    min_amount: '0',
    max_amount: '100',
    slippage_ratio: '0.001',
    additional_step_amount: '50',
    additional_step_ratio: '0.0005',
    token_symbol: 'AMA',
    symbol_pattern: '[\\s\\S]*',
    created_at: '2025-01-15T10:30:00Z',
    updated_at: '2025-01-15T10:30:00Z',
  },
  {
    id: 2,
    type: 1,
    level: 1,
    min_amount: '0',
    max_amount: '100',
    slippage_ratio: '0.0015',
    additional_step_amount: '50',
    additional_step_ratio: '0.00075',
    token_symbol: 'AMA',
    symbol_pattern: '[\\s\\S]*',
    created_at: '2025-01-15T10:30:00Z',
    updated_at: '2025-01-15T10:30:00Z',
  },
];

describe('SlippageConfigManagementPage 组件测试', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    
    // Mock 获取滑点配置列表
    const mockResponse: SlippageConfigListResponse = {
      items: mockSlippageConfigs,
      total: mockSlippageConfigs.length,
      page: 1,
      limit: 10
    };
    vi.mocked(adminSlippageConfigService.getSlippageConfigs).mockResolvedValue(mockResponse);
  });

  const renderComponent = () => {
    return render(
      <AdminProvider>
        <MemoryRouter>
          <SlippageConfigManagementPage />
        </MemoryRouter>
      </AdminProvider>
    );
  };

  it('应该渲染页面标题', async () => {
    renderComponent();
    
    // 检查页面标题
    expect(screen.getByText('滑点配置管理')).toBeInTheDocument();
  });

  it('应该显示新建配置按钮', async () => {
    renderComponent();
    
    // 检查新建配置按钮
    const addButton = screen.getByText('新建配置');
    expect(addButton).toBeInTheDocument();
    expect(addButton).toBeEnabled();
  });

  it('选择具体市场时，提交参数应转换为精确匹配正则', async () => {
    vi.mocked(adminSlippageConfigService.createSlippageConfig).mockResolvedValue(mockSlippageConfigs[0]);
    renderComponent();

    fireEvent.click(screen.getByText('新建配置'));

    fireEvent.change(screen.getByLabelText('最小金额'), { target: { value: '0' } });
    fireEvent.change(screen.getByLabelText('滑点比例'), { target: { value: '0.001' } });
    fireEvent.change(screen.getByLabelText('市场匹配类型'), { target: { value: 'specific' } });
    fireEvent.change(screen.getByLabelText('具体市场符号'), { target: { value: 'EURUSD' } });

    fireEvent.click(screen.getByRole('button', { name: '创建' }));

    await waitFor(() => {
      expect(adminSlippageConfigService.createSlippageConfig).toHaveBeenCalledWith(
        expect.objectContaining({
          symbol_pattern: '^EURUSD$',
        })
      );
    });
  });

  it('默认任何市场时，提交参数应保持匹配所有', async () => {
    vi.mocked(adminSlippageConfigService.createSlippageConfig).mockResolvedValue(mockSlippageConfigs[0]);
    renderComponent();

    fireEvent.click(screen.getByText('新建配置'));
    fireEvent.change(screen.getByLabelText('最小金额'), { target: { value: '0' } });
    fireEvent.change(screen.getByLabelText('滑点比例'), { target: { value: '0.001' } });

    fireEvent.click(screen.getByRole('button', { name: '创建' }));

    await waitFor(() => {
      expect(adminSlippageConfigService.createSlippageConfig).toHaveBeenCalledWith(
        expect.objectContaining({
          symbol_pattern: '[\\s\\S]*',
        })
      );
    });
  });

  it('市场匹配过滤输入应支持模糊搜索', async () => {
    const fuzzyItems: SlippageConfig[] = [
      {
        ...mockSlippageConfigs[0],
        id: 11,
        symbol_pattern: '^EURUSD$',
      },
      {
        ...mockSlippageConfigs[1],
        id: 12,
        symbol_pattern: '^BTCUSDT$',
      },
    ];
    const fuzzyResponse: SlippageConfigListResponse = {
      items: fuzzyItems,
      total: fuzzyItems.length,
      page: 1,
      limit: 100,
    };
    vi.mocked(adminSlippageConfigService.getSlippageConfigs).mockResolvedValue(fuzzyResponse);

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('^EURUSD$')).toBeInTheDocument();
      expect(screen.getByText('^BTCUSDT$')).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('市场匹配过滤'), { target: { value: 'eur' } });

    await waitFor(() => {
      expect(screen.getByText('^EURUSD$')).toBeInTheDocument();
      expect(screen.queryByText('^BTCUSDT$')).not.toBeInTheDocument();
    });
  });
});

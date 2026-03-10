import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AdminProvider } from '../../contexts/AdminContext';
import AIPredictionConfigsManagementPage from './AIPredictionConfigsManagementPage';
import { adminAIPredictionConfigService } from '../../services/adminAIPredictionConfigService';
import type { AIPredictionConfigItem, AIPredictionConfigListResponse } from '../../types/admin';

vi.mock('../../services/adminAIPredictionConfigService', () => ({
  adminAIPredictionConfigService: {
    getList: vi.fn(),
    updateConfig: vi.fn(),
  },
}));

const mockItems: AIPredictionConfigItem[] = [
  {
    id: 1,
    config_key: 'free_ai_prediction_launch_time',
    config_value: ['04:30:00', '11:30:00'],
    updated_at: '2026-02-22T10:35:17.833598+00:00',
  },
  {
    id: 2,
    config_key: 'privilege_price',
    config_value: { amount: 18, token_symbol: 'TAKER' },
    updated_at: '2025-12-11T09:17:55.674559+00:00',
  },
];

function renderPage() {
  return render(
    <AdminProvider>
      <MemoryRouter>
        <AIPredictionConfigsManagementPage />
      </MemoryRouter>
    </AdminProvider>
  );
}

describe('AIPredictionConfigsManagementPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const mockResponse: AIPredictionConfigListResponse = {
      items: mockItems,
      total: mockItems.length,
      page: 1,
      limit: 10,
    };
    vi.mocked(adminAIPredictionConfigService.getList).mockResolvedValue(mockResponse);
  });

  it('应展示配置释义列内容', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('释义')).toBeInTheDocument();
      expect(screen.getByText('免费AI预测发布时间')).toBeInTheDocument();
      expect(screen.getByText('购买AI预测的价格')).toBeInTheDocument();
    });
  });

  it('编辑 privilege_price 时应保持 API 协议不变', async () => {
    vi.mocked(adminAIPredictionConfigService.updateConfig).mockResolvedValue({
      ...mockItems[1],
      config_value: { amount: 20, token_symbol: 'USDT' },
    });
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('18 TAKER')).toBeInTheDocument();
    });

    const editButtons = screen.getAllByRole('button', { name: '编辑' });
    fireEvent.click(editButtons[1]);

    fireEvent.change(screen.getByLabelText('价格数量'), { target: { value: '20' } });
    fireEvent.change(screen.getByLabelText('代币符号'), { target: { value: 'USDT' } });
    fireEvent.click(screen.getByRole('button', { name: '保存' }));

    await waitFor(() => {
      expect(adminAIPredictionConfigService.updateConfig).toHaveBeenCalledWith(2, {
        config_value: { amount: 20, token_symbol: 'USDT' },
      });
    });
  });
});


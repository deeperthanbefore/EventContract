/**
 * AdminSlippageConfigService API 集成测试
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { adminSlippageConfigService } from './adminSlippageConfigService';
import { adminApiClient } from './adminApiClient';
import type { SlippageConfig, CreateSlippageConfigRequest, SlippageConfigListResponse } from '../types/admin';

// Mock adminApiClient
vi.mock('./adminApiClient', () => ({
  adminApiClient: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
    getToken: vi.fn(() => 'mock-token'),
  },
}));

describe('AdminSlippageConfigService API Tests', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const mockSlippageConfig: SlippageConfig = {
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
  };

  describe('获取滑点配置列表', () => {
    it('应该成功获取所有滑点配置', async () => {
      const mockConfigs = [mockSlippageConfig];
      const mockResponse: SlippageConfigListResponse = {
        items: mockConfigs,
        total: mockConfigs.length,
        page: 1,
        limit: 10
      };
      
      vi.mocked(adminApiClient.get).mockResolvedValue(mockResponse);

      const result = await adminSlippageConfigService.getSlippageConfigs();

      expect(result).toEqual(mockResponse);
      expect(adminApiClient.get).toHaveBeenCalledWith('/admin/slippage-configs');
    });

    it('应该支持按类型筛选滑点配置', async () => {
      const mockConfigs = [mockSlippageConfig];
      const mockResponse: SlippageConfigListResponse = {
        items: mockConfigs,
        total: mockConfigs.length,
        page: 1,
        limit: 10
      };
      
      vi.mocked(adminApiClient.get).mockResolvedValue(mockResponse);

      await adminSlippageConfigService.getSlippageConfigs({ type: 0 });

      expect(adminApiClient.get).toHaveBeenCalledWith('/admin/slippage-configs?type=0');
    });

    it('应该正确处理获取配置失败的情况', async () => {
      const mockError = new Error('网络连接失败，请检查网络');
      vi.mocked(adminApiClient.get).mockRejectedValue(mockError);

      await expect(adminSlippageConfigService.getSlippageConfigs()).rejects.toThrow('网络连接失败，请检查网络');
    });
  });

  describe('获取单个滑点配置', () => {
    it('应该成功获取指定滑点配置', async () => {
      vi.mocked(adminApiClient.get).mockResolvedValue(mockSlippageConfig);

      const result = await adminSlippageConfigService.getSlippageConfig(1);

      expect(result).toEqual(mockSlippageConfig);
      expect(adminApiClient.get).toHaveBeenCalledWith('/admin/slippage-configs/1');
    });

    it('应该正确处理配置不存在的情况', async () => {
      const mockError = new Error('配置不存在');
      vi.mocked(adminApiClient.get).mockRejectedValue(mockError);

      await expect(adminSlippageConfigService.getSlippageConfig(999)).rejects.toThrow('配置不存在');
    });
  });

  describe('创建滑点配置', () => {
    it('应该成功创建有效的滑点配置', async () => {
      const createRequest: CreateSlippageConfigRequest = {
        type: 1,
        level: 1,
        min_amount: '100',
        max_amount: '200',
        slippage_ratio: '0.002',
        additional_step_amount: '50',
        additional_step_ratio: '0.0005',
        token_symbol: 'AMA',
        symbol_pattern: '[\\s\\S]*',
      };

      const expectedResult = {
        ...mockSlippageConfig,
        ...createRequest,
        id: 2
      };

      vi.mocked(adminApiClient.post).mockResolvedValue(expectedResult);

      const result = await adminSlippageConfigService.createSlippageConfig(createRequest);

      expect(result).toEqual(expectedResult);
      expect(result).toHaveProperty('id', 2);
      expect(result).toHaveProperty('type', 1);
      expect(adminApiClient.post).toHaveBeenCalledWith('/admin/slippage-configs', createRequest);
    });

    it('应该正确处理创建配置失败的情况', async () => {
      const createRequest: CreateSlippageConfigRequest = {
        type: 0,
        level: 1,
        min_amount: '0',
        max_amount: '100',
        slippage_ratio: '0.001',
        additional_step_amount: '50',
        additional_step_ratio: '0.0005',
        token_symbol: 'AXI',
        symbol_pattern: '[\\s\\S]*',
      };

      const mockError = new Error('创建配置失败');
      vi.mocked(adminApiClient.post).mockRejectedValue(mockError);

      await expect(adminSlippageConfigService.createSlippageConfig(createRequest)).rejects.toThrow('创建配置失败');
    });
  });

  describe('更新滑点配置', () => {
    it('应该成功更新现有的滑点配置', async () => {
      const updateRequest: CreateSlippageConfigRequest = {
        type: 0,
        level: 1,
        min_amount: '0',
        max_amount: '150', // 更新max_amount
        slippage_ratio: '0.001',
        additional_step_amount: '50',
        additional_step_ratio: '0.0005',
        token_symbol: 'AXI',
        symbol_pattern: '[\\s\\S]*',
      };

      const expectedResult = {
        ...mockSlippageConfig,
        ...updateRequest
      };

      vi.mocked(adminApiClient.put).mockResolvedValue(expectedResult);

      const result = await adminSlippageConfigService.updateSlippageConfig(1, updateRequest);

      expect(result).toEqual(expectedResult);
      expect(result).toHaveProperty('max_amount', '150');
      expect(adminApiClient.put).toHaveBeenCalledWith('/admin/slippage-configs/1', updateRequest);
    });

    it('应该正确处理更新配置失败的情况', async () => {
      const updateRequest: CreateSlippageConfigRequest = {
        type: 0,
        level: 1,
        min_amount: '0',
        max_amount: '150',
        slippage_ratio: '0.001',
        additional_step_amount: '50',
        additional_step_ratio: '0.0005',
        token_symbol: 'AXI',
        symbol_pattern: '[\\s\\S]*',
      };

      const mockError = new Error('配置不存在');
      vi.mocked(adminApiClient.put).mockRejectedValue(mockError);

      await expect(adminSlippageConfigService.updateSlippageConfig(999, updateRequest)).rejects.toThrow('配置不存在');
    });
  });

  describe('删除滑点配置', () => {
    it('应该成功删除现有的滑点配置', async () => {
      vi.mocked(adminApiClient.delete).mockResolvedValue(mockSlippageConfig);

      const result = await adminSlippageConfigService.deleteSlippageConfig(1);

      expect(result).toEqual(mockSlippageConfig);
      expect(adminApiClient.delete).toHaveBeenCalledWith('/admin/slippage-configs/1');
    });

    it('应该正确处理删除配置失败的情况', async () => {
      const mockError = new Error('配置不存在');
      vi.mocked(adminApiClient.delete).mockRejectedValue(mockError);

      await expect(adminSlippageConfigService.deleteSlippageConfig(999)).rejects.toThrow('配置不存在');
    });
  });
});

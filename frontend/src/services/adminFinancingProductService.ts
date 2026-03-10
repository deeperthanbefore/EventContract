/**
 * 管理员理财产品服务
 */

import { adminApiClient } from './adminApiClient';
import type {
  FinancingProductItem,
  FinancingProductListResponse,
  CreateFinancingProductRequest,
  UpdateFinancingProductRequest,
} from '../types/admin';

class AdminFinancingProductService {
  async getFinancingProducts(params?: { page?: number; limit?: number }): Promise<FinancingProductListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/financing-products${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<FinancingProductListResponse>(endpoint);
  }

  async createFinancingProduct(request: CreateFinancingProductRequest): Promise<FinancingProductItem> {
    return adminApiClient.post<FinancingProductItem>(`/admin/financing-products`, request);
  }

  async updateFinancingProduct(id: number, request: UpdateFinancingProductRequest): Promise<FinancingProductItem> {
    return adminApiClient.put<FinancingProductItem>(`/admin/financing-products/${id}`, request);
  }

  async deleteFinancingProduct(id: number): Promise<FinancingProductItem> {
    return adminApiClient.delete<FinancingProductItem>(`/admin/financing-products/${id}`);
  }
}

export const adminFinancingProductService = new AdminFinancingProductService();


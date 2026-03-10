/**
 * 管理员消息管理服务
 */

import { adminApiClient } from './adminApiClient';
import type {
  AdminMessageItem,
  AdminMessageListResponse,
  CreateMessageRequest,
  UpdateMessageRequest,
  MessageCategoryItem,
} from '../types/admin';

class AdminMessageService {
  async getMessages(params?: { page?: number; limit?: number }): Promise<AdminMessageListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.limit) query.append('limit', String(params.limit));
    const endpoint = `/admin/messages${query.toString() ? `?${query.toString()}` : ''}`;
    return adminApiClient.get<AdminMessageListResponse>(endpoint);
  }

  async getCategories(): Promise<MessageCategoryItem[]> {
    return adminApiClient.get<MessageCategoryItem[]>(`/admin/messages/categories`);
  }

  async createMessage(request: CreateMessageRequest): Promise<AdminMessageItem> {
    return adminApiClient.post<AdminMessageItem>(`/admin/messages`, request);
  }

  async updateMessage(id: number, request: UpdateMessageRequest): Promise<AdminMessageItem> {
    return adminApiClient.put<AdminMessageItem>(`/admin/messages/${id}`, request);
  }

  async deleteMessage(id: number): Promise<AdminMessageItem> {
    return adminApiClient.delete<AdminMessageItem>(`/admin/messages/${id}`);
  }
}

export const adminMessageService = new AdminMessageService();

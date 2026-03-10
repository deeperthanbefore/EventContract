import { adminApiClient } from './adminApiClient';
import type { AdminUploadFileListResponse, AdminUploadFileItem } from '../types/admin';

class AdminUploadFileService {
  async getList(page?: number, limit?: number): Promise<AdminUploadFileListResponse> {
    const params = new URLSearchParams();
    if (page) params.append('page', String(page));
    if (limit) params.append('limit', String(limit));
    const qs = params.toString();
    const endpoint = `/admin/upload-files${qs ? `?${qs}` : ''}`;
    return adminApiClient.get<AdminUploadFileListResponse>(endpoint);
  }

  async upload(file: File, note?: string): Promise<AdminUploadFileItem> {
    const formData = new FormData();
    formData.append('file', file);
    if (note) formData.append('note', note);
    return adminApiClient.postFormData<AdminUploadFileItem>(`/admin/upload-files/upload`, formData);
  }
}

export const adminUploadFileService = new AdminUploadFileService();

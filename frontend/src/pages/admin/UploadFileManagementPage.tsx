import { useState, useEffect, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminUploadFileService } from '../../services/adminUploadFileService';
import type { AdminUploadFileItem, AdminUploadFileListResponse } from '../../types/admin';

const UploadFileManagementPage = () => {
  const [items, setItems] = useState<AdminUploadFileItem[]>([]);
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(20);
  const [total, setTotal] = useState(0);
  const [isUploading, setIsUploading] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState('');

  const fetchList = useCallback(async () => {
    const res: AdminUploadFileListResponse = await adminUploadFileService.getList(page, limit);
    setItems(res.items);
    setTotal(res.total);
  }, [page, limit]);

  useEffect(() => {
    fetchList();
  }, [fetchList]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const handleUpload = async () => {
    if (!file) return;
    setIsUploading(true);
    try {
      const item = await adminUploadFileService.upload(file, note || undefined);
      setItems((prev) => [item, ...prev]);
      setFile(null);
      setNote('');
    } catch (e: any) {
      alert(e?.message || '上传失败');
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">文件管理</h1>
        </div>
        <div className="bg-gray-800 rounded-lg p-4 space-y-4">
          <div className="flex items-center gap-4">
            <input
              type="file"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="text-gray-300"
            />
            <input
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="备注"
              className="px-3 py-2 bg-gray-700 text-gray-200 rounded"
            />
            <button
              onClick={handleUpload}
              disabled={!file || isUploading}
              className="px-4 py-2 bg-indigo-600 text-white rounded hover:bg-indigo-500 disabled:opacity-50"
            >
              {isUploading ? '上传中...' : '上传文件'}
            </button>
          </div>
        </div>

        <div className="bg-gray-800 rounded-lg overflow-hidden">
          <table className="min-w-full divide-y divide-gray-700">
            <thead className="bg-gray-700">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-300 uppercase tracking-wider">文件名称</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-300 uppercase tracking-wider">访问地址</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-300 uppercase tracking-wider">备注</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-300 uppercase tracking-wider">创建时间</th>
              </tr>
            </thead>
            <tbody className="bg-gray-800 divide-y divide-gray-700">
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-200">{item.name || ''}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-indigo-400">
                    {item.url ? (
                      <a href={item.url} target="_blank" rel="noreferrer" className="underline">{item.url}</a>
                    ) : (
                      ''
                    )}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-200">{item.note || ''}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-200">{new Date(item.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td className="px-6 py-4 text-sm text-gray-400" colSpan={4}>暂无数据</td>
                </tr>
              )}
            </tbody>
          </table>
          <div className="p-4 flex items-center justify-between">
            <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
            <div className="flex gap-2">
              <button
                className="px-3 py-1 bg-gray-700 text-gray-200 rounded disabled:opacity-50"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >上一页</button>
              <button
                className="px-3 py-1 bg-gray-700 text-gray-200 rounded disabled:opacity-50"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >下一页</button>
              <select
                className="px-2 py-1 bg-gray-700 text-gray-200 rounded"
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value))}
              >
                {[10, 20, 50].map((n) => (
                  <option key={n} value={n}>{n} / 页</option>
                ))}
              </select>
            </div>
          </div>
        </div>
      </div>
    </AdminLayout>
  );
};

export default UploadFileManagementPage;

import { useEffect, useState, useCallback } from 'react';
import { Editor } from '@tinymce/tinymce-react';
import 'tinymce/tinymce';
import 'tinymce/icons/default';
import 'tinymce/themes/silver';
import 'tinymce/models/dom';
import 'tinymce/plugins/link';
import 'tinymce/plugins/lists';
import 'tinymce/plugins/code';
import 'tinymce/plugins/table';
import 'tinymce/skins/ui/oxide/skin.css';
import contentCss from 'tinymce/skins/content/default/content.css?inline';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminDataDictionaryService } from '../../services/adminDataDictionaryService';
import type { DataDictionaryItem, UpdateDataDictionaryRequest } from '../../types/admin';

export default function DataDictionaryManagementPage() {
  const [items, setItems] = useState<DataDictionaryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filterName, setFilterName] = useState('');

  const [showModal, setShowModal] = useState(false);
  const [editingItem, setEditingItem] = useState<DataDictionaryItem | null>(null);
  const [isRichText, setIsRichText] = useState(false);
  const [textValue, setTextValue] = useState('');
  const [richValue, setRichValue] = useState('');

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await adminDataDictionaryService.getList({ name: filterName || undefined, page, limit });
      setItems(resp.items);
      setTotal(resp.total);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : '加载失败';
      setError(msg);
    } finally {
      setIsLoading(false);
    }
  }, [filterName, page, limit]);

  useEffect(() => {
    load();
  }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const openEdit = (item: DataDictionaryItem) => {
    setEditingItem(item);
    setShowModal(true);
    setIsRichText(false);
    setTextValue(item.value);
    setRichValue(item.value);
  };

  const closeModal = () => {
    setShowModal(false);
    setEditingItem(null);
  };

  const handleSubmit = async () => {
    if (!editingItem) return;
    const request: UpdateDataDictionaryRequest = {
      value: isRichText ? richValue : textValue,
      rich_text: isRichText,
    };
    try {
      const updated = await adminDataDictionaryService.updateValue(editingItem.name, request);
      setItems((prev) => prev.map((i) => (i.name === updated.name ? updated : i)));
      closeModal();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : '更新失败';
      alert(msg);
    }
  };

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">数据字典管理</h1>
          <div className="flex items-center gap-2">
            <input
              value={filterName}
              onChange={(e) => setFilterName(e.target.value)}
              placeholder="按名称过滤"
              className="px-3 py-2 rounded-md bg-gray-800 text-gray-200 border border-gray-700"
            />
            <button
              onClick={() => { setPage(1); load(); }}
              className="px-3 py-2 rounded-md bg-indigo-600 text-white"
            >查询</button>
          </div>
        </div>

        {error && <div className="text-red-400">{error}</div>}
        {isLoading ? (
          <div className="text-gray-400">加载中...</div>
        ) : (
          <div className="bg-gray-800 rounded-lg border border-gray-700">
            <table className="min-w-full divide-y divide-gray-700">
              <thead>
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">名称</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">备注</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.name}>
                    <td className="px-4 py-3 text-gray-200">{item.name}</td>
                    <td className="px-4 py-3 text-gray-400">{item.comment || '-'}</td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => openEdit(item)}
                        className="px-3 py-2 rounded-md bg-indigo-600 text-white"
                      >编辑</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {totalPages > 1 && (
              <div className="flex items-center justify-between p-4">
                <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
                <div className="flex gap-2">
                  <button
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="px-3 py-2 rounded-md bg-gray-700 text-gray-200"
                  >上一页</button>
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="px-3 py-2 rounded-md bg-gray-700 text-gray-200"
                  >下一页</button>
                </div>
              </div>
            )}
          </div>
        )}

        {showModal && editingItem && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-2xl p-6 space-y-4">
              <h2 className="text-lg font-semibold text-white">编辑：{editingItem.name}</h2>
              <div className="flex items-center gap-2">
                <label className="text-gray-300 flex items-center gap-2">
                  <input type="checkbox" checked={isRichText} onChange={(e) => setIsRichText(e.target.checked)} />
                  使用富文本编辑
                </label>
              </div>
              {isRichText ? (
                <Editor
                  licenseKey="gpl"
                  value={richValue}
                  onEditorChange={(content) => setRichValue(content)}
                  init={{
                    menubar: false,
                    height: 300,
                    skin: false,
                    content_css: false,
                    content_style: contentCss + 'body { background-color: #0f172a; color: #e5e7eb; }',
                    plugins: ['link', 'lists', 'code', 'table'],
                    toolbar:
                      'undo redo | bold italic underline | bullist numlist | link | alignleft aligncenter alignright | table | code',
                  }}
                />
              ) : (
                <textarea
                  value={textValue}
                  onChange={(e) => setTextValue(e.target.value)}
                  rows={10}
                  className="w-full p-3 rounded-md bg-gray-900 text-gray-200 border border-gray-700"
                />
              )}
              <div className="flex justify-end gap-2">
                <button onClick={closeModal} className="px-4 py-2 rounded-md bg-gray-700 text-gray-200">取消</button>
                <button onClick={handleSubmit} className="px-4 py-2 rounded-md bg-indigo-600 text-white">保存</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}

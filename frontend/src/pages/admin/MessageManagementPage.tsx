import { useEffect, useState, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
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
import { adminMessageService } from '../../services/adminMessageService';
import type { AdminMessageItem, MessageCategoryItem, CreateMessageRequest, UpdateMessageRequest } from '../../types/admin';

export default function MessageManagementPage() {
  const [items, setItems] = useState<AdminMessageItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [categories, setCategories] = useState<MessageCategoryItem[]>([]);

  const [showCreate, setShowCreate] = useState(false);
  const [showEdit, setShowEdit] = useState(false);
  const [editing, setEditing] = useState<AdminMessageItem | null>(null);

  const [createForm, setCreateForm] = useState<CreateMessageRequest>({
    title: '',
    content: '',
    message_category_id: 0,
    language: 'en',
  });

  const [editForm, setEditForm] = useState<UpdateMessageRequest>({});
  const [isCreateRichText, setIsCreateRichText] = useState(false);
  const [isEditRichText, setIsEditRichText] = useState(false);

  const languageOptions = [
    { code: 'en', label: '英语' },
    { code: 'ja', label: '日语' },
    { code: 'ko', label: '韩语' },
    { code: 'ms', label: '马来语' },
    { code: 'pt', label: '葡萄牙语' },
    { code: 'ru', label: '俄语' },
    { code: 'th', label: '泰语' },
    { code: 'vi', label: '越南语' },
    { code: 'zh-tw', label: '中文(繁体)' },
  ];

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await adminMessageService.getMessages({ page, limit });
      setItems(resp.items);
      setTotal(resp.total);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败');
    } finally {
      setIsLoading(false);
    }
  }, [page, limit]);

  const loadCategories = useCallback(async () => {
    try {
      const cats = await adminMessageService.getCategories();
      setCategories(cats);
      if (cats.length > 0) {
        setCreateForm(prev => ({ ...prev, message_category_id: cats[0].id, language: 'en' }));
      }
    } catch {
      setCategories([]);
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadCategories(); }, [loadCategories]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const openCreate = () => {
    setCreateForm(prev => ({ ...prev, title: '', content: '' }));
    setIsCreateRichText(false);
    setShowCreate(true);
  };

  const submitCreate = async () => {
    try {
      await adminMessageService.createMessage(createForm);
      setShowCreate(false);
      load();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : '创建失败');
    }
  };

  const openEdit = (item: AdminMessageItem) => {
    setEditing(item);
    setEditForm({ title: item.title, content: item.content, message_category_id: item.message_category_id, language: item.language });
    setIsEditRichText(false);
    setShowEdit(true);
  };

  const submitEdit = async () => {
    if (!editing) return;
    try {
      const updated = await adminMessageService.updateMessage(editing.id, editForm);
      setItems(prev => prev.map(i => (i.id === updated.id ? updated : i)));
      setShowEdit(false);
      setEditing(null);
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : '更新失败');
    }
  };

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">消息管理</h1>
          <button onClick={openCreate} className="px-3 py-2 rounded-md bg-indigo-600 text-white">新建消息</button>
        </div>

        {error && <div className="text-red-400">{error}</div>}
        {isLoading ? (
          <div className="text-gray-400">加载中...</div>
        ) : (
          <div className="bg-gray-800 rounded-lg border border-gray-700">
            <table className="min-w-full divide-y divide-gray-700">
              <thead>
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">分类</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">标题</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">语言</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">更新时间</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-300">{item.message_category_name}</td>
                    <td className="px-4 py-3 text-gray-200">{item.title}</td>
                    <td className="px-4 py-3 text-gray-300">{languageOptions.find(opt => opt.code === String(item.language ?? '').toLowerCase())?.label ?? item.language}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.updated_at).toLocaleString()}</td>
                    <td className="px-4 py-3">
                      <div className="flex gap-2">
                        <button onClick={() => openEdit(item)} className="px-3 py-2 rounded-md bg-indigo-600 text-white">编辑</button>
                        <button
                          onClick={async () => {
                            if (!confirm(`确定要删除标题为“${item.title}”的消息吗？`)) return;
                            try {
                              await adminMessageService.deleteMessage(item.id);
                              load();
                            } catch (e: unknown) {
                              alert(e instanceof Error ? e.message : '删除失败');
                            }
                          }}
                          className="px-3 py-2 rounded-md bg-red-600 text-white"
                        >删除</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex items-center justify-between p-4">
              <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
              <div className="flex items-center gap-3">
                <label className="text-sm text-gray-400">每页</label>
                <select
                  value={String(limit)}
                  onChange={(e) => {
                    const next = parseInt(e.target.value);
                    setPage(1);
                    setLimit(next);
                  }}
                  className="px-2 py-2 bg-gray-700 border border-gray-600 rounded-md text-white"
                >
                  {[10, 20, 50, 100].map(n => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <button
                    onClick={() => setPage(1)}
                    disabled={page === 1}
                    className={`px-3 py-2 rounded-md ${page === 1 ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >首页</button>
                  <button
                    onClick={() => setPage(p => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className={`px-3 py-2 rounded-md ${page === 1 ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >上一页</button>
                  <button
                    onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className={`px-3 py-2 rounded-md ${page === totalPages ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >下一页</button>
                  <button
                    onClick={() => setPage(totalPages)}
                    disabled={page === totalPages}
                    className={`px-3 py-2 rounded-md ${page === totalPages ? 'bg-gray-800 text-gray-600 cursor-not-allowed' : 'bg-gray-700 text-gray-200'}`}
                  >末页</button>
                </div>
              </div>
            </div>
          </div>
        )}

        {showCreate && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-2xl p-6 space-y-4">
              <h2 className="text-lg font-semibold text-white">新建消息</h2>
              <div className="grid grid-cols-1 gap-4">
                <div>
                  <label className="block text-sm text-gray-400 mb-1">分类</label>
                  <select
                    value={String(createForm.message_category_id)}
                    onChange={(e) => {
                      const id = parseInt(e.target.value);
                      setCreateForm(prev => ({ ...prev, message_category_id: id, language: 'en' }));
                    }}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  >
                    {categories.map(c => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">语言</label>
                  <select
                    value={String(createForm.language ?? 'en')}
                    onChange={(e) => setCreateForm(prev => ({ ...prev, language: e.target.value }))}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  >
                    {languageOptions.map(opt => (
                      <option key={opt.code} value={opt.code}>{opt.label}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">标题</label>
                  <textarea
                    value={createForm.title}
                    onChange={(e) => setCreateForm(prev => ({ ...prev, title: e.target.value }))}
                    rows={3}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-gray-300 flex items-center gap-2">
                    <input type="checkbox" checked={isCreateRichText} onChange={(e) => setIsCreateRichText(e.target.checked)} />
                    使用富文本编辑
                  </label>
                </div>
              </div>
              <div>
                {isCreateRichText ? (
                  <Editor
                    licenseKey="gpl"
                    value={createForm.content}
                    onEditorChange={(content) => setCreateForm(prev => ({ ...prev, content }))}
                    init={{
                      menubar: false,
                      height: 300,
                      skin: false,
                      content_css: false,
                      content_style: contentCss + 'body { background-color: #0f172a; color: #e5e7eb; }',
                      plugins: ['link', 'lists', 'code', 'table'],
                      toolbar: 'undo redo | bold italic underline | bullist numlist | link | alignleft aligncenter alignright | table | code',
                    }}
                  />
                ) : (
                  <textarea
                    value={createForm.content}
                    onChange={(e) => setCreateForm(prev => ({ ...prev, content: e.target.value }))}
                    rows={10}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  />
                )}
              </div>
              <div className="flex justify-end gap-2">
                <button onClick={() => setShowCreate(false)} className="px-4 py-2 rounded-md bg-gray-700 text-gray-200">取消</button>
                <button onClick={submitCreate} className="px-4 py-2 rounded-md bg-indigo-600 text-white">保存</button>
              </div>
            </div>
          </div>
        )}

        {showEdit && editing && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-2xl p-6 space-y-4">
              <h2 className="text-lg font-semibold text-white">编辑：{editing.title}</h2>
              <div className="grid grid-cols-1 gap-4">
                <div>
                  <label className="block text-sm text-gray-400 mb-1">分类</label>
                  <select
                    value={String(editForm.message_category_id ?? editing.message_category_id)}
                    onChange={(e) => setEditForm(prev => ({ ...prev, message_category_id: parseInt(e.target.value) }))}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  >
                    {categories.map(c => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">语言</label>
                  <select
                    value={String(editForm.language ?? editing.language)}
                    onChange={(e) => setEditForm(prev => ({ ...prev, language: e.target.value }))}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  >
                    {languageOptions.map(opt => (
                      <option key={opt.code} value={opt.code}>{opt.label}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-1">标题</label>
                  <textarea
                    value={editForm.title ?? editing.title}
                    onChange={(e) => setEditForm(prev => ({ ...prev, title: e.target.value }))}
                    rows={3}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-gray-300 flex items-center gap-2">
                    <input type="checkbox" checked={isEditRichText} onChange={(e) => setIsEditRichText(e.target.checked)} />
                    使用富文本编辑
                  </label>
                </div>
              </div>
              <div>
                {isEditRichText ? (
                  <Editor
                    licenseKey="gpl"
                    value={editForm.content ?? editing.content}
                    onEditorChange={(content) => setEditForm(prev => ({ ...prev, content }))}
                    init={{
                      menubar: false,
                      height: 300,
                      skin: false,
                      content_css: false,
                      content_style: contentCss + 'body { background-color: #0f172a; color: #e5e7eb; }',
                      plugins: ['link', 'lists', 'code', 'table'],
                      toolbar: 'undo redo | bold italic underline | bullist numlist | link | alignleft aligncenter alignright | table | code',
                    }}
                  />
                ) : (
                  <textarea
                    value={editForm.content ?? editing.content}
                    onChange={(e) => setEditForm(prev => ({ ...prev, content: e.target.value }))}
                    rows={10}
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                  />
                )}
              </div>
              <div className="flex justify-end gap-2">
                <button onClick={() => { setShowEdit(false); setEditing(null); }} className="px-4 py-2 rounded-md bg-gray-700 text-gray-200">取消</button>
                <button onClick={submitEdit} className="px-4 py-2 rounded-md bg-indigo-600 text-white">保存</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}

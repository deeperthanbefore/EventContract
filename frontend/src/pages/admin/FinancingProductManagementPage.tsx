import { useState, useEffect, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminFinancingProductService } from '../../services/adminFinancingProductService';
import type { FinancingProductItem, CreateFinancingProductRequest, UpdateFinancingProductRequest } from '../../types/admin';

export default function FinancingProductManagementPage() {
  const [items, setItems] = useState<FinancingProductItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [showModal, setShowModal] = useState(false);
  const [editingItem, setEditingItem] = useState<FinancingProductItem | null>(null);
  const [formData, setFormData] = useState<CreateFinancingProductRequest>({
    name: '',
    period: 1,
    min_amount: '0',
    max_amount: '0',
    income_ratio: '0',
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await adminFinancingProductService.getFinancingProducts({ page, limit });
      setItems(resp.items);
      setTotal(resp.total);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '加载失败');
    } finally {
      setIsLoading(false);
    }
  }, [page, limit]);

  useEffect(() => { load(); }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  const openCreate = () => {
    setEditingItem(null);
    setFormData({ name: '', period: 1, min_amount: '0', max_amount: '0', income_ratio: '0' });
    setFormError(null);
    setShowModal(true);
  };

  const openEdit = (item: FinancingProductItem) => {
    setEditingItem(item);
    setFormData({
      name: item.name,
      period: item.period,
      min_amount: item.min_amount,
      max_amount: item.max_amount,
      income_ratio: item.income_ratio,
    });
    setFormError(null);
    setShowModal(true);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setIsSubmitting(true);
    try {
      if (editingItem) {
        const updateData: UpdateFinancingProductRequest = { ...formData };
        await adminFinancingProductService.updateFinancingProduct(editingItem.id, updateData);
      } else {
        await adminFinancingProductService.createFinancingProduct(formData);
      }
      setShowModal(false);
      load();
    } catch (e: unknown) {
      setFormError(e instanceof Error ? e.message : '操作失败');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async (item: FinancingProductItem) => {
    if (!confirm(`确定要删除“${item.name}”吗？`)) return;
    try {
      await adminFinancingProductService.deleteFinancingProduct(item.id);
      load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '删除失败');
    }
  };

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">理财产品管理</h1>
          <button onClick={openCreate} className="px-3 py-2 rounded-md bg-indigo-600 text-white">新建产品</button>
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
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">周期(天)</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">最小金额</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">最大金额</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">日化收益率</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">更新时间</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-400">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-700">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-gray-200">{item.name}</td>
                    <td className="px-4 py-3 text-gray-300">{item.period}</td>
                    <td className="px-4 py-3 text-gray-300">{item.min_amount}</td>
                    <td className="px-4 py-3 text-gray-300">{item.max_amount}</td>
                    <td className="px-4 py-3 text-gray-300">{item.income_ratio}</td>
                    <td className="px-4 py-3 text-gray-400">{new Date(item.updated_at).toLocaleString()}</td>
                    <td className="px-4 py-3">
                      <div className="flex gap-2">
                        <button onClick={() => openEdit(item)} className="px-3 py-2 rounded-md bg-indigo-600 text-white">编辑</button>
                        <button onClick={() => handleDelete(item)} className="px-3 py-2 rounded-md bg-red-600 text-white">删除</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {totalPages > 1 && (
              <div className="flex items-center justify-between p-4">
                <p className="text-sm text-gray-400">共 {total} 条记录，第 {page} / {totalPages} 页</p>
                <div className="flex gap-2">
                  <button onClick={() => setPage(p => Math.max(1, p - 1))} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200">上一页</button>
                  <button onClick={() => setPage(p => Math.min(totalPages, p + 1))} className="px-3 py-2 rounded-md bg-gray-700 text-gray-200">下一页</button>
                </div>
              </div>
            )}
          </div>
        )}

        {showModal && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
            <div className="bg-gray-800 border border-gray-700 rounded-lg w-full max-w-2xl p-6 space-y-4">
              <h2 className="text-lg font-semibold text-white">{editingItem ? '编辑产品' : '新建产品'}</h2>
              <form onSubmit={submit} className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm text-gray-400 mb-1">名称</label>
                    <input
                      value={formData.name}
                      onChange={(e) => setFormData(prev => ({ ...prev, name: e.target.value }))}
                      className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-sm text-gray-400 mb-1">周期(天)</label>
                    <input
                      type="number"
                      min={1}
                      value={formData.period}
                      onChange={(e) => setFormData(prev => ({ ...prev, period: parseInt(e.target.value || '1') }))}
                      className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-sm text-gray-400 mb-1">最小金额</label>
                    <input
                      value={formData.min_amount}
                      onChange={(e) => setFormData(prev => ({ ...prev, min_amount: e.target.value }))}
                      className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-sm text-gray-400 mb-1">最大金额</label>
                    <input
                      value={formData.max_amount}
                      onChange={(e) => setFormData(prev => ({ ...prev, max_amount: e.target.value }))}
                      className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-sm text-gray-400 mb-1">日化收益率</label>
                    <input
                      value={formData.income_ratio}
                      onChange={(e) => setFormData(prev => ({ ...prev, income_ratio: e.target.value }))}
                      className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white"
                    />
                  </div>
                </div>

                {formError && <div className="text-red-400 text-sm">{formError}</div>}

                <div className="flex justify-end gap-2">
                  <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 rounded-md bg-gray-700 text-gray-200">取消</button>
                  <button type="submit" disabled={isSubmitting} className="px-4 py-2 rounded-md bg-indigo-600 text-white">{isSubmitting ? '保存中...' : '保存'}</button>
                </div>
              </form>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}


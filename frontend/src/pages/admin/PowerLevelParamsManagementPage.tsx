import { useState, useEffect, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminPowerLevelParamsService } from '../../services/adminPowerLevelParamsService';
import type { PowerLevelParamsItem } from '../../types/admin';
import { formatUTCDateTime } from '../../utils/dateUtils';

export default function PowerLevelParamsManagementPage() {
  const [items, setItems] = useState<PowerLevelParamsItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [showModal, setShowModal] = useState(false);
  const [editingItem, setEditingItem] = useState<PowerLevelParamsItem | null>(null);
  const [formData, setFormData] = useState<{
    level: string;
    requisite_one: string;
    requisite_two: string;
    requisite_three: string;
    reward_ratio: string;
  }>({
    level: '',
    requisite_one: '',
    requisite_two: '',
    requisite_three: '',
    reward_ratio: '',
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const loadItems = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await adminPowerLevelParamsService.getPowerLevelParams({ page, limit });
      setItems(resp.items);
      setTotal(resp.total);
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败');
    } finally {
      setIsLoading(false);
    }
  }, [page, limit]);

  useEffect(() => {
    loadItems();
  }, [loadItems]);

  const handleEdit = (item: PowerLevelParamsItem) => {
    setEditingItem(item);
    setFormData({
      level: String(item.level),
      requisite_one: item.requisite_one,
      requisite_two: item.requisite_two,
      requisite_three: item.requisite_three,
      reward_ratio: item.reward_ratio,
    });
    setFormError(null);
    setShowModal(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingItem) return;
    setFormError(null);
    setIsSubmitting(true);
    try {
      await adminPowerLevelParamsService.updatePowerLevelParams(editingItem.id, {
        level: Number(formData.level),
        requisite_one: formData.requisite_one,
        requisite_two: formData.requisite_two,
        requisite_three: formData.requisite_three,
        reward_ratio: formData.reward_ratio,
      });
      setShowModal(false);
      loadItems();
    } catch (e) {
      setFormError(e instanceof Error ? e.message : '操作失败');
    } finally {
      setIsSubmitting(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / limit));

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">算力等级参数管理</h1>
            <p className="text-gray-400 text-sm mt-1">查看并编辑算力等级的升级条件和奖励比例</p>
          </div>
        </div>

        {error && (
          <div className="bg-red-900/50 border border-red-700 rounded-lg p-4 text-red-300">
            {error}
          </div>
        )}

        <div className="bg-gray-800 rounded-lg border border-gray-700 overflow-hidden">
          {isLoading ? (
            <div className="flex items-center justify-center py-12">
              <svg className="animate-spin h-8 w-8 text-indigo-500" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path
                  className="opacity-75"
                  fill="currentColor"
                  d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                />
              </svg>
            </div>
          ) : items.length === 0 ? (
            <div className="text-center py-12 text-gray-400">暂无数据</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-700/50">
                  <tr>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">等级</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">个人算力</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">所需部门</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">团队算力</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">奖励比例</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">更新时间</th>
                    <th className="px-4 py-3 text-right text-xs font-medium text-gray-400 uppercase">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-700">
                  {items.map((item) => (
                    <tr key={item.id} className="hover:bg-gray-700/30">
                      <td className="px-4 py-3 text-white">{item.level}</td>
                      <td className="px-4 py-3 text-white">{item.requisite_one}</td>
                      <td className="px-4 py-3 text-white">{item.requisite_two}</td>
                      <td className="px-4 py-3 text-white">{item.requisite_three}</td>
                      <td className="px-4 py-3 text-white">{item.reward_ratio}</td>
                      <td className="px-4 py-3 text-gray-300">{formatUTCDateTime(item.updated_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={() => handleEdit(item)}
                          className="p-2 text-gray-400 hover:text-white"
                          title="编辑"
                        >
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
                            />
                          </svg>
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between">
            <p className="text-sm text-gray-400">
              共 {total} 条记录，第 {page} / {totalPages} 页
            </p>
            <div className="flex gap-2">
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
                className="px-3 py-1 bg-gray-700 text-gray-300 rounded disabled:opacity-50 disabled:cursor-not-allowed hover:bg-gray-600"
              >
                上一页
              </button>
              <button
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="px-3 py-1 bg-gray-700 text-gray-300 rounded disabled:opacity-50 disabled:cursor-not-allowed hover:bg-gray-600"
              >
                下一页
              </button>
            </div>
          </div>
        )}
      </div>

      {showModal && editingItem && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-gray-800 rounded-xl w-full max-w-lg border border-gray-700">
            <div className="flex items-center justify-between p-4 border-b border-gray-700">
              <h2 className="text-lg font-semibold text-white">编辑算力等级参数</h2>
              <button onClick={() => setShowModal(false)} className="text-gray-400 hover:text-white">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            <form onSubmit={handleSubmit} className="p-4 space-y-4">
              {formError && (
                <div className="bg-red-900/50 border border-red-700 rounded-lg p-3 text-sm text-red-300">
                  {formError}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm text-gray-400 mb-1">等级</label>
                  <input
                    type="number"
                    value={formData.level}
                    onChange={(e) => setFormData((d) => ({ ...d, level: e.target.value }))}
                    required
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-sm text-gray-400 mb-1">奖励比例</label>
                  <input
                    type="text"
                    value={formData.reward_ratio}
                    onChange={(e) => setFormData((d) => ({ ...d, reward_ratio: e.target.value }))}
                    required
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-1">升级条件1</label>
                <input
                  type="text"
                  value={formData.requisite_one}
                  onChange={(e) => setFormData((d) => ({ ...d, requisite_one: e.target.value }))}
                  required
                  className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-1">升级条件2</label>
                <input
                  type="text"
                  value={formData.requisite_two}
                  onChange={(e) => setFormData((d) => ({ ...d, requisite_two: e.target.value }))}
                  required
                  className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-1">升级条件3</label>
                <input
                  type="text"
                  value={formData.requisite_three}
                  onChange={(e) => setFormData((d) => ({ ...d, requisite_three: e.target.value }))}
                  required
                  className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="flex-1 px-4 py-2 bg-gray-700 text-gray-300 rounded-lg hover:bg-gray-600 transition-colors"
                >
                  取消
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="flex-1 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  {isSubmitting ? '提交中...' : '保存'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AdminLayout>
  );
}

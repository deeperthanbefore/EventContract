import { useState, useEffect, useCallback } from 'react';
import AdminLayout from '../../components/admin/AdminLayout';
import { adminPriceTargetService } from '../../services/adminPriceTargetService';
import type { PriceTarget, CreatePriceTargetRequest, UpdatePriceTargetRequest } from '../../types/admin';
import { utcDateTimeToISO, isoToUTCDateTime, formatUTCDateTime } from '../../utils/dateUtils';

/**
 * 价格目标管理页面
 * 提供价格目标的列表展示、创建、编辑和删除功能
 */
export default function PriceTargetManagementPage() {
  const [targets, setTargets] = useState<PriceTarget[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit] = useState(10);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // 过滤器状态
  const [filterSymbol, setFilterSymbol] = useState('');
  const [filterActive, setFilterActive] = useState<boolean | undefined>(true); // 默认显示活跃的目标
  
  // 模态框状态
  const [showModal, setShowModal] = useState(false);
  const [editingTarget, setEditingTarget] = useState<PriceTarget | null>(null);
  const [formData, setFormData] = useState<CreatePriceTargetRequest>({
    symbol: '',
    target_time: '',
    target_price: '',
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // 加载价格目标列表
  const loadTargets = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await adminPriceTargetService.getPriceTargets({
        symbol: filterSymbol || undefined,
        is_active: filterActive,
        page,
        limit,
      });
      setTargets(response.items);
      setTotal(response.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败');
    } finally {
      setIsLoading(false);
    }
  }, [filterSymbol, filterActive, page, limit]);


  useEffect(() => {
    loadTargets();
  }, [loadTargets]);

  // 打开创建模态框
  const handleCreate = () => {
    setEditingTarget(null);
    // 获取当前 UTC 时间作为默认值（精确到秒）
    const now = new Date();
    const utcDateTime = new Date(now.getTime()).toISOString().slice(0, 19); // "2025-11-27T07:35:00"
    setFormData({ symbol: 'ETH/AMA', target_time: utcDateTime, target_price: '' });
    setFormError(null);
    setShowModal(true);
  };

  // 打开编辑模态框
  const handleEdit = (target: PriceTarget) => {
    setEditingTarget(target);
    setFormData({
      symbol: target.symbol,
      target_time: isoToUTCDateTime(target.target_time), // 转换为 datetime-local 格式（精确到秒）
      target_price: target.target_price,
    });
    setFormError(null);
    setShowModal(true);
  };

  // 删除价格目标
  const handleDelete = async (target: PriceTarget) => {
    if (!confirm(`确定要删除 ${target.symbol} 的价格目标吗？`)) return;
    
    try {
      await adminPriceTargetService.deletePriceTarget(target.id);
      loadTargets();
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除失败');
    }
  };

  // 提交表单
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setIsSubmitting(true);

    try {
      // 将 UTC datetime-local 格式转换为 ISO 字符串
      const utcISOTime = utcDateTimeToISO(formData.target_time);
      
      if (editingTarget) {
        const updateData: UpdatePriceTargetRequest = {
          target_time: utcISOTime,
          target_price: formData.target_price,
        };
        await adminPriceTargetService.updatePriceTarget(editingTarget.id, updateData);
      } else {
        const createData: CreatePriceTargetRequest = {
          symbol: formData.symbol,
          target_time: utcISOTime,
          target_price: formData.target_price,
        };
        await adminPriceTargetService.createPriceTarget(createData);
      }
      setShowModal(false);
      loadTargets();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '操作失败');
    } finally {
      setIsSubmitting(false);
    }
  };


  // 格式化日期显示（使用 UTC 时区）
  const formatDate = (dateStr: string) => {
    return formatUTCDateTime(dateStr);
  };

  // 检查是否过期
  const isExpired = (dateStr: string) => {
    return new Date(dateStr) < new Date();
  };

  const totalPages = Math.ceil(total / limit);

  return (
    <AdminLayout>
      <div className="space-y-6">
        {/* 页面标题 */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">价格目标管理</h1>
            <p className="text-gray-400 text-sm mt-1">管理价格引擎的目标价格配置，控盘。目前这个功能还不完全完善。</p>
          </div>
          <button
            onClick={handleCreate}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            <span>新建目标</span>
          </button>
        </div>

        {/* 过滤器 */}
        <div className="bg-gray-800 rounded-lg p-4 border border-gray-700">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="flex-1">
              <label className="block text-sm text-gray-400 mb-1">Symbol</label>
              <input
                type="text"
                value={filterSymbol}
                onChange={(e) => { setFilterSymbol(e.target.value); setPage(1); }}
                placeholder="例如: BTC/USDT"
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="sm:w-40">
              <label className="block text-sm text-gray-400 mb-1">状态</label>
              <select
                value={filterActive === undefined ? '' : String(filterActive)}
                onChange={(e) => { setFilterActive(e.target.value === '' ? undefined : e.target.value === 'true'); setPage(1); }}
                className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">全部</option>
                <option value="true">活跃</option>
                <option value="false">已删除</option>
              </select>
            </div>
          </div>
        </div>


        {/* 错误提示 */}
        {error && (
          <div className="bg-red-900/50 border border-red-700 rounded-lg p-4 text-red-300">
            {error}
          </div>
        )}

        {/* 数据表格 */}
        <div className="bg-gray-800 rounded-lg border border-gray-700 overflow-hidden">
          {isLoading ? (
            <div className="flex items-center justify-center py-12">
              <svg className="animate-spin h-8 w-8 text-indigo-500" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
            </div>
          ) : targets.length === 0 ? (
            <div className="text-center py-12 text-gray-400">
              暂无数据
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-700/50">
                  <tr>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">Symbol</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">目标价格</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">目标时间</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">状态</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">创建时间</th>
                    <th className="px-4 py-3 text-right text-xs font-medium text-gray-400 uppercase">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-700">
                  {targets.map((target) => (
                    <tr key={target.id} className="hover:bg-gray-700/30">
                      <td className="px-4 py-3 text-white font-medium">{target.symbol}</td>
                      <td className="px-4 py-3 text-white">{target.target_price}</td>
                      <td className="px-4 py-3 text-gray-300">{formatDate(target.target_time)}</td>
                      <td className="px-4 py-3">
                        {!target.is_active ? (
                          <span className="px-2 py-1 text-xs rounded-full bg-gray-600 text-gray-300">已删除</span>
                        ) : isExpired(target.target_time) ? (
                          <span className="px-2 py-1 text-xs rounded-full bg-yellow-600/30 text-yellow-400">已过期</span>
                        ) : (
                          <span className="px-2 py-1 text-xs rounded-full bg-green-600/30 text-green-400">活跃</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-gray-400 text-sm">{formatDate(target.created_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => handleEdit(target)}
                            disabled={!target.is_active || isExpired(target.target_time)}
                            className="p-2 text-gray-400 hover:text-white disabled:opacity-50 disabled:cursor-not-allowed"
                            title="编辑"
                          >
                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                            </svg>
                          </button>
                          <button
                            onClick={() => handleDelete(target)}
                            disabled={!target.is_active}
                            className="p-2 text-gray-400 hover:text-red-400 disabled:opacity-50 disabled:cursor-not-allowed"
                            title="删除"
                          >
                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                            </svg>
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>


        {/* 分页 */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between">
            <p className="text-sm text-gray-400">
              共 {total} 条记录，第 {page} / {totalPages} 页
            </p>
            <div className="flex gap-2">
              <button
                onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={page === 1}
                className="px-3 py-1 bg-gray-700 text-gray-300 rounded disabled:opacity-50 disabled:cursor-not-allowed hover:bg-gray-600"
              >
                上一页
              </button>
              <button
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="px-3 py-1 bg-gray-700 text-gray-300 rounded disabled:opacity-50 disabled:cursor-not-allowed hover:bg-gray-600"
              >
                下一页
              </button>
            </div>
          </div>
        )}
      </div>

      {/* 创建/编辑模态框 */}
      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-gray-800 rounded-xl w-full max-w-md border border-gray-700">
            <div className="flex items-center justify-between p-4 border-b border-gray-700">
              <h2 className="text-lg font-semibold text-white">
                {editingTarget ? '编辑价格目标' : '新建价格目标'}
              </h2>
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
              
              <div>
                <label className="block text-sm text-gray-400 mb-1">Symbol</label>
                <input
                  type="text"
                  value={formData.symbol}
                  onChange={(e) => setFormData(d => ({ ...d, symbol: e.target.value }))}
                  disabled={!!editingTarget}
                  placeholder="例如: BTC/USDT"
                  required
                  className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-50"
                />
              </div>

              
              <div>
                <label className="block text-sm text-gray-400 mb-1">目标价格</label>
                <input
                  type="text"
                  value={formData.target_price}
                  onChange={(e) => setFormData(d => ({ ...d, target_price: e.target.value }))}
                  placeholder="例如: 50000.00"
                  required
                  className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              
              <div>
                <label className="block text-sm text-gray-400 mb-1">
                  目标时间
                  <span className="ml-2 text-xs text-gray-500">(UTC 时区)</span>
                </label>
                <input
                  type="datetime-local"
                  step="1"
                  value={formData.target_time}
                  onChange={(e) => setFormData(d => ({ ...d, target_time: e.target.value }))}
                  required
                  className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
                <p className="text-xs text-gray-500 mt-1">请输入 UTC 时区的时间（精确到秒）</p>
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
                  {isSubmitting ? '提交中...' : (editingTarget ? '保存' : '创建')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AdminLayout>
  );
}
